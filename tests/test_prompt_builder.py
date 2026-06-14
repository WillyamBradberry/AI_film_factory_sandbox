"""
Тестовый скрипт для проверки новой архитектуры:
- CharacterRegistry
- PromptBuilder
- Интеграция с ComfyUIClient
"""

import os
import sys
import json

# Prefer `APP_DIR` from `conftest.py`. If not present (direct run), compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

BASE_DIR = os.path.dirname(APP_DIR)


def test_character_registry():
    """Тест CharacterRegistry."""
    print("=" * 60)
    print("ТЕСТ: CharacterRegistry")
    print("=" * 60)

    from pipeline.character_registry import CharacterRegistry

    registry = CharacterRegistry(BASE_DIR)

    print(f"\n[+] Доступные персонажи: {registry.list_characters()}")
    print(f"[+] Доступные монстры: {registry.list_monsters()}")

    # Тест поиска описаний
    test_names = ["Komandante", "Tor", "hell-dog-white-death"]
    for name in test_names:
        desc = registry.get_description(name)
        if desc:
            print(f"\n[+] Описание для '{name}':")
            print(f"    {desc[:100]}...")
        else:
            print(f"\n[-] Описание для '{name}' не найдено")

        img = registry.get_character_image_path(name)
        if img:
            print(f"    Изображение: {img}")

    return registry


def test_style_registry():
    """Тест StyleRegistry."""
    print("\n" + "=" * 60)
    print("ТЕСТ: StyleRegistry")
    print("=" * 60)

    from pipeline.prompt_builder import StyleRegistry

    styles = StyleRegistry(BASE_DIR)

    for style_key in ["lineart", "sketch", "photorealism"]:
        tokens = styles.get_style_tokens(style_key)
        if tokens:
            print(f"\n[+] Стиль '{style_key}':")
            print(f"    {tokens[:80]}...")
        else:
            print(f"\n[-] Стиль '{style_key}' не найден")


def test_scene_templates():
    """Тест SceneTemplateRegistry."""
    print("\n" + "=" * 60)
    print("ТЕСТ: SceneTemplateRegistry")
    print("=" * 60)

    from pipeline.prompt_builder import SceneTemplateRegistry

    scenes = SceneTemplateRegistry(BASE_DIR)

    for template_key in ["action", "dialogue", "horror", "default"]:
        template = scenes.get_template(template_key)
        if template:
            print(f"\n[+] Шаблон '{template_key}':")
            print(f"    Название: {template.get('name', 'N/A')}")
            print(f"    Описание: {template.get('description', 'N/A')[:60]}...")
        else:
            print(f"\n[-] Шаблон '{template_key}' не найден")


def test_prompt_builder():
    """Тест PromptBuilder."""
    print("\n" + "=" * 60)
    print("ТЕСТ: PromptBuilder")
    print("=" * 60)

    from pipeline.prompt_builder import PromptBuilder

    builder = PromptBuilder(BASE_DIR)

    # Тестовые данные кадра
    test_shot = {
        "shot_id": "001",
        "cinematic_description": "Close-up of Komandante aiming his pistol, intense expression",
        "reusable_prompt": (
            "[Composition]: close-up, dramatic angle, abandoned factory\n"
            "[Subject]: Komandante, Tor\n"
            "[Enemies]: hell-dog-white-death\n"
            "[Style]: lineart\n"
            "[Lighting]: neon glow"
        ),
        "main_characters": ["Komandante", "Tor"],
        "enemies": ["hell-dog-white-death"],
        "location": "abandoned factory",
    }

    print("\n[+] Тестовые данные кадра:")
    print(f"    Shot ID: {test_shot['shot_id']}")
    print(f"    Персонажи: {test_shot['main_characters']}")
    print(f"    Враги: {test_shot.get('enemies', [])}")

    # Сборка промпта
    prompt = builder.build_prompt(test_shot)
    print(f"\n[+] Собранный промпт ({len(prompt)} символов):")
    print(f"    {prompt[:200]}...")

    # Сборка негативного промпта
    negative = builder.build_negative_prompt("lineart")
    print(f"\n[+] Негативный промпт:")
    print(f"    {negative[:100]}...")

    # Получение референсных изображений
    images = builder.get_reference_images(test_shot["main_characters"])
    print(f"\n[+] Референсные изображения ({len(images)}):")
    for img in images:
        print(f"    {img}")

    return builder


def test_comfy_client_integration():
    """Тест интеграции ComfyUIClient с PromptBuilder."""
    print("\n" + "=" * 60)
    print("ТЕСТ: ComfyUIClient интеграция")
    print("=" * 60)

    from pipeline.comfy_client import ComfyUIClient

    client = ComfyUIClient()

    # Тестовые данные кадра
    test_shot = {
        "shot_id": "002",
        "cinematic_description": "Tor firing shotgun, dynamic action pose",
        "reusable_prompt": (
            "[Composition]: low angle, motion blur, action scene\n"
            "[Subject]: Tor\n"
            "[Style]: lineart\n"
            "[Lighting]: harsh contrast"
        ),
        "main_characters": ["Tor"],
        "location": "factory floor",
    }

    # Тест сборки промпта через ComfyUIClient
    config = {
        "target_style": "lineart",
    }

    prompt = client.build_prompt_from_shot(
        test_shot,
        base_dir=BASE_DIR,
        config=config,
    )
    print(f"\n[+] Промпт через ComfyUIClient ({len(prompt)} символов):")
    print(f"    {prompt[:200]}...")

    # Тест негативного промпта
    negative = client.get_negative_prompt(
        base_dir=BASE_DIR,
        config=config,
    )
    print(f"\n[+] Негативный промпт через ComfyUIClient:")
    print(f"    {negative[:100]}...")

    # Тест получения референсных изображений
    images = client.get_reference_images(
        test_shot["main_characters"],
        base_dir=BASE_DIR,
        config=config,
    )
    print(f"\n[+] Референсные изображения через ComfyUIClient ({len(images)}):")
    for img in images:
        print(f"    {img}")


def main():
    print("ТЕСТИРОВАНИЕ НОВОЙ АРХИТЕКТУРЫ")
    print(f"Базовая директория: {BASE_DIR}")

    try:
        test_character_registry()
        test_style_registry()
        test_scene_templates()
        test_prompt_builder()
        test_comfy_client_integration()

        print("\n" + "=" * 60)
        print("[+] ВСЕ ТЕСТЫ ЗАВЕРШЕНЫ")
        print("=" * 60)
    except Exception as e:
        print(f"\n[-] Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()