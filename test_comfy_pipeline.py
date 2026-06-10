import os
import re
from comfy_client import ComfyUIClient

# --- НАСТРОЙКА ПУТЕЙ ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS_DIR = os.path.join(BASE_DIR, "03_Shots", "epizod_1")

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
    
    # Инициализируем клиент ComfyUI
    comfy = ComfyUIClient(server_address="127.0.0.1:8188")
    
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