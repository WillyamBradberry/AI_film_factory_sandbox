"""
Тестовый скрипт: только текстовая генерация анализа сценария.
Без ComfyUI, без генерации изображений.

Использование:
    python test_text_gen.py
    python test_text_gen.py --draft my_draft.md
    python test_text_gen.py --draft my_draft.md --no-reasoning
    python test_text_gen.py --draft my_draft.md --max-tokens 32000
    python test_text_gen.py --draft my_draft.md --chunked
"""

import os
import sys
import json
import argparse
import time
import re

# Use `APP_DIR` from conftest when running under pytest; otherwise compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

from pipeline.director_agent import DirectorAgent
from pipeline.lm_studio_client import LMStudioClient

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
    parser.add_argument("--max-tokens", type=int, default=None, help="Установить max_tokens")
    parser.add_argument("--chunked", action="store_true", help="Использовать анализ по сценам (разбивка по заголовкам)")
    parser.add_argument("--save-raw", action="store_true", help="Сохранить сырой ответ LLM")
    parser.add_argument("--provider", type=str, default=None, choices=["lm_studio", "gemini", "gemini_fallback"],
                        help="Переопределить провайдер текстовой генерации")
    args = parser.parse_args()

    config = load_config()

    if args.provider:
        config.setdefault("providers", {})["text_generation"] = args.provider
        print(f"[+] Провайдер переопределён: {args.provider}")

    if args.no_reasoning:
        config.setdefault("providers", {})["use_reasoning"] = False
        print("[+] Reasoning отключён")

    if args.max_tokens:
        config["_test_max_tokens"] = args.max_tokens
        print(f"[+] max_tokens = {args.max_tokens}")

    draft_filename = args.draft or config.get("draft_filename", "KP_comicbook_Epizode_1.md")
    draft_path = os.path.join(DRAFTS_DIR, draft_filename)

    print("=" * 70)
    print("ТЕСТ ТЕКСТОВОЙ ГЕНЕРАЦИИ АНАЛИЗА СЦЕНАРИЯ")
    print("=" * 70)
    print(f"Черновик: {draft_path}")
    print(f"Провайдер: {config.get('providers', {}).get('text_generation', 'gemini')}")
    print(f"Reasoning: {config.get('providers', {}).get('use_reasoning', True)}")
    print(f"Модель: {config.get('lm_studio_model', 'N/A')}")
    print("=" * 70)

    if not os.path.exists(draft_path):
        print(f"[-] Файл черновика не найден: {draft_path}")
        if os.path.isdir(DRAFTS_DIR):
            print("[~] Доступные файлы:")
            for f in os.listdir(DRAFTS_DIR):
                print(f"    - {f}")
        return

    with open(draft_path, "r", encoding="utf-8") as f:
        draft_content = f.read()

    print("")
    print(f"[+] Размер черновика: {len(draft_content)} символов, {len(draft_content.splitlines())} строк")

    provider = config.get("providers", {}).get("text_generation", "gemini")
    if provider in ("lm_studio", "gemini_fallback"):
        lm_studio = LMStudioClient(
            base_url=config.get("lm_studio_api_url", "http://localhost:1234"),
            launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None
        )
        if not lm_studio.ensure_available(timeout=30):
            print("[-] LM Studio недоступен. Прекращаю тест.")
            return

    print("")
    print("[+] Инициализация DirectorAgent...")
    agent = DirectorAgent(config, base_dir=APP_DIR)

    system_instruction = agent.system_instruction
    print(f"[+] Размер system instruction: {len(system_instruction)} символов")
    print(f"[+] Размер system instruction (слов): {len(system_instruction.split())}")
    print(f"[+] Размер system instruction (токенов ~): {int(len(system_instruction) // 3.5)}")

    print("")
    print("=" * 70)
    print("[+] ЗАПУСК ГЕНЕРАЦИИ...")
    print("=" * 70)

    start_time = time.time()

    # Автоматический chunked для больших черновиков или явный --chunked
    draft_length = len(draft_content)
    if args.chunked or draft_length > 2500:
        if not args.chunked:
            print(f"[~] Черновик большой ({draft_length} символов). Автоматический chunked анализ...")
        else:
            print("[+] Используется анализ по сценам (chunked)")
        raw_result = agent.analyze_draft_chunked(draft_content)
    else:
        print(f"[~] Черновик компактный ({draft_length} символов). Прямой анализ...")
        raw_result = agent.analyze_draft_with_fallback(draft_content)

    elapsed = time.time() - start_time

    print("")
    print(f"[+] Генерация завершена за {elapsed:.1f} сек")

    if not raw_result:
        print("[-] Генерация не вернула результат!")
        return

    raw_output_path = os.path.join(APP_DIR, "test_raw_output.json")
    with open(raw_output_path, "w", encoding="utf-8") as f:
        if isinstance(raw_result, str):
            f.write(raw_result)
        else:
            json.dump(raw_result, f, ensure_ascii=False, indent=2)
    print(f"[+] Сырой ответ сохранён: {raw_output_path}")

    if isinstance(raw_result, str):
        print("")
        print("[+] Сырой ответ (первые 500 символов):")
        print(raw_result[:500])
        print("...")
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            print("")
            print("[-] Ответ не является валидным JSON!")
            return
    else:
        parsed = raw_result

    print("")
    print("=" * 70)
    print("РЕЗУЛЬТАТ АНАЛИЗА")
    print("=" * 70)

    if isinstance(parsed, list):
        print("[+] Тип: JSON-массив")
        print(f"[+] Количество кадров: {len(parsed)}")

        # Анализ дублирования описаний
        char_descs = {}
        for shot in parsed:
            if isinstance(shot, dict):
                rp = shot.get("reusable_prompt", "")
                for match in re.finditer(r'\[Subject - ([^\]]+)\]: ([^\[]+)', rp):
                    name = match.group(1).strip()
                    desc = match.group(2).strip()
                    if name not in char_descs:
                        char_descs[name] = desc
                    elif char_descs[name] != desc:
                        char_descs[name] = "[MULTIPLE VARIANTS]"

        if char_descs:
            print(f"[+] Персонажи в кадрах: {list(char_descs.keys())}")
            for name, desc in char_descs.items():
                if desc == "[MULTIPLE VARIANTS]":
                    print(f"  [~] {name}: разные описания (OK)")
                else:
                    print(f"  [!] {name}: одинаковое описание во всех кадрах (дублирование!)")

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
        print("[+] Тип: JSON-объект")
        print(f"[+] Ключи: {list(parsed.keys())}")
        if "shots" in parsed:
            shots = parsed["shots"]
            print(f"[+] Количество кадров (shots): {len(shots)}")
        else:
            print(f"[+] Количество значений: {len(parsed)}")
    else:
        print(f"[+] Тип: {type(parsed)}")

    print("")
    print("=" * 70)
    print("ДИАГНОСТИКА:")
    print("=" * 70)
    if isinstance(parsed, list) and len(parsed) < 10:
        print("[!] Мало кадров. Возможные причины:")
        print("    1. Reasoning включён — попробуйте --no-reasoning")
        print("    2. System instruction слишком длинная")
        print("    3. Модель не справляется с длинным контекстом")
        print("    4. Ответ обрезан (finish_reason='length')")
    elif isinstance(parsed, list) and len(parsed) >= 20:
        print("[+] Хороший результат! 20+ кадров получены.")
    print("=" * 70)


if __name__ == "__main__":
    main()