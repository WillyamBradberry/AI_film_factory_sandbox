"""
Shared utility functions for pipeline server and stages.

All standalone helper functions extracted from server.py to avoid duplication.
"""

import os
import re
import json


def load_config(config_dir: str) -> dict:
    """Load config.json from config directory."""
    config_path = os.path.join(config_dir, "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Ошибка загрузки config.json: {e}")
        return {}


def extract_title_from_draft(draft_content: str) -> str:
    """Extract H1 title from the beginning of a .md file."""
    for line in draft_content.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return "Untitled"


def extract_episode_number(draft_content: str) -> str:
    """Try to find episode number from draft text."""
    match = re.search(r'(?:эпизод|ep\.?)\s*(\d+)', draft_content, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r'(?:КП|KP)\s*(?:эпизод|ep\.?)?\s*(\d+)', draft_content, re.IGNORECASE)
    if match:
        return match.group(1)
    return "1"


def sanitize_filename(name: str) -> str:
    """Sanitize string for safe use as file/directory name."""
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = name.replace(' ', '_')
    name = re.sub(r'_+', '_', name).strip('_')
    return name or "Untitled"


def next_try_suffix(md_path: str, img_path: str) -> str:
    """Determine _tryN suffix for files if they already exist."""
    if not os.path.exists(md_path) and not os.path.exists(img_path):
        return ""

    base_md, ext_md = os.path.splitext(md_path)
    base_img, ext_img = os.path.splitext(img_path)

    n = 2
    while True:
        suffix = f"_try{n}"
        candidate_md = f"{base_md}{suffix}{ext_md}"
        candidate_img = f"{base_img}{suffix}{ext_img}"
        if not os.path.exists(candidate_md) and not os.path.exists(candidate_img):
            return suffix
        n += 1
        if n > 100:
            return f"_try{n}"


def draft_name_to_analysis_filename(draft_filename: str) -> str:
    """Convert draft filename to analysis filename."""
    base = os.path.splitext(draft_filename)[0].lower()
    match = re.search(r'(\d+)$', base)
    episode_num = match.group(1) if match else "1"
    return f"KP_epizod_{episode_num}.md"


def is_valid_shot(shot: dict) -> bool:
    """Check if shot dict has at least one valid field."""
    if not isinstance(shot, dict):
        return False
    desc = shot.get("description") or shot.get("cinematic_description") or ""
    chars = shot.get("characters") or shot.get("main_characters") or []
    location = shot.get("location") or ""
    if desc.strip():
        return True
    if isinstance(chars, list) and len(chars) > 0:
        valid_chars = [c for c in chars if c and str(c).strip()]
        if len(valid_chars) > 0:
            return True
    if location.strip() and location.strip().lower() != "неизвестно":
        return True
    return False


def normalize_shots(raw_shots_data) -> list:
    """Normalize varied shot data formats into a standard list of dicts."""
    shots_list = []
    if isinstance(raw_shots_data, dict):
        if "shots" in raw_shots_data:
            shots_list = raw_shots_data["shots"]
        else:
            first_val = list(raw_shots_data.values())[0] if raw_shots_data else None
            if isinstance(first_val, dict):
                shots_list = list(raw_shots_data.values())
            else:
                shots_list = [raw_shots_data]
    elif isinstance(raw_shots_data, list):
        shots_list = raw_shots_data
    return shots_list


def save_full_analysis_md(shots_list: list, analysis_path: str):
    """Save full LLM analysis into a single .md file."""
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
        for k in ["prompt", "reusable_prompt", "midjourney_prompt", "flux_prompt", "visual_prompt", "image_prompt"]:
            if shot.get(k):
                prompt = str(shot.get(k)).strip()
                break

        lines.append(f"## Кадр {sid}")
        lines.append("")
        lines.append(f"**Локация:** {location}")
        lines.append("")
        if chars:
            chars_str = ", ".join(str(c) for c in chars) if isinstance(chars, list) else str(chars)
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