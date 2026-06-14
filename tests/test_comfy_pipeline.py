import os
import sys
import re
import json
import urllib.request
from pipeline.comfy_client import ComfyUIClient
from pipeline.reference_manager import ReferenceManager

# --- НАСТРОЙКА ПУТЕЙ ---
# APP_DIR = os.path.dirname(os.path.abspath(__file__))

# Prefer `APP_DIR` from `conftest.py`. If not present (direct run), compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

BASE_DIR = os.path.dirname(APP_DIR)
SHOTS_DIR = os.path.join(BASE_DIR, "03_Shots", "epizod_1")


def load_app_config():
    config_path = os.path.join(APP_DIR, "config.json")
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def is_comfy_available(server_address="127.0.0.1:8188"):
    try:
        urllib.request.urlopen(f"http://{server_address}", timeout=5)
        return True
    except Exception:
        return False

def extract_prompt_from_md(md_path):
    """Вытаскивает текст промпта из блока ```text ... ``` карточки"""
    if not os.path.exists(md_path):
        return None
        
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    # Ищем блок кода после заголовка Reusable Prompt
    match = re.search(r"### ✏️ Reusable Prompt\s*\n```text\n(.*?)\n```", content, re.DOTALL)
    if match:
        return match.group(1).strip()
        
    return None

def test_two_shots():
    print("[+] ЗАПУСК ОГРАНИЧЕННОГО ТЕСТА ГРАФИКИ (2 КАДРА)")
    
    config = load_app_config()
    print(f"[+] Providers: text_generation={config.get('providers', {}).get('text_generation')}, vision_analysis={config.get('providers', {}).get('vision_analysis')}")

    # Инициализируем менеджер справок и клиент ComfyUI
    ref_manager = ReferenceManager()
    comfy = ComfyUIClient(server_address="127.0.0.1:8188")
    comfy_ready = is_comfy_available("127.0.0.1:8188")
    if not comfy_ready:
        print("[!] ComfyUI недоступен на http://127.0.0.1:8188. Генерация изображений будет пропущена.")

    sample_entity = "hell-dog-white-death"
    card_prompt = ref_manager.get_prompt_from_card(sample_entity)
    if card_prompt:
        print(f"[+] Тест: найден prompt из карточки {sample_entity} ({len(card_prompt.splitlines())} строк).")
    else:
        print(f"[!] Тест: не удалось найти prompt в карточке {sample_entity}. Проверка пути и структуры карточки.")
    
    # Файлы для проверки
    test_shots = ["001", "002"]
    
    for sid in test_shots:
        md_filename = f"shot_{sid}.md"
        img_filename = f"shot_{sid}_lineart.jpg"
        
        md_path_full = os.path.join(SHOTS_DIR, md_filename)
        img_path_full = os.path.join(SHOTS_DIR, img_filename)
        
        print(f"\n[~] Обработка кадра {sid}...")
        
        # 1. Извлекаем промпт
        prompt = extract_prompt_from_md(md_path_full)
        if not prompt:
            print(f"[!] Не удалось извлечь промпт из {md_filename} (возможно, файла нет). Пропускаем.")
            continue
            
        print(f"[+] Извлечен промпт: {prompt}")
        
        if not comfy_ready:
            print(f"[!] ComfyUI недоступен, пропускаем генерацию кадра {sid}.")
            continue

        # 2. Генерируем картинку
        print(f"[~] Отправка в ComfyUI на RealVisXL...")
        success = comfy.generate_image(
            prompt=prompt,
            shot_id=sid,
            output_path=img_path_full,
            model_name="diffusion_models\\realvisxlV50_v50Bakedvae.safetensors"
        )
        
        if success:
            print(f"[УСПЕХ] Кадр {sid} полностью готов и лежит в папке!")
        else:
            print(f"[-] Ошибка при генерации кадра {sid}.")

    # Очистка памяти ComfyUI
    comfy.free_memory()

    print("\n[==>] ТЕСТ ЗАВЕРШЕН. Проверьте папки и холст в Obsidian!")

if __name__ == "__main__":
    test_two_shots()