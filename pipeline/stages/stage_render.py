"""
Stage 4: Render — generates images via ComfyUI and saves shot cards (.md).

Input:
    shots_list: list[dict] — shots with final_prompt and reference_images from Stage 3
    config: dict — pipeline configuration
    base_dir: str — project root path
    episode_folder: str — folder name for output
    canvas_name: str — sanitized title for canvas filename

Output:
    dict with keys:
        - shots_list: list[dict] — shots with file paths added
        - canvas_path: str — path to generated canvas file
        - analysis_rel_path: str — relative path to analysis .md
"""

import os
from pipeline.comfy_client import ComfyUIClient
from pipeline.lm_studio_client import LMStudioClient
from pipeline.model_unloader import ModelUnloader
from pipeline.style_loader import load_style_from_template
from pipeline.server_utils import next_try_suffix, draft_name_to_analysis_filename, sanitize_filename
from pipeline.shot_serializer import ShotStatus, save_shot_json, ensure_status_field

TARGET_GRAPHICS_MODEL = "flux-2-klein-9b-fp8.safetensors"
DEFAULT_TARGET_STYLE = "Terminator 1"


def run_stage_render(
    shots_list: list,
    config: dict,
    base_dir: str,
    episode_folder: str,
    canvas_name: str,
    draft_filename: str = "unknown",
) -> dict:
    """Render images and save shot cards.

    For each shot:
    1. Builds the final prompt (already done in Stage 3)
    2. Generates the image via ComfyUI
    3. Saves a .md card with metadata and image reference

    Args:
        shots_list: Shots with final_prompt and reference_images from Stage 3.
        config: Pipeline configuration dict.
        base_dir: Project root directory.
        episode_folder: Output folder name (e.g., "epizod_1").
        canvas_name: Sanitized title for canvas filename.
        draft_filename: Original draft filename.

    Returns:
        dict with keys: shots_list, canvas_path, analysis_rel_path
    """
    print(f"[+] STAGE 4: Рендеринг {len(shots_list)} кадров...")

    if not shots_list:
        print("[-] STAGE 4: Нет кадров для рендеринга.")
        return {"shots_list": [], "canvas_path": "", "analysis_rel_path": ""}

    # Setup directories
    shots_dir = os.path.join(base_dir, "storyboard", "shots", episode_folder)
    storyboards_dir = os.path.join(base_dir, "storyboards")
    os.makedirs(shots_dir, exist_ok=True)
    os.makedirs(storyboards_dir, exist_ok=True)

    # Load style
    target_style = config.get("target_style") or DEFAULT_TARGET_STYLE
    style_block = load_style_from_template(target_style)
    if style_block:
        print(f"[+] Блок стиля загружен ({len(style_block)} chars)")
    else:
        print(f"[~] Стиль '{target_style}' не найден, генерация без стилевого блока.")
        style_block = ""

    # Initialize clients
    comfy = ComfyUIClient(
        server_address=config.get("comfyui_api_url", "http://127.0.0.1:8188"),
        comfyui_path=config.get("comfyui_path"),
        auto_start=config.get("auto_start_comfyui", True),
        startup_timeout=config.get("comfyui_startup_timeout", 120),
        launcher_path=config.get("comfyui_launcher_path"),
    )

    lm_studio = LMStudioClient(
        base_url=config.get("lm_studio_api_url", "http://localhost:1234"),
        launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None,
    )

    if config.get("auto_start_lm_studio", True):
        print("[~] Проверка доступности LM Studio перед рендерингом...")
        lm_studio.ensure_available(timeout=30)

    # Check ComfyUI and free VRAM
    providers = config.get("providers", {})
    comfy_required = providers.get("image_generation", "").lower() == "comfyui" or providers.get("text_generation", "").lower() != "gemini"

    if comfy_required:
        print("[+] Проверка ComfyUI и освобождение VRAM перед генерацией графики...")
        try:
            if lm_studio.is_available(timeout=2):
                ModelUnloader(lm_studio).free_vram()
        except Exception:
            pass

        if not comfy.ensure_gpu_free():
            print("[-] Не удалось гарантировать свободную VRAM ComfyUI. Прекращаю генерацию графики.")
            return {"shots_list": [], "canvas_path": "", "analysis_rel_path": ""}
    else:
        print("[~] ComfyUI не требуется для текущей конфигурации. Пропуск проверки.")

    model_unloader = ModelUnloader(lm_studio)
    actual_filenames = {}

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        # Ensure status field
        ensure_status_field(shot)

        sid = shot.get("shot_id") or shot.get("id") or "000"
        desc = shot.get("description") or shot.get("cinematic_description") or "Нет описания"
        final_prompt = shot.get("final_prompt", "")
        ref_images = shot.get("reference_images", [])

        # Build YAML for characters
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

        # # Build YAML for references
        # yaml_references = ""
        # if ref_images:
        #     ref_yaml_lines = []
        #     for ref_path in ref_images:
        #         rel_path = os.path.relpath(ref_path, base_dir)
        #         ref_yaml_lines.append(f'\n  - "[[{rel_path}]]"')
        #     yaml_references = "".join(ref_yaml_lines)
        
        # Build YAML for references
        yaml_references = ""
        if ref_images:
            ref_yaml_lines = []
            for ref_path in ref_images:
                # Исправлено: берём только имя файла, без длинного пути
                filename = os.path.basename(ref_path)
                ref_yaml_lines.append(f'\n  - "[[{filename}]]"')
            yaml_references = "".join(ref_yaml_lines)

        # Determine filenames with model+style suffix
        model_short = "flux2" if "flux" in TARGET_GRAPHICS_MODEL.lower() else "sdxl"
        style_short = sanitize_filename(target_style).lower()
        suffix_tag = f"_{model_short}_{style_short}"

        md_filename = f"shot_{sid}.md"
        img_filename = f"shot_{sid}{suffix_tag}.png"
        md_path_full = os.path.join(shots_dir, md_filename)
        img_path_full = os.path.join(shots_dir, img_filename)

        try_suffix = next_try_suffix(md_path_full, img_path_full)
        if try_suffix:
            md_filename = f"shot_{sid}{try_suffix}.md"
            img_filename = f"shot_{sid}{suffix_tag}{try_suffix}.png"
            md_path_full = os.path.join(shots_dir, md_filename)
            img_path_full = os.path.join(shots_dir, img_filename)

        actual_filenames[sid] = {
            "md_filename": md_filename,
            "img_filename": img_filename,
        }

        # Save .md card
        lines = [
            "---",
            "type: shot",
            f'shot_id: "{sid}"',
            f'characters:{yaml_characters}',
            f'location: "{location}"',
            f'style: "{target_style}"',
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
            f"![[AI_Film_Factory_Sandbox/storyboard/shots/{episode_folder}/{img_filename}]]",
        ]
        md_content = "\n".join(lines)

        with open(md_path_full, "w", encoding="utf-8") as f:
            f.write(md_content)

        # Generate image if not exists
        if not os.path.exists(img_path_full):
            print(f"[~] [LM Studio] Unloading model before frame {sid}...")
            model_unloader.free_vram(verbose=False)

            print(f"[~] [ComfyUI] Generating image for frame {sid}...")
            gen_result = comfy.generate_image(
                prompt=final_prompt,
                shot_id=sid,
                output_path=img_path_full,
                model_name=TARGET_GRAPHICS_MODEL,
                style_block=style_block,
            )
            if not gen_result.get("success"):
                print(f"[-] STAGE 4: Failed to generate image for shot {sid}: {gen_result.get('error')}")

            print(f"[~] [ComfyUI] Freeing VRAM after frame {sid}...")
            comfy.free_memory()
        else:
            print(f"[~] Кадр {sid}: Визуализация уже существует. Пропуск.")

        # Save shot as .json (canonical state)
        shot["shot_id"] = sid
        shot["generated_image"] = img_filename
        shot["status"] = ShotStatus.COMPLETE.value
        save_shot_json(shots_dir, shot)

    print(f"[+] STAGE 4: Всего обработано карточек: {len(shots_list)}")

    # Build canvas
    canvas_path = os.path.join(storyboards_dir, f"{canvas_name}.canvas")
    analysis_filename = draft_name_to_analysis_filename(draft_filename)
    analysis_rel_path = f"AI_Film_Factory_Sandbox/storyboard/shots/{analysis_filename}"

    return {
        "shots_list": shots_list,
        "canvas_path": canvas_path,
        "analysis_rel_path": analysis_rel_path,
        "actual_filenames": actual_filenames,
    }