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


def run_stage_prompt(
    shots_list: list,
    config: dict,
    base_dir: str,
) -> dict:
    """Build final prompts for each shot.

    For each shot, uses PromptBuilder to assemble the final prompt
    (including character descriptions, style, scene template) and
    collects reference images for the characters in the shot.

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

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue

        # Build final prompt
        final_prompt = comfy.build_prompt_from_shot(
            shot_data=shot,
            base_dir=base_dir,
            config=config,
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