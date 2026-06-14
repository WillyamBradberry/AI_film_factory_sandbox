import os
import sys
import json

# Prefer `APP_DIR` from `conftest.py`. If not present (direct run), compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

from pipeline.reference_manager import ReferenceManager
from pipeline.comfy_client import ComfyUIClient
from pipeline.lm_studio_client import LMStudioClient
from pipeline.model_unloader import ModelUnloader

def run_dog_test():
    print("[+] ЗАПУСК ТЕСТА: АДАПТАЦИЯ АДСКИХ ПСОВ")
    
    ref_manager = ReferenceManager()
    config = ref_manager.config
    print(f"[+] Providers: text_generation={config.get('providers', {}).get('text_generation')}, vision_analysis={config.get('providers', {}).get('vision_analysis')}")
    comfy = ComfyUIClient(server_address="127.0.0.1:8188")
    lm_studio = LMStudioClient(base_url=config.get("lm_studio_api_url", "http://localhost:1234"))
    unloader = ModelUnloader(lm_studio)
    
    # Берем белую смерть для примера
    dog_key = "hell-dog-white-death"
    
    # 1. Извлекаем старый промпт из метаданных (чисто для лога, посмотреть, что там было)
    old_prompt = ref_manager.extract_png_prompt(ref_manager.config["entities"][dog_key]["main_reference"])
    print(f"\n[~] Старый промпт из метаданных PNG:\n{old_prompt}\n")
    
    # 2. Запускаем Qwen Vision для пересборки промпта в умный художественный формат
    adapted_prompt = ref_manager.adapt_reference_via_vision(dog_key)
    
    if not adapted_prompt:
        print("[-] Не удалось получить адаптированный промпт от Vision модели.")
        print("[!] Возможные причины:")
        print("    1. LM Studio не запущен (localhost:1234)")
        print("    2. Vision-модель не загружена в LM Studio")
        print("    3. Файл изображения не найден")
        print("    4. Ошибка сети API")
        print("    5. Модель не поддерживает Vision (требуется multimodalLM)")
        return
        
    print(f"\n[+] НОВЫЙ АДАПТИРОВАННЫЙ ПРОМПТ ДЛЯ КАНВАСА:\n{adapted_prompt}\n")
    
    # 2.5 Выгружаем vision-модель из LM Studio, чтобы освободить VRAM для ComfyUI
    unloader.free_vram()
    
    # Путь куда сохраним тестовый зловещий лайнарт
    output_img = os.path.join(ref_manager.vault_root, "AI_Film_Factory_Sandbox", "03_Shots", "epizod_1", "test_hell_dog_evil.jpg")
    os.makedirs(os.path.dirname(output_img), exist_ok=True)
    
    # 3. Отправляем в ComfyUI
    print("[~] Рендеринг нового зловещего лайнарта в ComfyUI...")
    success = comfy.generate_image(
        prompt=adapted_prompt,
        shot_id="EVIL_DOG_TEST",
        output_path=output_img,
        model_name="diffusion_models\\realvisxlV50_v50Bakedvae.safetensors"
    )
    
    if success:
        print(f"[УСПЕХ] Зловещий пес отрендерен! Проверь файл: {output_img}")
    else:
        print("[-] Ошибка генерации графики.")

    # Очистка памяти ComfyUI
    comfy.free_memory()

if __name__ == "__main__":
    run_dog_test()