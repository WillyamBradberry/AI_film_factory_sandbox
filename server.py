import os
import json
import re
import requests
from director_agent import DirectorAgent
from canvas_layout import CanvasGenerator
from comfy_client import ComfyUIClient
from lm_studio_client import LMStudioClient
from model_unloader import ModelUnloader
from reference_manager import ReferenceManager

# --- КОНФИГУРАЦИЯ ПУТЕЙ И МОДЕЛЕЙ ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DRAFTS_DIR = os.path.join(BASE_DIR, "01_Drafts")
SHOTS_DIR = os.path.join(BASE_DIR, "03_Shots", "epizod_1")
STORYBOARDS_DIR = os.path.join(BASE_DIR, "04_Storyboards")

# Укажи точный путь к RealVisXL, который сработал в твоем тесте (например, с префиксом подпапки)
# Если сработал первый вариант, оставь "diffusion_models\\realvisxlV50_v50Bakedvae.safetensors"
# If второй, то "Stable-diffusion\\diffusion_models\\realvisxlV50_v50Bakedvae.safetensors"
TARGET_GRAPHICS_MODEL = "diffusion_models\\realvisxlV50_v50Bakedvae.safetensors"


def load_config():
    config_path = os.path.join(APP_DIR, "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Ошибка загрузки config.json: {e}")
        return {}


def inject_entity_prompts(text: str, ref_manager: ReferenceManager) -> str:
    """Ищет [[entity_key]] в тексте и заменяет на оптимизированный промпт из карточки.

    Если карточка не найдена — оставляет оригинальную ссылку как есть.
    """
    def _replace_match(match):
        entity_key = match.group(1).strip().lower()
        prompt = ref_manager.get_prompt_from_card(entity_key)
        if prompt:
            return prompt
        # Если карточка не найдена — оставляем оригинальную ссылку
        return match.group(0)

    return re.sub(r"\[\[([\w\-]+)\]\]", _replace_match, text)


# --- ОСНОВНОЙ ПАЙПЛАЙН ---

def run_pipeline(draft_filename="ideas_test.md", canvas_name="КР_Эпизод_1_Сториборд"):
    print("[+] ЗАПУСК СИСТЕМЫ AI FILM FACTORY")

    config = load_config()
    agent = DirectorAgent(config)
    ref_manager = ReferenceManager()
    canvas_gen = CanvasGenerator(columns=6, row_gap=200)
    comfy = ComfyUIClient(server_address="127.0.0.1:8188")
    lm_studio = LMStudioClient(base_url=config.get("lm_studio_api_url", "http://localhost:1234"))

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

    # 2. Текстовый инференс через LLMProvider (Gemini или LM Studio — по конфигу)
    print("[+] Шаг 2: Передача черновика Режиссерскому Агенту...")
    raw_shots_data = agent.analyze_draft_with_fallback(draft_content)

    if not raw_shots_data:
        print("[-] Не удалось получить данные раскадровки от модели.")
        return

    # Нормализуем массив кадров
    shots_list = []
    if isinstance(raw_shots_data, dict):
        if "shots" in raw_shots_data:
            shots_list = raw_shots_data["shots"]
        else:
            shots_list = list(raw_shots_data.values()) if isinstance(list(raw_shots_data.values())[0], dict) else [raw_shots_data]
    elif isinstance(raw_shots_data, list):
        shots_list = raw_shots_data

    # 4. Генерация карточек кадров (.md) + рендеринг графики через ComfyUI
    print(f"[+] Шаг 4: Создание карточек кадров (.md) и запуск генерации картинок...")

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

        # --- SMART PROMPT INJECTION ---
        # Если в desc или prompt встречаются [[entity_key]] — подменяем на оптимизированный промпт
        desc = inject_entity_prompts(desc, ref_manager)
        prompt = inject_entity_prompts(prompt, ref_manager)

        # --- ЧИСТЫЙ YAML-СПИСОК ДЛЯ CHARACTERS ---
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
        img_path_full = os.path.join(SHOTS_DIR, img_filename)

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

        # --- ИНТЕЛЛЕКТУАЛЬНЫЙ СТАРТ COMFYUI С VRAM CYCLE ---
        if not os.path.exists(img_path_full):
            # Pre-Render: выгружаем LM Studio из VRAM
            print(f"[~] [LM Studio] Unloading model before frame {sid}...")
            ModelUnloader(lm_studio).free_vram()

            print(f"[~] [ComfyUI] Generating image for frame {sid}...")
            comfy.generate_image(
                prompt=prompt,
                shot_id=sid,
                output_path=img_path_full,
                model_name=TARGET_GRAPHICS_MODEL
            )

            # Post-Render: очищаем VRAM ComfyUI
            print(f"[~] [ComfyUI] Freeing VRAM after frame {sid}...")
            comfy.free_memory()
        else:
            print(f"[~] Кадр {sid}: Визуализация уже существует на диске. Пропуск перегенерации.")

    print(f"[+] Всего обработано карточек: {len(shots_list)}")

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
    print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ КАРТОЧКИ И ГРАФИКА ОТПРАВЛЕНЫ В OBSIDIAN!")

if __name__ == "__main__":
    run_pipeline()
