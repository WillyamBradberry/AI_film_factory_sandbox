"""
Тестовый скрипт: только текстовая генерация анализа сценария.
Без ComfyUI, без генерации изображений.

Использование:
    python test_text_gen.py
    python test_text_gen.py --draft my_draft.md
    python test_text_gen.py --draft my_draft.md --no-reasoning
    python test_text_gen.py --draft my_draft.md --max-tokens 32000
"""

import os
import sys
import json
import argparse
import time

# Добавляем app/ в путь
APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

from director_agent import DirectorAgent
from lm_studio_client import LMStudioClient
from style_loader import load_style_from_template

BASE_DIR = os.path.dirname(APP_DIR)
DRAFTS_DIR = os.path.join(BASE_DIR, "01_Drafts")


def load_config():
    config_path = os.path.join(APP_DIR, "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Ошибка загрузки config.json: {e}")
        return {}


def main():
    parser = argparse.ArgumentParser(description="Тест текстовой генерации анализа сценария")
    parser.add_argument("--draft", type=str, default=None, help="Имя .md файла черновика")
    parser.add_argument("--no-reasoning", action="store_true", help="Отключить reasoning (глубокое рассуждение)")
    parser.add_argument("--max-tokens", type=int, default=None, help="Установить max_tokens (по умолчанию не ограничено)")
    parser.add_argument("--save-raw", action="store_true", help="Сохранить сырой ответ LLM в файл")
    parser.add_argument("--provider", type=str, default=None, choices=["lm_studio", "gemini", "gemini_fallback"],
                        help="Переопределить провайдер текстовой генерации")
    args = parser.parse_args()

    config = load_config()

    # Переопределение провайдера
    if args.provider:
        config.setdefault("providers", {})["text_generation"] = args.provider
        print(f"[+] Провайдер переопределён: {args.provider}")

    # Переопределение reasoning
    if args.no_reasoning:
        config.setdefault("providers", {})["use_reasoning"] = False
        print("[+] Reasoning отключён")

    # Переопределение max_tokens
    if args.max_tokens:
        config["_test_max_tokens"] = args.max_tokens
        print(f"[+] max_tokens = {args.max_tokens}")

    # Определяем черновик
    draft_filename = args.draft or config.get("draft_filename", "KP_comicbook_Epizode1.md")
    draft_path = os.path.join(DRAFTS_DIR, draft_filename)

    print("=" * 70)
    print("ТЕСТ ТЕКСТОВОЙ ГЕНЕРАЦИИ АНАЛИЗА СЦЕНАРИЯ")
    print("=" * 70)
    print(f"Черновик: {draft_path}")
    print(f"Провайдер: {config.get('providers', {}).get('text_generation', 'gemini')}")
    print(f"Reasoning: {config.get('providers', {}).get('use_reasoning', True)}")
    print(f"Модель: {config.get('lm_studio_model', 'N/A')}")
    print("=" * 70)

    # Проверяем наличие черновика
    if not os.path.exists(draft_path):
        print(f"[-] Файл черновика не найден: {draft_path}")
        print(f"[~] Доступные файлы в {DRAFTS_DIR}:")
        if os.path.isdir(DRAFTS_DIR):
            for f in os.listdir(DRAFTS_DIR):
                print(f"    - {f}")
        else:
            print(f"    Папка не существует: {DRAFTS_DIR}")
        return

    # Читаем черновик
    with open(draft_path, "r", encoding="utf-8") as f:
        draft_content = f.read()

    print(f"\n[+] Размер черновика: {len(draft_content)} символов, {len(draft_content.splitlines())} строк")

    # Проверяем LM Studio (если используется)
    provider = config.get("providers", {}).get("text_generation", "gemini")
    if provider in ("lm_studio", "gemini_fallback"):
        lm_studio = LMStudioClient(
            base_url=config.get("lm_studio_api_url", "http://localhost:1234"),
            launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None
        )
        if not lm_studio.ensure_available(timeout=30):
            print("[-] LM Studio недоступен. Прекращаю тест.")
            return

    # Инициализируем DirectorAgent
    print("\n[+] Инициализация DirectorAgent...")
    agent = DirectorAgent(config, base_dir=APP_DIR)

    # Показываем размер system instruction
    system_instruction = agent.system_instruction
    print(f"[+] Размер system instruction: {len(system_instruction)} символов")
    print(f"[+] Размер system instruction (слов): {len(system_instruction.split())}")

    # Запускаем генерацию
    print("\n" + "=" * 70)
    print("[+] ЗАПУСК ГЕНЕРАЦИИ...")
    print("=" * 70)

    start_time = time.time()
    raw_result = agent.analyze_draft_with_fallback(draft_content)
    elapsed = time.time() - start_time

    print(f"\n[+] Генерация завершена за {elapsed:.1f} сек")

    if not raw_result:
        print("[-] Генерация не вернула результат!")
        return

    # Сохраняем сырой ответ
    raw_output_path = os.path.join(APP_DIR, "test_raw_output.json")
    with open(raw_output_path, "w", encoding="utf-8") as f:
        if isinstance(raw_result, str):
            f.write(raw_result)
        else:
            json.dump(raw_result, f, ensure_ascii=False, indent=2)
    print(f"[+] Сырой ответ сохранён: {raw_output_path}")

    # Парсим результат
    if isinstance(raw_result, str):
        print(f"\n[+] Сырой ответ (первые 500 символов):")
        print(raw_result[:500])
        print("...")

        # Пытаемся распарсить
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            print("\n[-] Ответ не является валидным JSON!")
            print("[~] Попробуйте проверить raw_output.json")
            return
    else:
        parsed = raw_result

    # Анализируем количество кадров
    print("\n" + "=" * 70)
    print("РЕЗУЛЬТАТ АНАЛИЗА")
    print("=" * 70)

    if isinstance(parsed, list):
        print(f"[+] Тип: JSON-массив")
        print(f"[+] Количество кадров: {len(parsed)}")
        for i, shot in enumerate(parsed):
            if isinstance(shot, dict):
                sid = shot.get("shot_id") or shot.get("id") or f"#{i+1}"
                desc = shot.get("description") or shot.get("cinematic_description") or "Нет описания"
                prompt = ""
                for k in ["prompt", "reusable_prompt", "flux_prompt", "visual_prompt"]:
                    if shot.get(k):
                        prompt = str(shot.get(k))[:80]
                        break
                print(f"  [{sid}] {desc[:80]}...")
                if prompt:
                    print(f"         Prompt: {prompt}...")
            else:
                print(f"  [{i}] {type(shot)}: {str(shot)[:100]}")
    elif isinstance(parsed, dict):
        print(f"[+] Тип: JSON-объект")
        print(f"[+] Ключи: {list(parsed.keys())}")
        # Проверяем есть ли вложенный список shots
        if "shots" in parsed:
            shots = parsed["shots"]
            print(f"[+] Количество кадров (shots): {len(shots)}")
        else:
            print(f"[+] Количество значений: {len(parsed)}")
    else:
        print(f"[+] Тип: {type(parsed)}")

    print("\n" + "=" * 70)
    print("ВОЗМОЖНЫЕ ПРИЧИНЫ МАЛОГО КОЛИЧЕСТВА КАДРОВ:")
    print("=" * 70)
    print("1. max_tokens слишком мал (в ai_provider.py max_tokens закомментирован)")
    print("2. Reasoning съедает токены (попробуйте --no-reasoning)")
    print("3. System instruction слишком длинная (проверьте размер)")
    print("4. Модель не справляется с длинным контекстом")
    print("5. Ответ обрезан (finish_reason='length')")
    print("6. Модель не следует инструкциям (проверьте промпт)")
    print("=" * 70)


if __name__ == "__main__":
    main()