"""
ShotSerializer — unified JSON-based shot storage.

Shot data is stored in two formats:
    .md  — human-readable Obsidian card (for viewing in UI)
    .json — machine-readable canonical state (for pipeline operations)

The JSON file is the source of truth for:
    - shot_id, status, final_prompt, all metadata
    - prompt review status
    - validation errors

The .md file is a rendered "card" for Obsidian viewing.

Status lifecycle:
    complete     → shot is fully done (prompt + image)
    rebuild      → regenerate prompt only (keeps image)
    regenerate   → regenerate image only (keeps prompt)
    recreate     → full recreate: prompt + image

Usage:
    from pipeline.shot_serializer import ShotStatus, save_shot_json, load_shot_json, load_all_shots

    shot["status"] = ShotStatus.COMPLETE.value
    save_shot_json(shots_dir, shot)
    shot2 = load_shot_json(shots_dir, "001")
    all_shots = load_all_shots(base_dir, episode_folder)
"""

import os
import re
import json
import uuid
import glob
from enum import Enum
from typing import Optional


class ShotStatus(Enum):
    COMPLETE = "complete"
    REBUILD = "rebuild"
    REGENERATE = "regenerate"
    RECREATE = "recreate"


VALID_STATUSES = {s.value for s in ShotStatus}

# v2 schema version constant
SCHEMA_VERSION = "2.0"


def save_shot_json(shots_dir: str, shot: dict) -> str:
    """Save a shot dict as .json in the shots directory.

    Creates the directory if it doesn't exist.
    Always writes with schema_version = "2.0".

    Args:
        shots_dir: Path to the episode shots directory.
        shot: Shot dict with at least 'shot_id'.

    Returns:
        Path to the saved .json file.
    """
    sid = shot.get("shot_id", "unknown")
    os.makedirs(shots_dir, exist_ok=True)
    json_path = os.path.join(shots_dir, f"shot_{sid}.json")
    
    # Ensure schema_version is set on write
    shot["schema_version"] = SCHEMA_VERSION
    
    try:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(shot, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[-] [Serializer] Error saving {json_path}: {e}")
    return json_path


def load_shot_json(shots_dir: str, shot_id: str) -> Optional[dict]:
    """Load a single shot .json file by shot_id.

    Automatically upcasts v1 → v2 on read.

    Searches for shot_{id}.json first, then tries prefix matches.

    Args:
        shots_dir: Path to the episode shots directory.
        shot_id: The shot ID to load.

    Returns:
        Shot dict or None if not found.
    """
    if not os.path.isdir(shots_dir):
        return None

    # Exact match
    json_path = os.path.join(shots_dir, f"shot_{shot_id}.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return _upcast_if_needed(data, json_path)
        except Exception:
            pass

    # Prefix match (e.g. "001" matches "shot_001.json")
    for fname in os.listdir(shots_dir):
        if fname.startswith(f"shot_{shot_id}") and fname.endswith(".json"):
            fpath = os.path.join(shots_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return _upcast_if_needed(data, fpath)
            except Exception:
                continue

    return None


def load_all_shots(base_dir: str, episode_folder: str) -> list[dict]:
    """Load all shot .json files from an episode directory.

    Falls back to .md parsing if no .json files exist.
    Each shot is upcast v1→v2 on read.

    Args:
        base_dir: Project root directory.
        episode_folder: Episode folder name.

    Returns:
        List of shot dicts.
    """
    shots_dir = os.path.join(base_dir, "storyboard", "shots", episode_folder)
    if not os.path.isdir(shots_dir):
        print(f"[-] [Serializer] Shots directory not found: {shots_dir}")
        return []

    shots_list = []

    # Load all .json files
    json_files = sorted(glob.glob(os.path.join(shots_dir, "shot_*.json")))
    for json_path in json_files:
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                shot = json.load(f)
            if isinstance(shot, dict):
                shot = _upcast_if_needed(shot, json_path)
                shots_list.append(shot)
        except Exception as e:
            print(f"[-] [Serializer] Error loading {json_path}: {e}")

    # Fallback: parse .md if no .json files
    if not shots_list:
        md_files = sorted(glob.glob(os.path.join(shots_dir, "shot_*.md")))
        for md_path in md_files:
            shot = _parse_shot_md(md_path)
            if shot:
                shot = _upcast_if_needed(shot, md_path)
                shots_list.append(shot)

    return shots_list


def list_shots_by_status(base_dir: str, episode_folder: str) -> dict[str, list[dict]]:
    """Group shots by their status.

    Args:
        base_dir: Project root directory.
        episode_folder: Episode folder name.

    Returns:
        Dict mapping status -> list of shots.
    """
    shots = load_all_shots(base_dir, episode_folder)
    grouped: dict[str, list[dict]] = {}
    for shot in shots:
        status = shot.get("status", ShotStatus.COMPLETE.value)
        grouped.setdefault(status, []).append(shot)
    return grouped


def _parse_shot_md(md_path: str) -> Optional[dict]:
    """Parse a shot .md file into a shot dict (fallback reader)."""
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return None

    shot: dict = {"shot_id": "???", "status": ShotStatus.COMPLETE.value}

    # Extract YAML frontmatter
    fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if fm_match:
        yaml_text = fm_match.group(1)
        for line in yaml_text.splitlines():
            m = re.match(r'^shot_id:\s*"([^"]+)"', line)
            if m:
                shot["shot_id"] = m.group(1)
                continue
            m = re.match(r'^location:\s*"([^"]*)"', line)
            if m:
                shot["location"] = m.group(1)
                continue
            m = re.match(r'^status:\s*(\w+)', line)
            if m and m.group(1) in VALID_STATUSES:
                shot["status"] = m.group(1)
                continue
            m = re.match(r'^\s*-\s*"\[\[([^\]]+)\]\]"', line)
            if m:
                shot.setdefault("main_characters", []).append(m.group(1))
                continue

    # Extract description
    desc_match = re.search(r"### 🎬 Режиссерское описание\n(.+?)(?=\n###|\Z)", content, re.DOTALL)
    if desc_match:
        shot["cinematic_description"] = desc_match.group(1).strip()

    # Extract final_prompt
    prompt_match = re.search(r"### ✏️.*?\n```text\n(.*?)```", content, re.DOTALL)
    if prompt_match:
        shot["final_prompt"] = prompt_match.group(1).strip()

    return shot if shot.get("shot_id") != "???" else None


def ensure_status_field(shot: dict) -> dict:
    """Ensure a shot dict has a valid 'status' field.

    If missing or invalid, defaults to COMPLETE.

    Args:
        shot: Shot dict.

    Returns:
        The same shot dict with status set.
    """
    status = shot.get("status")
    if not status or status not in VALID_STATUSES:
        shot["status"] = ShotStatus.COMPLETE.value
    return shot


def migrate_md_to_json(shots_dir: str) -> int:
    """One-time migration: convert .md shot files to .json.

    For each .md file that has no corresponding .json file,
    parses the .md and saves as .json.

    Args:
        shots_dir: Path to the episode shots directory.

    Returns:
        Number of files migrated.
    """
    if not os.path.isdir(shots_dir):
        return 0

    migrated = 0
    md_files = sorted(glob.glob(os.path.join(shots_dir, "shot_*.md")))

    for md_path in md_files:
        basename = os.path.basename(md_path)
        json_path = md_path.replace(".md", ".json")

        if os.path.exists(json_path):
            continue  # Already migrated

        shot = _parse_shot_md(md_path)
        if shot:
            save_shot_json(shots_dir, shot)
            migrated += 1
            print(f"  [Migrated] {basename} → {os.path.basename(json_path)}")

    return migrated


# ---------------------------------------------------------------------------
# v1 → v2 Upcast Logic
# ---------------------------------------------------------------------------

def _upcast_if_needed(data: dict, source_path: str = "") -> dict:
    """Detect v1 (no schema_version) and upcast to v2 in memory.

    This is an "upcast on read" strategy — the file on disk is NOT modified
    until the first write via save_shot_json().

    Args:
        data: Shot dict loaded from disk.
        source_path: Path to source file (for episode inference).

    Returns:
        Upcasted v2 shot dict.
    """
    if data.get("schema_version") == SCHEMA_VERSION:
        return data  # Already v2

    return _upcast_v1_to_v2(data, source_path)


def _upcast_v1_to_v2(v1: dict, source_path: str = "") -> dict:
    """Convert a v1 shot dict to v2 schema.

    Args:
        v1: v1 shot dict.
        source_path: Path to source file (for episode inference).

    Returns:
        v2 shot dict.
    """
    v2 = dict(v1)
    v2["schema_version"] = SCHEMA_VERSION
    v2["uuid"] = v1.get("uuid", str(uuid.uuid4()))
    v2["shot_number"] = v1.get("shot_number", int(v1.get("shot_id", "0")))
    v2["scene_id"] = v1.get("scene_id", "scene_001")
    v2["episode_id"] = v1.get("episode_id", _infer_episode_from_path(source_path))

    # State + Status dual field
    v2["state"] = v1.get("state", "generated" if v1.get("generated_image") else "ready")
    v2["status"] = v1.get("status", "complete")

    # Prompt migration (only set if not already present)
    if "prompt" not in v2:
        v2["prompt"] = {
            "generated": v1.get("final_prompt", ""),
            "edited": "",
            "active": "generated"
        }

    # Style migration (only set if not already present)
    if "style" not in v2:
        v2["style"] = {
            "profile_id": v1.get("style_profile", "comic_black_white"),
            "override_tags": ""
        }

    # Render pipeline migration (only set if not already present)
    if "render_pipeline" not in v2:
        v2["render_pipeline"] = {
            "current_model": v1.get("model", "flux2"),
            "stage_a_blocking": {
                "image_file": "",
                "style_profile": "line_art_blocking",
                "status": "pending"
            },
            "stage_b_final": {
                "image_file": v1.get("generated_image", ""),
                "style_profile": v1.get("style_profile", "comic_black_white"),
                "status": "complete" if v1.get("generated_image") else "pending",
                "controlnet_weight": 0.75,
                "ip_adapter_enabled": False
            }
        }

    # References migration
    v2["references"] = {
        "character_refs": v1.get("reference_images", []),
        "location_refs": [],
        "composition_refs": []
    }

    return v2


def _infer_episode_from_path(path: str) -> str:
    """Try to infer episode_id from the file path.

    Looks for a pattern like 'epizod_1' or 'episode_1' in the path.

    Args:
        path: File path string.

    Returns:
        Inferred episode_id or 'unknown_episode'.
    """
    if not path:
        return "unknown_episode"
    
    # Normalize separators
    path = path.replace("\\", "/")
    
    # Look for common episode patterns
    match = re.search(r'(epizod[_\s]?\d+|episode[_\s]?\d+)', path, re.IGNORECASE)
    if match:
        return match.group(1).lower().replace(" ", "_")
    
    return "unknown_episode"