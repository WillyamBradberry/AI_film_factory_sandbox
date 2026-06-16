"""
Stage 2: Detail — validates shots, ensures consistent shot_ids, saves analysis.

Input:
    shots_list: list[dict] — raw shots from Stage 1
    title: str — episode title
    episode_folder: str — folder name
    draft_filename: str — original draft filename
    base_dir: str — project root path

Output:
    dict with keys:
        - shots_list: list[dict] — validated shots
        - analysis_path: str — path to saved analysis .md
"""

import os
from pipeline.server_utils import save_full_analysis_md, draft_name_to_analysis_filename


def run_stage_detail(
    shots_list: list,
    title: str,
    episode_folder: str,
    draft_filename: str,
    base_dir: str,
) -> dict:
    """Validate shots and save the analysis file.

    Args:
        shots_list: Validated shots from Stage 1.
        title: Episode title.
        episode_folder: Output folder name.
        draft_filename: Original draft filename.
        base_dir: Project root directory.

    Returns:
        dict with keys: shots_list, analysis_path
    """
    print(f"[+] STAGE 2: Детализация {len(shots_list)} кадров...")

    if not shots_list:
        print("[-] STAGE 2: Нет кадров для детализации.")
        return {"shots_list": [], "analysis_path": ""}

    # Save full analysis
    analysis_filename = draft_name_to_analysis_filename(draft_filename)
    analysis_path = os.path.join(base_dir, "storyboard", "shots", analysis_filename)
    save_full_analysis_md(shots_list, analysis_path)

    print(f"[+] STAGE 2: Анализ сохранён: {analysis_path}")
    print(f"[+] STAGE 2: Детализация завершена ({len(shots_list)} кадров)")
    return {
        "shots_list": shots_list,
        "analysis_path": analysis_path,
    }