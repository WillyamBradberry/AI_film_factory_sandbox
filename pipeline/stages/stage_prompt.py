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

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        # Build final prompt с фильтрацией персонажей/монстров
        final_prompt = comfy.build_prompt_from_shot(
            shot_data=shot,
            base_dir=base_dir,
            config=config,
            screenplay_characters=screenplay_characters,
            screenplay_monsters=screenplay_monsters,
        )
        if not final_prompt or final_prompt == "```text":
            final_prompt = "(lineart style, comic book sketch) cinematic shot of scene, highly detailed"

        # Get reference images for characters in this shot
        chars_for_prompt = shot.get("main_characters") or shot.get("characters") or []
        ref_images = comfy.get_reference_images(
            characters=chars_for_prompt if isinstance(chars_for_prompt, list) else [],
            base_dir=base_dir,
            config=config,
        )

        shot["final_prompt"] = final_prompt
        shot["reference_images"] = ref_images or []

    print(f"[+] STAGE 3: Промпты собраны для {len(shots_list)} кадров")
    return {"shots_list": shots_list}