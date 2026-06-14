"""
md2json — Markdown to JSON parser for AI Film Factory pipeline.

Parses human-friendly Markdown (editable in Obsidian) into clean JSON
structures for Stages 1 (Story Analysis) and 2 (Shot Detailing).

Supported input formats:
  - Story analysis: heading per scene, key-value body
  - Shot detailing: heading per shot, key-value body

Usage:
    from md2json import parse_story_analysis, parse_shot_detail

    scenes = parse_story_analysis(markdown_text)
    shots  = parse_shot_detail(markdown_text)
"""

import re
import json
from typing import Any

print("\033[36m    [!] md2json init...\033[0m")

def _strip_frontmatter(text: str) -> str:
    """Remove YAML frontmatter (--- ... ---) from the beginning of text."""
    return re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, flags=re.DOTALL).strip()


def _split_by_headings(text: str, level: int = 2) -> list[tuple[str, str]]:
    """Split markdown into sections by headings of the given level (##, ### etc.).

    Returns list of (heading_text, body_text).
    """
    text = _strip_frontmatter(text)
    pattern = rf"^(#{{{level}}})\s+(.+)$"
    lines = text.splitlines()
    sections: list[tuple[str, str]] = []
    current_heading = None
    current_body: list[str] = []

    for line in lines:
        m = re.match(pattern, line.strip())
        if m:
            if current_heading is not None:
                sections.append((current_heading, "\n".join(current_body).strip()))
            current_heading = m.group(2).strip()
            current_body = []
        else:
            current_body.append(line)

    if current_heading is not None:
        sections.append((current_heading, "\n".join(current_body).strip()))

    return sections


def _extract_key_values(text: str) -> dict[str, Any]:
    """Extract key-value pairs from markdown list items like '- **Key**: Value'.

    Also handles:
    - plain '- Value' (no key)
    - '- **Key**: Value1, Value2' → list
    - multi-line continuations (indented)
    """
    result: dict[str, Any] = {}
    lines = text.splitlines()
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Match: - **Key**: value or * **Key**: value
        m = re.match(r"^[\*\-\+]\s+\*\*([^*]+)\*\*:\s*(.*)", stripped)
        if m:
            key = m.group(1).strip()
            val = m.group(2).strip()

            # Collect multi-line continuations
            i += 1
            while i < len(lines):
                cont = lines[i]
                if cont.strip() and (cont.startswith("  ") or cont.startswith("\t") or cont.strip().startswith("-") or cont.strip().startswith("*")):
                    # Check if it's a new key-value or sublist
                    if re.match(r"^[\s]*[\*\-\+]\s+\*\*", cont.strip()):
                        break
                    val += " " + cont.strip()
                    i += 1
                else:
                    break
            i -= 1  # will be incremented by loop

            # Deduce type: comma list → list[str], otherwise string
            if "," in val and not val.startswith("[") and len(val) < 200:
                items = [v.strip() for v in val.split(",") if v.strip()]
                result[key.lower()] = items if len(items) > 1 else items[0]
            else:
                result[key.lower()] = val

        elif stripped and not stripped.startswith("#") and not stripped.startswith("```"):
            # Check if this is a fragment continuation
            pass

        i += 1

    return result


def _extract_id_from_heading(heading: str) -> str:
    """Extract an ID from heading, e.g. 'Scene 001 — Title' → '001'."""
    m = re.search(r"(?:Scene|Shot)\s+([\w\-\.]+)", heading, re.IGNORECASE)
    if m:
        return m.group(1)
    # Fallback: return hash of heading
    return str(abs(hash(heading)) % 10000).zfill(4)


def parse_story_analysis(markdown_text: str) -> list[dict]:
    """Parse Stage 1 story analysis markdown into a list of scene dicts.

    Expected format:
        # Story Analysis: Episode X
        ## Scene 001 — Title
        - **Characters**: Name1, Name2
        - **Location**: Place
        - **Time**: Time
        - **Dramatic beat**: Description

    Returns:
        [{scene_id, title, characters[], location, time, dramatic_beat}]
    """
    sections = _split_by_headings(markdown_text, level=2)
    scenes: list[dict] = []

    for heading, body in sections:
        if not heading or not body:
            continue

        kv = _extract_key_values(body)
        scene = {
            "scene_id": _extract_id_from_heading(heading),
            "title": heading.split("—")[-1].strip() if "—" in heading else heading,
            "characters": kv.get("characters", []),
            "location": kv.get("location", ""),
            "time": kv.get("time", ""),
            "dramatic_beat": kv.get("dramatic beat", ""),
        }
        # Ensure characters is a list
        if isinstance(scene["characters"], str):
            scene["characters"] = [scene["characters"]]
        scenes.append(scene)

    return scenes


def parse_shot_detail(markdown_text: str) -> list[dict]:
    """Parse Stage 2 shot detailing markdown into a list of shot dicts.

    Expected format:
        # Shot 001a — Wide establishing
        ## Shot 001a — Title
        - **Camera**: wide shot
        - **Angle**: eye level
        - **Lighting**: warm golden hour
        - **Composition**: rule of thirds
        - **Characters**: Name1 (position), Name2
        - **Environment**: description
        - **Emotion**: feeling

    Returns:
        [{shot_id, camera, angle, lighting, composition, characters[], environment, emotion}]
    """
    sections = _split_by_headings(markdown_text)
    shots: list[dict] = []

    for heading, body in sections:
        if not heading or not body:
            continue

        kv = _extract_key_values(body)

        # Parse characters with positions
        raw_chars = kv.get("characters", [])
        if isinstance(raw_chars, str):
            raw_chars = [raw_chars]

        parsed_chars: list[dict] = []
        for entry in raw_chars:
            cm = re.match(r"^([^(]+?)\s*\(([^)]+)\)\s*$", entry.strip())
            if cm:
                parsed_chars.append({
                    "name": cm.group(1).strip(),
                    "position": cm.group(2).strip(),
                })
            else:
                parsed_chars.append({"name": entry.strip(), "position": ""})

        shot = {
            "shot_id": _extract_id_from_heading(heading),
            "title": heading.split("—")[-1].strip() if "—" in heading else heading,
            "camera": kv.get("camera", ""),
            "angle": kv.get("angle", ""),
            "lighting": kv.get("lighting", ""),
            "composition": kv.get("composition", ""),
            "characters": parsed_chars,
            "environment": kv.get("environment", ""),
            "emotion": kv.get("emotion", ""),
        }
        shots.append(shot)

    return shots


def markdown_to_json(markdown_text: str, output_path: str | None = None) -> str:
    """Auto-detect content (story analysis vs shot detail) and convert to JSON.

    Args:
        markdown_text: Raw markdown content.
        output_path: If provided, write JSON to this file.

    Returns:
        JSON string of the parsed data.
    """
    text_lower = markdown_text.lower()

    # Heuristic: if contains "scene" headings → story analysis
    # If contains "shot" headings → shot detail
    if re.search(r"^#{1,3}\s+scene\s+\d", text_lower, re.MULTILINE):
        data = parse_story_analysis(markdown_text)
    elif re.search(r"^#{1,3}\s+shot\s+\d", text_lower, re.MULTILINE):
        data = parse_shot_detail(markdown_text)
    else:
        # Fallback: try story analysis, then shot detail
        data = parse_story_analysis(markdown_text)
        if not data:
            data = parse_shot_detail(markdown_text)

    json_str = json.dumps(data, ensure_ascii=False, indent=2)

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_str)

    return json_str


def validate_scene_list(scenes: list[dict]) -> list[str]:
    """Validate a parsed scene list for required fields.

    Returns list of error messages (empty if valid).
    """
    errors: list[str] = []
    for i, scene in enumerate(scenes):
        if not scene.get("scene_id"):
            errors.append(f"Scene {i}: missing scene_id")
        if not scene.get("characters"):
            errors.append(f"Scene {i} ({scene.get('scene_id')}): missing characters")
        if not scene.get("location"):
            errors.append(f"Scene {i} ({scene.get('scene_id')}): missing location")
    return errors


def validate_shot_list(shots: list[dict]) -> list[str]:
    """Validate a parsed shot list for required fields.

    Returns list of error messages (empty if valid).
    """
    errors: list[str] = []
    for i, shot in enumerate(shots):
        if not shot.get("shot_id"):
            errors.append(f"Shot {i}: missing shot_id")
        if not shot.get("characters"):
            errors.append(f"Shot {i} ({shot.get('shot_id')}): missing characters")
    return errors