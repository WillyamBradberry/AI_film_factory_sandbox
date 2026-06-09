import os
import json
import requests
from director_agent import DirectorAgent
from canvas_layout import CanvasGenerator

# --- КОНФИГУРАЦИЯ ПУТЕЙ И МОДЕЛИ ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DRAFTS_DIR = os.path.join(BASE_DIR, "01_Drafts")
SHOTS_DIR = os.path.join(BASE_DIR, "03_Shots", "epizod_1")
STORYBOARDS_DIR = os.path.join(BASE_DIR, "04_Storyboards")
AUTOUNLOAD_MODEL = False  # Включи, если хочешь, чтобы скрипт автоматически выгружал модели из VRAM после инференса

# Укажи точное имя (key/id) твоей модели в LM Studio
TARGET_MODEL_KEY = "qwen3.6-35b-a3b"

def load_config():
    config_path = os.path.join(APP_DIR, "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Ошибка загрузки config.json: {e}")
        return {}

# --- Вспомогательные функции для работы с API LM Studio ---

def normalize_api_url(base_url: str) -> str:
    base_url = base_url.rstrip("/")
    if "/chat/completions" in base_url:
        base_url = base_url.replace("/chat/completions", "")
    if "/v1" in base_url and "/api/v1" not in base_url:
        return base_url.replace("/v1", "/api/v1")
    if not base_url.endswith("/api/v1"):
        return f"{base_url}/api/v1"
    return base_url

def request_unload(unload_url: str, instance_id: str, headers: dict):
    if AUTOUNLOAD_MODEL: return {"status": "autounload_disabled"}, {"reason": "AUTOUNLOAD_MODEL is set to False in the script."}    

    payloads = [
        {"instance_id": instance_id},
        {"id": instance_id},
    ]
    for payload in payloads:
        try:
            response = requests.post(unload_url, headers=headers, json=payload, timeout=10)
            if response.status_code == 200:
                return response, payload
            if response.status_code in (400, 404):
                continue
            return response, payload
        except Exception:
            continue

    alternative_url = f"{unload_url}/{instance_id}"
    try:
        response = requests.post(alternative_url, headers=headers, timeout=10)
        return response, {"url": alternative_url}
    except Exception:
        return None, None

def auto_load_lm_studio(lm_studio_base_url: str, model_key: str):
    """Проверяет, загружена ли модель. Если нет — принудительно загружает её в VRAM"""
    api_url = normalize_api_url(lm_studio_base_url)
    print(f"[~] Проверка статуса модели {model_key} перед стартом...")
    
    try:
        response = requests.get(f"{api_url}/models", timeout=5)
        if response.status_code != 200:
            print(f"[-] Не удалось связаться с API для проверки статуса. Код: {response.status_code}")
            return False
            
        models_data = response.json()
        models_list = models_data.get("models") or models_data.get("data") or []
        
        # Проверяем, запущен ли уже хоть один инстанс нужной модели
        is_already_loaded = False
        for model in models_list:
            m_id = model.get("id") or model.get("key") or model.get("instance_id") or ""
            if model_key in m_id:
                loaded_instances = model.get("loaded_instances") or []
                if loaded_instances:
                    is_already_loaded = True
                    print(f"[+] Модель {model_key} ОЖИДАЕТ в VRAM и готова к работе.")
                    return True

        if not is_already_loaded:
            print(f"[~] Модель {model_key} НЕ загружена. Отправка команды на автозагрузку...")
            load_url = f"{api_url}/models/load"
            headers = {"Content-Type": "application/json"}
            # Для LM Studio достаточно передать model_key (иногда в объекте конфигурации)
            payload = {"model": model_key}
            
            load_res = requests.post(load_url, headers=headers, json=payload, timeout=300)
            if load_res.status_code == 200:
                print(f"[УСПЕХ] Модель {model_key} успешно загружена в VRAM! Начинаем инференс.")
                return True
            else:
                print(f"[-] Ошибка автозагрузки. Код: {load_res.status_code}. Ответ: {load_res.text}")
                print("[!] Пожалуйста, активируйте модель в интерфейсе LM Studio вручную.")
                return False
    except Exception as e:
        print(f"[!] Исключение при автозагрузке модели: {e}")
        return False

def auto_unload_lm_studio(lm_studio_base_url: str):
    """Успешно отлаженная выгрузка всех инстансов из VRAM"""
    api_url = normalize_api_url(lm_studio_base_url)
    print("[~] Автоматический запрос списка запущенных в VRAM моделей...")
    
    try:
        response = requests.get(f"{api_url}/models", timeout=5)
        if response.status_code != 200:
            print(f"[-] Не удалось получить список моделей. Код: {response.status_code}")
            return False
            
        models_data = response.json()
        instances_to_unload = []
        models_list = models_data.get("models") or models_data.get("data") or []
        
        for model in models_list:
            model_key = model.get("key") or model.get("id") or model.get("instance_id") or "unknown"
            loaded = model.get("loaded_instances") or []
            if loaded:
                for instance in loaded:
                    inst_id = instance.get("id") or instance.get("instance_id") or model_key
                    instances_to_unload.append(inst_id)
            else:
                inst_id = model.get("instance_id") or model.get("id")
                if inst_id:
                    instances_to_unload.append(inst_id)

        if not instances_to_unload:
            print("[~] Активных инстансов в VRAM не обнаружено.")
            return True

        unload_url = f"{api_url}/models/unload"
        headers = {"Content-Type": "application/json"}
        
        for instance_id in instances_to_unload:
            print(f"[~] Отправка команды на выгрузку: {instance_id}...")
            unload_res, payload = request_unload(unload_url, instance_id, headers)
            
            if unload_res and unload_res.status_code == 200:
                print(f"[УСПЕХ] Модель {instance_id} успешно выгружена из VRAM!")
            else:
                print(f"[!] Не удалось выгрузить {instance_id}.")
        return True
    except Exception as e:
        print(f"[!] Исключение при автовыгрузке: {e}")
        return False

# --- ОСНОВНОЙ ПАЙПЛАЙН ---

def run_pipeline(draft_filename="ideas_test.md", canvas_name="КР_Эпизод_1_Сториборд"):
    print("[+] ЗАПУСК СИСТЕМЫ AI FILM FACTORY")
    
    config = load_config()
    agent = DirectorAgent(config)
    canvas_gen = CanvasGenerator(columns=6, row_gap=200)
    
    draft_path = os.path.join(DRAFTS_DIR, draft_filename)
    canvas_path = os.path.join(STORYBOARDS_DIR, f"{canvas_name}.canvas")
    
    os.makedirs(SHOTS_DIR, exist_ok=True)
    os.makedirs(STORYBOARDS_DIR, exist_ok=True)
    
    if not os.path.exists(draft_path):
        print(f"[-] Файл черновика не найден: {draft_path}")
        return

    print(f"[+] Шаг 1: Чтение черновика сценария: {draft_path}")
    with open(draft_path, "r", encoding="utf-8") as f:
        draft_content = f.read()

    # Извлекаем базовый адрес LM Studio из конфигурации агента
    lm_studio_url = agent.config.get("lm_studio_api_url", "http://127.0.0.1:1234/v1")

    # [НОВОЕ] Шаг 1.5: Автоматическая загрузка Qwen, если она спит на диске
    auto_load_lm_studio(lm_studio_url, TARGET_MODEL_KEY)

    # 2. Текстовый инференс через Qwen
    print("[+] Шаг 2: Передача черновика Режиссерскому Агенту...")
    raw_shots_data = agent.analyze_draft_with_fallback(draft_content)
    
    if not raw_shots_data:
        print("[-] Не удалось получить данные раскадровки от модели.")
        return

    # 3. АВТОВЫГРУЗКА ИЗ VRAM (Твой рабочий метод)
    print("[+] Шаг 3: Текст успешно обработан. Освобождаем ресурсы GPU...")
    auto_unload_lm_studio(lm_studio_url)

    # Нормализуем полученный массив кадров
    shots_list = []
    if isinstance(raw_shots_data, dict):
        if "shots" in raw_shots_data:
            shots_list = raw_shots_data["shots"]
        else:
            shots_list = list(raw_shots_data.values()) if isinstance(list(raw_shots_data.values())[0], dict) else [raw_shots_data]
    elif isinstance(raw_shots_data, list):
        shots_list = raw_shots_data

    # 4. Генерация карточек кадров (.md) с форматированием списка персонажей
    print(f"[+] Шаг 4: Создание карточек кадров (.md) в {SHOTS_DIR}...")
    
    for shot in shots_list:
        if not isinstance(shot, dict):
            continue
            
        sid = shot.get("shot_id") or shot.get("id") or "000"
        desc = shot.get("description") or shot.get("cinematic_description") or "Нет описания"
        
        # Бронебойный поиск промпта
        prompt = ""
        known_keys = ["prompt", "reusable_prompt", "midjourney_prompt", "flux_prompt", "visual_prompt", "image_prompt"]
        for k in known_keys:
            if shot.get(k):
                prompt = str(shot.get(k)).strip()
                break
        if not prompt:
            for key, value in shot.items():
                if isinstance(value, str) and ("lineart style" in value.lower() or "comic book" in value.lower()):
                    prompt = value.strip()
                    break
        if not prompt or prompt == "```text":
            prompt = f"(lineart style, comic book sketch) cinematic shot of scene, highly detailed"

        # --- ЧИСТЫЙ YAML-СПИСОК ДЛЯ CHARACTERS (С ТИРЕ И ПЕРЕНОСОМ) ---
        chars_raw = shot.get("characters") or []
        location = shot.get("location") or "Неизвестно"
        
        yaml_lines = []
        if chars_raw:
            if isinstance(chars_raw, list):
                for c in chars_raw:
                    c_clean = str(c).strip().replace("[[", "").replace("]]", "")
                    if c_clean:
                        yaml_lines.append(f'\n  - "[[{c_clean}]]"')
            elif isinstance(chars_raw, str):
                split_chars = [c.strip().replace("[[", "").replace("]]", "") for c in chars_raw.split(",") if c.strip()]
                for c in split_chars:
                    yaml_lines.append(f'\n  - "[[{c}]]"')

        if yaml_lines:
            yaml_characters = "".join(yaml_lines)
        else:
            yaml_characters = " []"

        md_filename = f"shot_{sid}.md"
        img_filename = f"shot_{sid}_lineart.jpg"
        md_path_full = os.path.join(SHOTS_DIR, md_filename)
        
        # Сборка разметки карточки (.md)
        lines = [
            "---",
            "type: shot",
            f'shot_id: "{sid}"',
            f'characters:{yaml_characters}',
            f'location: "{location}"',
            'style: "lineart"',
            "---",
            "",
            "### 🎬 Режиссерское описание",
            desc,
            "",
            "### ✏️ Reusable Prompt",
            "```text",
            prompt,
            "```",
            "",
            "### 🖼️ Визуализация кадра",
            f"![[AI_Film_Factory_Sandbox/03_Shots/epizod_1/{img_filename}]]"
        ]
        md_content = "\n".join(lines)
        
        with open(md_path_full, "w", encoding="utf-8") as f:
            f.write(md_content)

         # ====================================================================
        # [НОВОЕ] ГЕНЕРАЦИЯ ГРАФИКИ ЧЕРЕЗ COMFYUI И REALVISXL
        # ====================================================================
        img_path_full = os.path.join(SHOTS_DIR, img_filename)
        
        # Если картинка уже была сгенерирована ранее, можно пропустить (экономия времени)
        if not os.path.exists(img_path_full):
            print(f"[~] Запуск генерации визуала для кадра {sid} через RealVisXL...")
            from comfy_client import ComfyUIClient
            comfy = ComfyUIClient(server_address="127.0.0.1:8188")
            
            # Передаем чистый извлеченный промпт
            comfy.generate_image(
                prompt=prompt, 
                shot_id=sid, 
                output_path=img_path_full,
                model_name="realvisxlV50_v50Bakedvae.safetensors"
            )
        else:
            print(f"[~] Визуал для кадра {sid} уже существует. Пропускаем.")
        # ====================================================================

    print(f"[+] Создано карточек: {len(shots_list)}")

    # 5. Сборка путей и построение сетки Obsidian Canvas
    print(f"[+] Шаг 5: Сборка холста-сетки Obsidian Canvas...")
    canvas_ready_shots = []
    for shot in shots_list:
        if not isinstance(shot, dict):
            continue
        sid = shot.get("shot_id") or shot.get("id") or "000"
        md_filename = f"shot_{sid}.md"
        img_filename = f"shot_{sid}_lineart.jpg"
        
        canvas_ready_shots.append({
            "shot_id": sid,
            "md_path": f"03_Shots/epizod_1/{md_filename}",
            "img_path": f"03_Shots/epizod_1/{img_filename}"
        })

    canvas_gen.generate_storyboard(canvas_ready_shots, canvas_path)
    print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ РЕСУРСЫ СВОБОДНЫ ДЛЯ FLUX!")

if __name__ == "__main__":
    run_pipeline()