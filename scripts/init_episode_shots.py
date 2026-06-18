"""
init_episode_shots.py — Bootstrap .json shot files for a new episode.

Reads the analysis .md file and creates initial .json files for each shot.

Usage:
    python scripts/init_episode_shots.py                      # Auto-detect from config
    python scripts/init_episode_shots.py --draft ideas_test   # Specific draft
    python scripts/init_episode_shots.py --episode epizod_1   # Specific episode folder
    python scripts/init_episode_shots.py --status rebuild     # Initial status (default: complete)
"""

import os
import sys
import re
import argparse
import json
import glob

# Add parent dir to path
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from pipeline.server_utils import (
    load_config, extract_title_from_draft, extract_episode_number,
    sanitize_filename, draft_name_to_analysis_filename
)
from pipeline.shot_serializer import ShotStatus, save_shot_json, ensure_status_field


SHOTS_BASE = os.path.join(PROJECT_ROOT, "storyboard", "shots")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")


def parse_analysis_md(analysis_path: str) -> list[dict]:
    """Parse an analysis .md file and extract shot data.

    Returns:
        List of shot dicts with shot_id, location, main_characters, cinematic_description.
    """
    if not os.path.exists(analysis_path):
        print(f"[-] Analysis file not found: {analysis_path}")
        return []

    with open(analysis_path, "r", encoding="utf-8") as f:
        content = f.read()

    shots = []
    # Split by ## Кадр headings
    parts = re.split(r'(?=^## Кадр\s+)', content, flags=re.MULTILINE)

    for part in parts:
        m = re.match(r'^## Кадр\s+(\S+)', part)
        if not m:
            continue

        shot_id = m.group(1)
        shot: dict = {
            "shot_id": shot_id,
            "status": ShotStatus.COMPLETE.value,
        }

        # Extract location
        loc_m = re.search(r'\*\*Локация:\*\*\s*(.*?)(?:\n|$)', part)
        if loc_m:
            shot["location"] = loc_m.group(1).strip()

        # Extract characters
        chars_m = re.search(r'\*\*Персонажи:\*\*\s*(.*?)(?:\n|$)', part)
        if chars_m:
            chars_text = chars_m.group(1).strip()
            if chars_text and chars_text != "—":
                shot["main_characters"] = [c.strip() for c in chars_text.split(",") if c.strip()]

        # Extract enemies/monsters
        enemies_m = re.search(r'\*\*(?:Враги|Монстры|Противники):\*\*\s*(.*?)(?:\n|$)', part)
        if enemies_m:
            enemies_text = enemies_m.group(1).strip()
            if enemies_text and enemies_text != "—":
                shot["enemies"] = [e.strip() for e in enemies_text.split(",") if e.strip()]

        # Extract description (full text after header until next ## or end)
        desc_m = re.search(
            r'###\s*🎬\s*(?:Режиссерское\s+описание|Описание|Краткое\s+описание)?\s*\n(.*?)(?=\n##|\n\*\*|\Z)',
            part, re.DOTALL
        )
        if desc_m:
            shot["cinematic_description"] = desc_m.group(1).strip()

        # Extract camera info
        cam_m = re.search(r'\*\*(?:Камера|Тип кадра):\*\*\s*(.*?)(?:\n|$)', part)
        if cam_m:
            shot["camera"] = cam_m.group(1).strip()

        # v2 structure (only set if not already present)
        if "render_pipeline" not in shot:
            shot["render_pipeline"] = {
                "current_model": "flux2",
                "stage_a_blocking": {
                    "image_file": "",
                    "style_profile": "line_art_blocking",
                    "status": "pending"
                },
                "stage_b_final": {
                    "image_file": "",
                    "style_profile": "comic_black_white",
                    "status": "pending",
                    "controlnet_weight": 0.75,
                    "ip_adapter_enabled": False
                }
            }
        if "style" not in shot:
            shot["style"] = {"profile_id": "comic_black_white", "override_tags": ""}
        if "prompt" not in shot:
            shot["prompt"] = {"generated": "", "edited": "", "active": "generated"}

        shots.append(shot)

    return shots


def init_episode(
    draft_filename: str,
    episode_folder: str = None,
    initial_status: str = ShotStatus.COMPLETE.value,
) -> int:
    """Create .json shot files for an episode from its analysis.

    Args:
        draft_filename: Draft filename (e.g., "ideas_test.md").
        episode_folder: Episode folder name. If None, derived from draft.
        initial_status: Initial status for each shot.

    Returns:
        Number of shots created.
    """
    config = load_config(CONFIG_DIR)
    if not config:
        print("[-] Could not load config")
        return 0

    # Derive episode folder
    if not episode_folder:
        episode_folder = sanitize_filename(os.path.splitext(draft_filename)[0])

    # Find analysis file
    analysis_filename = draft_name_to_analysis_filename(draft_filename)
    analysis_path = os.path.join(SHOTS_BASE, analysis_filename)

    if not os.path.exists(analysis_path):
        # Try alternative naming
        alt_names = [
            f"analysis_{episode_folder}.md",
            f"full_analysis_{episode_folder}.md",
            f"analysis_{draft_filename.replace('.md', '')}.md",
        ]
        for alt in alt_names:
            alt_path = os.path.join(SHOTS_BASE, alt)
            if os.path.exists(alt_path):
                analysis_path = alt_path
                break

    if not os.path.exists(analysis_path):
        print(f"[-] No analysis file found for '{draft_filename}'")
        print(f"    Looked in: {SHOTS_BASE}")
        print(f"    Expected: {analysis_filename}")
        return 0

    print(f"[+] Analysis file: {analysis_path}")

    # Parse analysis
    shots = parse_analysis_md(analysis_path)
    if not shots:
        print("[-] No shots found in analysis")
        return 0

    print(f"[+] Found {len(shots)} shots in analysis")

    # Create episode directory
    shots_dir = os.path.join(SHOTS_BASE, episode_folder)
    os.makedirs(shots_dir, exist_ok=True)

    # Check for existing .json files (don't overwrite)
    existing = glob.glob(os.path.join(shots_dir, "shot_*.json"))
    if existing:
        print(f"[!] Episode directory already has {len(existing)} .json files")
        print(f"    Skipping shots that already have .json files")

    created = 0
    skipped = 0

    for shot in shots:
        sid = shot.get("shot_id", "???")
        json_path = os.path.join(shots_dir, f"shot_{sid}.json")

        if os.path.exists(json_path):
            skipped += 1
            continue

        shot["status"] = initial_status
        ensure_status_field(shot)
        save_shot_json(shots_dir, shot)
        created += 1
        print(f"  [+] Created shot_{sid}.json (status={initial_status})")

    print(f"\n[+] Done: {created} created, {skipped} skipped (existing), {len(shots)} total")
    print(f"    Episode folder: {shots_dir}")

    return created


def main():
    parser = argparse.ArgumentParser(
        description="Bootstrap .json shot files from analysis .md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/init_episode_shots.py                        Auto-detect from config
  python scripts/init_episode_shots.py --draft ideas_test     Specific draft
  python scripts/init_episode_shots.py --status rebuild       Mark all as rebuild
        """,
    )
    parser.add_argument("--draft", type=str, default=None, help="Draft filename")
    parser.add_argument("--episode", type=str, default=None, help="Episode folder name")
    parser.add_argument(
        "--status", type=str, default="complete",
        choices=["complete", "rebuild", "regenerate", "recreate"],
        help="Initial status for shots (default: complete)",
    )

    args = parser.parse_args()

    # Auto-detect draft from config
    draft = args.draft
    if not draft:
        config = load_config(CONFIG_DIR)
        if config:
            draft = config.get("draft_filename", "ideas_test.md")
        else:
            draft = "ideas_test.md"

    init_episode(
        draft_filename=draft,
        episode_folder=args.episode,
        initial_status=args.status,
    )


if __name__ == "__main__":
    main()