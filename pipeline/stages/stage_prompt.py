"""
Stage 3: Prompt — builds final prompts for each shot using PromptBuilder.

Input:
    shots_list: list[dict] — validated shots from Stage 2
    config: dict — pipeline configuration
    base_dir: str — project root path

Output:
    dict with keys:
        - shots_list: list[dict] — shots with final_prompt and reference_images added
"""

from pipeline.prompt_builder import PromptBuilder
from pipeline.comfy_client import ComfyUIClient
from pipeline.prompt_validator import PromptValidationError
from pipeline.shot_serializer import ensure_status_field


def _extract_screenplay_characters(shots_list: list) -> list[str]:
    """Извлекает уникальный список персонажей из всех кадров сценария.

    Собирает main_characters/characters из каждого кадра и возвращает
    дедуплицированный список. Используется для фильтрации «призрачных»
    персонажей, которых нет в сценарии.
    """
    seen = set()
    result = []
    for shot in shots_list:
        if not isinstance(shot, dict):
            continue
        chars = shot.get("main_characters") or shot.get("characters") or []
        if isinstance(chars, str):
            chars = [c.strip() for c in chars.split(",") if c.strip()]
        for c in chars:
            c_lower = c.lower().strip()
            if c_lower and c_lower not in seen:
                seen.add(c_lower)
                result.append(c)
    return result


def _extract_screenplay_monsters(shots_list: list) -> list[str]:
    """Извлекает уникальный список монстров из кадров сценария.

    Собирает enemies из каждого кадра и возвращает дедуплицированный список.
    Используется для фильтрации гибридов и монстров, которых нет в сценарии.
    """
    seen = set()
    result = []
    for shot in shots_list:
        if not isinstance(shot, dict):
            continue
        enemies = shot.get("enemies") or []
        if isinstance(enemies, str):
            enemies = [e.strip() for e in enemies.split(",") if e.strip()]
        for e in enemies:
            e_lower = e.lower().strip()
            if e_lower and e_lower not in seen:
                seen.add(e_lower)
                result.append(e)
    return result


def run_stage_prompt(
    shots_list: list,
    config: dict,
    base_dir: str,
) -> dict:
    """Build final prompts for each shot.

    For each shot, uses PromptBuilder to assemble the final prompt
    (including character descriptions, style, scene template) and
    collects reference images for the characters in the shot.

    Списки персонажей и монстров сценария собираются ОДИН раз
    и передаются в PromptBuilder для фильтрации.

    Args:
        shots_list: Validated shots from Stage 2.
        config: Pipeline configuration dict.
        base_dir: Project root directory.

    Returns:
        dict with keys: shots_list (enriched with final_prompt, reference_images)
    """
    print(f"[+] STAGE 3: Сборка промптов для {len(shots_list)} кадров...")

    if not shots_list:
        print("[-] STAGE 3: Нет кадров для сборки промптов.")
        return {"shots_list": []}

    prompt_builder = PromptBuilder(base_dir, config)
    comfy = ComfyUIClient(
        server_address=config.get("comfyui_api_url", "http://127.0.0.1:8188"),
        comfyui_path=config.get("comfyui_path"),
        auto_start=False,
        launcher_path=config.get("comfyui_launcher_path"),
    )

    # Собираем списки персонажей и монстров сценария (для фильтрации)
    screenplay_characters = _extract_screenplay_characters(shots_list)
    screenplay_monsters = _extract_screenplay_monsters(shots_list)
    print(f"[+] STAGE 3: Персонажи сценария: {screenplay_characters}")
    if screenplay_monsters:
        print(f"[+] STAGE 3: Монстры сценария: {screenplay_monsters}")

    # Загружаем блок визуального стиля (если указан target_style)
    style_block = None
    target_style = config.get("target_style")
    if target_style:
        from pipeline.style_loader import load_style_from_template
        style_block = load_style_from_template(target_style)

    valid_shots = []
    failed_shots = 0

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        shot_id = shot.get("shot_id", "?")

        # Build final prompt с фильтрацией персонажей/монстров
        try:
            final_prompt = comfy.build_prompt_from_shot(
                shot_data=shot,
                base_dir=base_dir,
                config=config,
                screenplay_characters=screenplay_characters,
                screenplay_monsters=screenplay_monsters,
                style_block=style_block,
            )
            if not final_prompt or final_prompt == "```text":
                final_prompt = "(lineart style, comic book sketch) cinematic shot of scene, highly detailed"
        except PromptValidationError as e:
            # shot_id is already embedded in PromptValidationError via shot_id param
            print(f"[-] STAGE 3: Shot {shot_id} validation failed: {e}")
            print(f"    Shot skipped due to validation error.")
            failed_shots += 1
            continue
        except Exception as e:
            print(f"[-] STAGE 3: Shot {shot_id} unexpected error: {type(e).__name__}: {e}")
            print(f"    Shot skipped due to unexpected error.")
            failed_shots += 1
            continue

        # Get reference images for characters in this shot
        chars_for_prompt = shot.get("main_characters") or shot.get("characters") or []
        ref_images = comfy.get_reference_images(
            characters=chars_for_prompt if isinstance(chars_for_prompt, list) else [],
            base_dir=base_dir,
            config=config,
        )

        shot["final_prompt"] = final_prompt
        shot["reference_images"] = ref_images or []
        ensure_status_field(shot)

        # Ensure v2 prompt block exists
        if "prompt" not in shot:
            shot["prompt"] = {"generated": "", "edited": "", "active": "generated"}
        shot["prompt"]["generated"] = final_prompt

        valid_shots.append(shot)

    print(f"[+] STAGE 3: Промпты собраны для {len(valid_shots)} кадров ({failed_shots} ошибок, {len(shots_list) - len(valid_shots) - failed_shots} пропущено)")
    if failed_shots > 0:
        print(f"[!] STAGE 3: Внимание! {failed_shots} кадров пропущены из-за ошибок валидации.")
    return {"shots_list": valid_shots}
