import os
from reference_manager import ReferenceManager
from lm_studio_client import LMStudioClient
from model_unloader import ModelUnloader


def batch_generate_dog_cards():
    print("=== [BATCH] ЗАПУСК ГЕНЕРАЦИИ КАРТОЧЕК АДСКИХ ПСОВ ===")

    ref_manager = ReferenceManager()
    lm_studio = LMStudioClient(base_url="http://localhost:1234")
    unloader = ModelUnloader(lm_studio)

    # Список наших четырех целевых собак
    dogs_to_process = [
        "hell-dog-white-death",
        "hell-dog-black-fighter",
        "hell-dog-angry-brothers",
        "hell-dog-hairy-moron"
    ]

    generated_count = 0

    for dog_key in dogs_to_process:
        print(f"\n[~] Обработка сущности: {dog_key}...")

        # 1. Получаем адаптированный под Flux2/Lineart промпт от Vision модели
        adapted_prompt = ref_manager.adapt_reference_via_vision(dog_key)

        if not adapted_prompt:
            print(f"[-] Пропускаем {dog_key} из-за ошибки Vision модели.")
            continue

        # 2. Формируем путь к будущему .md файлу карточки в Obsidian
        # Имя файла делаем красивым (например, Hell-dog-white-death.md)
        pretty_name = "-".join([word.capitalize() for word in dog_key.split("-")])
        md_filename = f"{pretty_name}.md"

        output_md_path = os.path.join(
            ref_manager.vault_root,
            "AI_Film_Factory_Sandbox",
            "02_Database",
            "Characters",
            md_filename
        )

        # Гарантируем существование папки
        os.makedirs(os.path.dirname(output_md_path), exist_ok=True)

        # Получаем относительный путь к изображению для Obsidian ссылки ![[...]]
        img_rel_path = ref_manager.config["entities"][dog_key]["main_reference"]

        # 3. Собираем структуру Obsidian-карточки
        md_content = f"""---
type: monster
sub_type: hell_dog
entity_key: {dog_key}
model_origin: realvisxl_v50
target_model: flux2_klein
style: lineart
---

### 🖼️ Визуальный референс
![[{img_rel_path}]]

### ✏️ Оптимизированный Flux2 Lineart Промпт
```text
{adapted_prompt}
```
"""

        # 4. Записываем карточку на диск
        with open(output_md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        print(f"[+] Карточка успешно сохранена: {output_md_path}")
        generated_count += 1

    # 5. Очистка VRAM после завершения всего батча
    print("\n[~] Все технические описания собраны.")
    unloader.free_vram()

    print(f"\n🎉 ГОТОВО! Успешно создано карточек: {generated_count}/{len(dogs_to_process)}")


if __name__ == "__main__":
    batch_generate_dog_cards()