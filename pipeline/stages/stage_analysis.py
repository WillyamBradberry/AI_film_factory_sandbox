import os

"""
Stage 1: Analysis — reads draft, splits into scenes, analyzes with DirectorAgent.

Input:
    draft_content: str — raw text of the script draft
    config: dict — pipeline configuration
    base_dir: str — project root path

Output:
    dict with keys:
        - shots_list: list[dict] — raw shots from DirectorAgent
        - title: str — extracted title
        - episode_num: str — extracted episode number
        - episode_folder: str — folder name for output
        - canvas_name: str — sanitized title for canvas filename
        - draft_filename: str — original filename
"""

from pipeline.director_agent import DirectorAgent
from pipeline.server_utils import (
    extract_title_from_draft,
    extract_episode_number,
    sanitize_filename,
    normalize_shots,
    is_valid_shot,
)

CHUNKED_THRESHOLD = 3600


def run_stage_analysis(draft_content: str, config: dict, base_dir: str, draft_filename: str = None) -> dict:
    """Analyze draft script and produce initial shot list.

    Args:
        draft_content: Raw text of the script draft.
        config: Pipeline configuration dict.
        base_dir: Project root directory.
        draft_filename: Original draft filename (for metadata).

    Returns:
        dict with keys: shots_list, title, episode_num, episode_folder, canvas_name, draft_filename
    """
    print("[+] STAGE 1: Анализ сценария...")

    agent = DirectorAgent(config, base_dir=base_dir)
    title = extract_title_from_draft(draft_content)
    episode_num = extract_episode_number(draft_content)
    episode_folder = sanitize_filename(os.path.splitext(draft_filename)[0]) if draft_filename else f"epizod_{episode_num}"
    canvas_name = sanitize_filename(title)

    # Analyze draft (chunked for large, direct for small)
    draft_length = len(draft_content)
    if draft_length > CHUNKED_THRESHOLD:
        print(f"[~] Черновик большой ({draft_length} символов > {CHUNKED_THRESHOLD}). Chunked анализ...")
        raw_shots_data = agent.analyze_draft_chunked(draft_content)
    else:
        print(f"[~] Черновик компактный ({draft_length} символов). Прямой анализ...")
        raw_shots_data = agent.analyze_draft_with_fallback(draft_content)

    # Normalize shots to list
    shots_list = normalize_shots(raw_shots_data)

    # Filter invalid shots
    valid_shots = [s for s in shots_list if isinstance(s, dict) and is_valid_shot(s)]
    filtered_count = len(shots_list) - len(valid_shots)
    if filtered_count > 0:
        print(f"[!] Отфильтровано {filtered_count} пустых/битых кадров (из {len(shots_list)})")

    # Renumber shot_ids sequentially
    for idx, shot in enumerate(valid_shots):
        if isinstance(shot, dict):
            shot["shot_id"] = idx + 1

    print(f"[+] STAGE 1: Получено {len(valid_shots)} валидных кадров")
    return {
        "shots_list": valid_shots,
        "title": title,
        "episode_num": episode_num,
        "episode_folder": episode_folder,
        "canvas_name": canvas_name,
        "draft_filename": draft_filename or "unknown",
    }