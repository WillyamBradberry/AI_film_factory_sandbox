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
from style_loader import load_style_from_template
from prompt_builder import PromptBuilder

# --- КОНФИГУРАЦИЯ ПУТЕЙ И МОДЕЛЕЙ ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DRAFTS_DIR = os.path.join(BASE_DIR, "01_Drafts")
STORYBOARDS_DIR = os.path.join(BASE_DIR, "04_Storyboards")

TARGET_GRAPHICS_MODEL = "flux-2-klein-9b-fp8.safetensors"
DEFAULT_TARGET_STYLE = "Terminator 1"

# Порог для автоматического chunked анализа (символов)
CHUNKED_THRESHOLD = 2500


def load_config():
    config_path = os.path.join(APP_DIR, "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Ошибка загрузки config.json: {e}")
        return {}


def inject_entity_prompts(text: str, ref_manager: ReferenceManager) -> str:
    """Ищет [[entity_key]] в тексте и заменяет на оптимизированный промпт из карточки."""
    def _replace_match(match):
        entity_key = match.group(1).strip().lower()
        prompt = ref_manager.get_prompt_from_card(entity_key)
        if prompt:
            return prompt
        return match.group(0)

    return re.sub(r"\[\[([\w\-]+)\]\]", _replace_match, text)


def extract_title_from_draft(draft_content: str) -> str:
    """Извлекает заголовок H1 из начала .md файла."""
    for line in draft_content.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return "Untitled"


def extract_episode_number(draft_content: str) -> str:
    """Пытается найти номер эпизода из текста черновика."""
    match = re.search(r'(?:эпизод|ep\.?)\s*(\d+)', draft_content, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r'(?:КП|KP)\s*(?:эпизод|ep\.?)?\s*(\d+)', draft_content, re.IGNORECASE)
    if match:
        return match.group(1)
    return "1"


def sanitize_filename(name: str) -> str:
    """Очищает строку для безопасного использования как имя файла/папки."""
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = name.replace(' ', '_')
    name = re.sub(r'_+', '_', name).strip('_')
    return name or "Untitled"


def _draft_name_to_analysis_filename(draft_filename: str) -> str:
    """Преобразует имя файла черновика в имя файла анализа."""
    base = os.path.splitext(draft_filename)[0].lower()
    match = re.search(r'(\d+)$', base)
    episode_num = match.group(1) if match else "1"
    return f"KP_epizod_{episode_num}.md"


def _save_full_analysis_md(shots_list: list, analysis_path: str):
    """Сохраняет полный ответ анализа LLM в один .md файл."""
    lines = [
        "---",
        "type: analysis",
        "generated: full_shot_list",
        "---",
        "",
        "# Полный анализ сценария",
        "",
        f"Всего кадров: {len(shots_list)}",
        "",
    ]

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        sid = shot.get("shot_id") or shot.get("id") or "???"
        desc = shot.get("description") or shot.get("cinematic_description") or "Нет описания"
        chars = shot.get("characters") or shot.get("main_characters") or []
        location = shot.get("location") or "Неизвестно"

        prompt = ""
        known_keys = ["prompt", "reusable_prompt", "midjourney_prompt", "flux_prompt", "visual_prompt", "image_prompt"]
        for k in known_keys:
            if shot.get(k):
                prompt = str(shot.get(k)).strip()
                break

        lines.append(f"## Кадр {sid}")
        lines.append("")
        lines.append(f"**Локация:** {location}")
        lines.append("")
        if chars:
            if isinstance(chars, list):
                chars_str = ", ".join(str(c) for c in chars)
            else:
                chars_str = str(chars)
            lines.append(f"**Персонажи:** {chars_str}")
            lines.append("")
        lines.append("### 🎬 Режиссерское описание")
        lines.append(desc)
        lines.append("")
        if prompt:
            lines.append("### ✏️ Reusable Prompt")
            lines.append("```text")
            lines.append(prompt)
            lines.append("```")
            lines.append("")

        lines.append("---")
        lines.append("")

    content = "\n".join(lines)

    os.makedirs(os.path.dirname(analysis_path), exist_ok=True)
    with open(analysis_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"[+] Полный анализ сохранён: {analysis_path} ({len(shots_list)} кадров)")


# --- ОСНОВНОЙ ПАЙПЛАЙН ---

def run_pipeline(draft_filename=None):
    """Запуск пайплайна."""
    print("[+] ЗАПУСК СИСТЕМЫ AI FILM FACTORY")

    config = load_config()

    if draft_filename is None:
        draft_filename = config.get("draft_filename", "ideas_test.md")
    print(f"[+] Черновик: {draft_filename}")

    agent = DirectorAgent(config, base_dir=APP_DIR)
    ref_manager = ReferenceManager()
    canvas_gen = CanvasGenerator(columns=6, row_gap=200)

    # --- LM Studio: автозапуск если не запущен ---
    lm_studio = LMStudioClient(
        base_url=config.get("lm_studio_api_url", "http://localhost:1234"),
        launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None
    )
    if not lm_studio.ensure_available(timeout=30):
        print("[-] LM Studio недоступен. Прекращаю запуск.")
        return

    # --- ComfyUI: инициализация ---
    comfy = ComfyUIClient(
        server_address=config.get("comfyui_api_url", "http://127.0.0.1:8188"),
        comfyui_path=config.get("comfyui_path"),
        auto_start=config.get("auto_start_comfyui", True),
        launcher_path=config.get("comfyui_launcher_path")
    )

    draft_path = os.path.join(DRAFTS_DIR, draft_filename)

    if not os.path.exists(draft_path):
        print(f"[-] Файл черновика не найден: {draft_path}")
        return

    print(f"[+] Шаг 1: Чтение черновика сценария: {draft_path}")
    with open(draft_path, "r", encoding="utf-8") as f:
        draft_content = f.read()

    title = extract_title_from_draft(draft_content)
    episode_num = extract_episode_number(draft_content)
    print(f"[+] Заголовок: '{title}'")
    print(f"[+] Эпизод: {episode_num}")

    episode_folder = f"epizod_{episode_num}"
    shots_dir = os.path.join(BASE_DIR, "03_Shots", episode_folder)
    canvas_name = sanitize_filename(title)

    canvas_path = os.path.join(STORYBOARDS_DIR, f"{canvas_name}.canvas")
    print(f"[+] Canvas: {canvas_name}.canvas")
    print(f"[+] Shots dir: 03_Shots/{episode_folder}/")

    os.makedirs(shots_dir, exist_ok=True)
    os.makedirs(STORYBOARDS_DIR, exist_ok=True)

    target_style = config.get("target_style") or load_config().get("target_style") or DEFAULT_TARGET_STYLE
    print(f"[+] Используется визуальный стиль: '{target_style}'")

    style_block = load_style_from_template(target_style)
    if style_block:
        print(f"[+] Блок стиля загружен ({len(style_block)} chars)")
    else:
        print(f"[~] Стиль '{target_style}' не найден, генерация без стилевого блока.")
        style_block = ""

    # 4. Текстовый инференс через LLMProvider
    print("[+] Шаг 4: Передача черновика Режиссерскому Агенту...")

    # КЛЮЧЕВОЕ ИЗМЕНЕНИЕ: автоматический chunked анализ для больших черновиков
    draft_length = len(draft_content)
    if draft_length > CHUNKED_THRESHOLD:
        print(f"[~] Черновик большой ({draft_length} символов > {CHUNKED_THRESHOLD}). "
              f"Используется анализ по сценам (chunked)...")
        raw_shots_data = agent.analyze_draft_chunked(draft_content)
    else:
        print(f"[~] Черновик компактный ({draft_length} символов). "
              f"Используется прямой анализ...")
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

    # 4а. Сохраняем ПОЛНЫЙ анализ
    print(f"[+] Шаг 4а: Сохранение полного анализа сценария...")
    analysis_filename = _draft_name_to_analysis_filename(draft_filename)
    analysis_path = os.path.join(BASE_DIR, "03_Shots", analysis_filename)
    _save_full_analysis_md(shots_list, analysis_path)
    analysis_rel_path = f"AI_Film_Factory_Sandbox/03_Shots/{analysis_filename}"

    # 4b. Генерация карточек кадров + рендеринг графики
    print(f"[+] Шаг 4b: Создание карточек кадров (.md) и запуск генерации картинок...")

    providers = config.get("providers", {})
    comfy_required = providers.get("image_generation", "").lower() == "comfyui" or providers.get("text_generation", "").lower() != "gemini"

    if comfy_required:
        print("[+] Проверка ComfyUI и освобождение VRAM перед генерацией графики...")
        if not comfy.ensure_gpu_free():
            print("[-] Не удалось гарантировать свободную VRAM ComfyUI. Прекращаю генерацию графики.")
            return
    else:
        print("[~] ComfyUI не требуется для текущей конфигурации. Пропуск проверки.")

    # Инициализируем PromptBuilder для сборки финальных промптов
    prompt_builder = PromptBuilder(BASE_DIR, config)
    print(f"[+] PromptBuilder инициализирован для сборки финальных промптов")

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        sid = shot.get("shot_id") or shot.get("id") or "000"
        desc = shot.get("description") or shot.get("cinematic_description") or "Нет описания"

        # --- НОВОЕ: Собираем финальный промпт через PromptBuilder ---
        # PromptBuilder сам подставит описания персонажей из CharacterRegistry,
        # стиль из styles_registry.json и шаблон сцены из scene_templates.json
        final_prompt = comfy.build_prompt_from_shot(
            shot_data=shot,
            base_dir=BASE_DIR,
            config=config,
        )
        final_negative = comfy.get_negative_prompt(
            base_dir=BASE_DIR,
            config=config,
        )

        if not final_prompt or final_prompt == "```text":
            final_prompt = f"(lineart style, comic book sketch) cinematic shot of scene, highly detailed"

        # --- НОВОЕ: Получаем референсные изображения персонажей ---
        chars_for_prompt = shot.get("main_characters") or shot.get("characters") or []
        ref_images = comfy.get_reference_images(
            characters=chars_for_prompt if isinstance(chars_for_prompt, list) else [],
            base_dir=BASE_DIR,
            config=config,
        )

        # --- Формируем YAML для кадра ---
        chars_raw = shot.get("characters") or shot.get("main_characters") or []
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

        yaml_characters = "".join(yaml_lines) if yaml_lines else " []"

        # --- Добавляем референсные изображения в YAML ---
        yaml_references = ""
        if ref_images:
            ref_yaml_lines = []
            for ref_path in ref_images:
                # Преобразуем абсолютный путь в относительный для Obsidian
                rel_path = os.path.relpath(ref_path, BASE_DIR)
                ref_yaml_lines.append(f'\n  - "{rel_path}"')
            yaml_references = "".join(ref_yaml_lines)

        md_filename = f"shot_{sid}.md"
        img_filename = f"shot_{sid}_lineart.jpg"
        md_path_full = os.path.join(shots_dir, md_filename)
        img_path_full = os.path.join(shots_dir, img_filename)

        lines = [
            "---",
            "type: shot",
            f'shot_id: "{sid}"',
            f'characters:{yaml_characters}',
            f'location: "{location}"',
            'style: "lineart"',
            f'final_prompt: "{final_prompt[:100].strip()}..."',
        ]
        if yaml_references:
            lines.append(f'reference_images:{yaml_references}')
        lines += [
            "---",
            "",
            "### 🎬 Режиссерское описание",
            desc,
            "",
            "### ✏️ Собранный финальный промпт",
            "```text",
            final_prompt,
            "```",
            "",
            "### 🖼️ Визуализация кадра",
            f"![[AI_Film_Factory_Sandbox/03_Shots/{episode_folder}/{img_filename}]]"
        ]
        md_content = "\n".join(lines)

        with open(md_path_full, "w", encoding="utf-8") as f:
            f.write(md_content)

        if not os.path.exists(img_path_full):
            print(f"[~] [LM Studio] Unloading model before frame {sid}...")
            ModelUnloader(lm_studio).free_vram()

            print(f"[~] [ComfyUI] Generating image for frame {sid}...")
            comfy.generate_image(
                prompt=final_prompt,
                shot_id=sid,
                output_path=img_path_full,
                model_name=TARGET_GRAPHICS_MODEL,
                style_block=style_block
            )

            print(f"[~] [ComfyUI] Freeing VRAM after frame {sid}...")
            comfy.free_memory()
        else:
            print(f"[~] Кадр {sid}: Визуализация уже существует. Пропуск.")

    print(f"[+] Всего обработано карточек: {len(shots_list)}")

    # 5. Сборка холста-сетки Obsidian Canvas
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
            "md_path": f"03_Shots/{episode_folder}/{md_filename}",
            "img_path": f"03_Shots/{episode_folder}/{img_filename}"
        })

    canvas_gen.generate_storyboard(canvas_ready_shots, canvas_path, analysis_md_path=analysis_rel_path)
    print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ КАРТОЧКИ И ГРАФИКА ОТПРАВЛЕНЫ В OBSIDIAN!")

if __name__ == "__main__":
    run_pipeline()
