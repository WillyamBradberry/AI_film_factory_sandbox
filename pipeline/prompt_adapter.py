"""
prompt_adapter.py — Prompt adaptation utilities for PromptBuilder.

Tasks:
1. Define controlled shot type vocabulary (from ToDo.md).
2. Resolve conflicts: if multiple values for one category, keep only one.
3. Filter character descriptions by shot type.
4. Inject monster suffix for canine monsters.
5. Filter monsters and ghosts.
"""

import re
from typing import Optional


# ---------- Controlled Shot Type Vocabulary (ToDo.md §Shot Type Rules) ----------

CONTROLLED_SHOT_TYPES: list[str] = [
    "Above the waist shot",
    "Close-up",
    "Medium close-up",
    "Full body shot",
    "Wide shot",
]

# Normalization map: generic/legacy → controlled vocabulary
SHOT_TYPE_NORMALIZE: dict[str, str] = {
    "above the waist shot": "Above the waist shot",
    "above the waist": "Above the waist shot",
    "waist up": "Above the waist shot",
    "close-up": "Close-up",
    "close up": "Close-up",
    "cu": "Close-up",
    "closeup": "Close-up",
    "extreme close-up": "Close-up",
    "extreme close up": "Close-up",
    "medium close-up": "Medium close-up",
    "medium close up": "Medium close-up",
    "medium closeup": "Medium close-up",
    "mcu": "Medium close-up",
    "full body": "Full body shot",
    "full body shot": "Full body shot",
    "full-body": "Full body shot",
    "full-length": "Full body shot",
    "full length": "Full body shot",
    "whole body": "Full body shot",
    "full figure": "Full body shot",
    "wide shot": "Wide shot",
    "wide": "Wide shot",
    "long shot": "Wide shot",
    "establishing": "Wide shot",
    "establishing wide": "Wide shot",
    "panorama": "Wide shot",
    "extreme wide": "Wide shot",
    "extreme wide shot": "Wide shot",
    # Generic/legacy that should be mapped
    "medium shot": "Above the waist shot",
    "ms": "Above the waist shot",
    "american shot": "Above the waist shot",
    "cowboy shot": "Above the waist shot",
    "3/4 shot": "Above the waist shot",
    "knee shot": "Above the waist shot",
    "portrait": "Close-up",
    "face shot": "Close-up",
    "head and shoulders": "Close-up",
    "bust shot": "Medium close-up",
}


def normalize_shot_type(raw: str) -> Optional[str]:
    """Normalize a shot type string to controlled vocabulary.

    Args:
        raw: Raw shot type string (e.g., "medium shot", "close-up").

    Returns:
        Canonical form from CONTROLLED_SHOT_TYPES, or None if unrecognized.
    """
    normalized = raw.strip().lower().strip(".,;:!?")
    return SHOT_TYPE_NORMALIZE.get(normalized)


# ---------- Monster Suffix Rules (ToDo.md §Monster Rules) ----------

MONSTER_TYPES: dict[str, str] = {
    "hell-dog": "canine monster",
    "hell_dog": "canine monster",
    "hell dog": "canine monster",
    "hell-dog-white-death": "canine monster",
    "hellcat": "canine monster",
    "hell-cat": "canine monster",
    "hell cat": "canine monster",
    "barghest": "canine monster",
    "barghest-dog": "canine monster",
    "hellhound": "canine monster",
    "hell-hound": "canine monster",
}

MONSTER_SUFFIX: str = "quadrupedal, never humanoid, never anthropomorphic"


def get_monster_suffix(entity_name: str) -> Optional[str]:
    """Get the monster suffix for a given entity name.

    For canine monsters, returns the suffix that ensures
    the model doesn't generate human-animal hybrids.

    Args:
        entity_name: Name of the monster entity.

    Returns:
        Suffix string if entity is a known canine monster, else None.
    """
    normalized = entity_name.strip().lower()
    monster_type = MONSTER_TYPES.get(normalized)
    if monster_type == "canine monster":
        return MONSTER_SUFFIX
    return None


# ---------- Conflict Resolution (ToDo.md §5) ----------

def resolve_conflicts(category: str, values: list[str]) -> Optional[str]:
    """Resolve conflicting values for a single category.

    If multiple different values found, keep only the first one
    (priority-based resolution) and log a warning.

    Args:
        category: Category name (lighting, camera, shot_size)
        values: List of values found.

    Returns:
        Single value for the category, or None if no values.
    """
    if not values:
        return None

    # Deduplicate while preserving order
    unique = list(dict.fromkeys(v.strip() for v in values if v.strip()))

    if len(unique) > 1:
        print(f"[~] Conflict resolved for '{category}': {unique} → '{unique[0]}'")
        return unique[0]

    return unique[0] if unique else None


# ---------- Shot Type Detection (legacy, updated with controlled vocab) ----------

SHOT_TYPE_KEYWORDS: dict[str, list[str]] = {
    "Above the waist shot": [
        "above the waist", "waist up", "medium shot", "american shot",
        "knee shot", "3/4 shot", "cowboy shot", "ms",
    ],
    "Close-up": [
        "close-up", "close up", "cu", "closeup", "portrait", "face shot",
        "extreme close", "head and shoulders",
    ],
    "Medium close-up": [
        "medium close", "mcu", "shoulders up", "chest up", "bust shot",
    ],
    "Full body shot": [
        "full body", "full-length", "full length", "whole body",
        "full figure", "standing", "feet to head",
    ],
    "Wide shot": [
        "wide shot", "wide", "long shot", "establishing", "panorama",
        "extreme wide", "full scene", "distant",
    ],
}


def detect_shot_type(
    cinematic_description: str = "",
    composition: str = "",
    composition_from_reusable: str = "",
) -> str:
    """Heuristically detect shot type from text fields.

    Priority: explicit composition > cinematic_description > composition_from_reusable.

    Returns:
        One of CONTROLLED_SHOT_TYPES (default: "Full body shot").
    """
    text = " ".join(filter(None, [
        composition or "",
        cinematic_description or "",
        composition_from_reusable or "",
    ])).lower()

    if not text.strip():
        return "Full body shot"

    # Check from most specific to least
    for shot_type in [
        "Above the waist shot",
        "Medium close-up",
        "Close-up",
        "Full body shot",
        "Wide shot",
    ]:
        keywords = SHOT_TYPE_KEYWORDS.get(shot_type, [])
        for kw in keywords:
            if kw in text:
                return shot_type

    return "Full body shot"


# ---------- Character Description Filtering (by shot type / visible body parts) ----------

SHOT_TYPE_VISIBLE_PARTS: dict[str, list[str]] = {
    "Close-up": [
        "head", "face", "neck", "shoulders", "hair",
    ],
    "Medium close-up": [
        "head", "face", "neck", "shoulders", "chest", "upper torso",
    ],
    "Above the waist shot": [
        "head", "face", "torso", "arms", "visible equipment",
    ],
    "Full body shot": [],  # empty = full description
    "Wide shot": [],  # empty = full description (consistency matters more than brevity)
}

BODY_PART_KEYWORDS: dict[str, list[str]] = {
    "head": ["head", "skull", "scalp"],
    "face": ["face", "facial", "cheek", "jaw", "chin", "nose", "mouth", "lip"],
    "eyes": ["eyes", "eye", "iris", "pupil", "eyebrow", "gaze", "glance"],
    "hair": ["hair", "hairdo", "bangs", "ponytail", "braid", "haircut"],
    "neck": ["neck", "throat", "collar"],
    "shoulders": ["shoulder", "shoulders", "shoulder pad"],
    "chest": ["chest", "breast", "bosom"],
    "torso": ["torso", "body", "back", "waist", "belly", "stomach"],
    "arms": ["arm", "arms", "elbow", "forearm", "wrist", "hand", "hands", "fist"],
    "belt": ["belt", "waistband", "holster"],
    "upper legs": ["thigh", "thighs", "upper leg", "upper legs", "hips"],
    "legs": ["leg", "legs", "knee", "knees", "shin", "calves"],
    "feet": ["feet", "foot", "boot", "boots", "shoe", "shoes", "sneaker"],
    "equipment": [
        "vest", "armor", "jacket", "coat", "tactical", "gear",
        "weapon", "rifle", "gun", "holster", "pouch", "radio",
        "backpack", "pack",
    ],
    "clothing": [
        "shirt", "pants", "dress", "skirt", "hoodie", "sweater",
        "jacket", "coat", "boots", "shoes", "gloves", "hat", "cap",
        "uniform", "outfit", "attire",
    ],
}


def filter_character_description(
    description: str,
    shot_type: str,
    visible_parts: Optional[list[str]] = None,
) -> str:
    """Filter character description to only visible body parts for the shot type.

    If visible_parts is empty, description is not filtered (full body).
    If shot_type is "Wide shot", returns minimal silhouette description.

    Args:
        description: Full character description from CharacterRegistry.
        shot_type: Shot type (must be from CONTROLLED_SHOT_TYPES or internal key).
        visible_parts: Override list of visible body parts.

    Returns:
        Filtered description.
    """
    if not description or not description.strip():
        return ""

    # Normalize shot_type to controlled vocabulary key for lookup
    controlled = normalize_shot_type(shot_type) or shot_type

    # Full body or wide shot — no filtering
    if controlled in ("Full body shot",):
        return description.strip()

    if visible_parts is None:
        visible_parts = SHOT_TYPE_VISIBLE_PARTS.get(controlled, [])

    # Wide shot — minimal key descriptors only (build, clothing, visible equipment)
    if controlled == "Wide shot":
        if visible_parts == ["silhouette"]:
            # Use "key traits" keyword set: build, clothing, equipment
            wide_keywords = {
                "build": ["muscular", "slim", "lean", "tall", "short", "broad", "stocky"],
                "clothing": ["shirt", "pants", "jacket", "coat", "boots", "cap", "hat", "helmet",
                             "armor", "vest", "tactical", "uniform", "khaki", "grey", "camouflage"],
                "equipment": ["rifle", "gun", "holster", "knife", "harness", "weapon", "backpack", "pouch"],
            }
            desc_lower = description.lower()
            kept = []
            # Find matching segments in description
            for segment in re.split(r'[.\n,]+', description):
                seg_lower = segment.lower().strip()
                if not seg_lower:
                    continue
                # Check if segment contains build, clothing or equipment keyword
                matched = False
                for w in wide_keywords["build"] + wide_keywords["clothing"] + wide_keywords["equipment"]:
                    if w in seg_lower:
                        matched = True
                        break
                if matched:
                    kept.append(segment.strip())
            if kept:
                return ", ".join(kept)
            # Fallback to first part of description (before first comma or period)
            first_part = description.split(",")[0].split(".")[0].strip()
            if len(first_part) > 10:
                return first_part
            return description.strip()[:60]

    if not visible_parts:
        return description.strip()

    # Build keyword set for visible parts
    allowed_keywords: set[str] = set()
    for part in visible_parts:
        part_lower = part.lower()
        if part_lower in BODY_PART_KEYWORDS:
            allowed_keywords.update(BODY_PART_KEYWORDS[part_lower])
        allowed_keywords.add(part_lower)

    # Split description into segments and filter
    segments = re.split(r'[.\n]+', description)
    kept_segments = []

    for segment in segments:
        segment_stripped = segment.strip()
        if not segment_stripped:
            continue

        segment_lower = segment_stripped.lower()

        # Check if segment contains at least one visible part keyword
        has_match = any(kw in segment_lower for kw in allowed_keywords)

        # Keep general descriptors too
        general_keywords = [
            "color", "colour", "skin", "build", "age", "young",
            "old", "slim", "muscular", "lean", "tall", "short",
            "expression", "mood", "emotion", "intense", "calm",
            "rugged", "weathered", "scarred", "tattoo",
        ]
        is_general = any(gk in segment_lower for gk in general_keywords)

        if has_match or is_general:
            kept_segments.append(segment_stripped)

    result = ". ".join(kept_segments)
    return result.strip() if result else description.strip()


# ---------- Monster / Character Filtering ----------

def filter_monsters_for_shot(
    enemies: list[str],
    screenplay_characters: list[str],
    all_monsters_in_story: Optional[list[str]] = None,
) -> list[str]:
    """Filter monster list: remove those not in the screenplay."""
    if not enemies:
        return []

    if all_monsters_in_story is None:
        print(f"[~] prompt_adapter: all_monsters_in_story not provided, "
              f"monsters not filtered: {enemies}")
        return enemies

    filtered = []
    monsters_lower = {m.lower().strip() for m in all_monsters_in_story}

    for enemy in enemies:
        enemy_lower = enemy.lower().strip()
        if enemy_lower in monsters_lower:
            filtered.append(enemy)
        else:
            print(f"[~] prompt_adapter: monster '{enemy}' filtered — not in screenplay")

    return filtered


# Generic enemy/monster group names that should NOT be in main_characters
# These are group terms LLM sometimes puts in the characters list instead of enemies
NON_CHARACTER_NAMES: set[str] = {
    "мутанты", "mutants", "monster", "монстры", "monsters",
    "beasts", "зверьё", "звери", "creatures", "существа",
    "enemies", "враги", "pack", "стая",
}

# Mapping: generic enemy group names → specific enemy types
# Used to auto-populate 'enemies' when generic terms are found in main_characters
GENERIC_ENEMY_MAP: dict[str, list[str]] = {
    "мутанты": ["hell-dog", "hellcat"],
    "mutants": ["hell-dog", "hellcat"],
    "monster": ["hell-dog", "hellcat"],
    "монстры": ["hell-dog", "hellcat"],
    "monsters": ["hell-dog", "hellcat"],
    "beasts": ["hell-dog", "hellcat"],
    "зверьё": ["hell-dog", "hellcat"],
    "звери": ["hell-dog", "hellcat"],
    "creatures": ["hell-dog", "hellcat"],
    "существа": ["hell-dog", "hellcat"],
    "enemies": ["hell-dog", "hellcat"],
    "враги": ["hell-dog", "hellcat"],
    "pack": ["hell-dog", "hellcat"],
    "стая": ["hell-dog", "hellcat"],
}


def extract_enemies_from_characters(
    characters: list[str],
) -> list[str]:
    """Extract specific enemy names from generic enemy terms in characters list.

    When LLM puts generic terms like 'Мутанты' in main_characters,
    convert them to specific enemy types for the enemies list.

    Args:
        characters: List of character names (may contain generic enemy terms).

    Returns:
        List of specific enemy names extracted from generic terms.
    """
    enemies = []
    for char in characters:
        char_lower = char.lower().strip()
        if char_lower in GENERIC_ENEMY_MAP:
            enemies.extend(GENERIC_ENEMY_MAP[char_lower])
    return list(dict.fromkeys(enemies))  # deduplicate, preserve order


def filter_characters_for_shot(
    characters: list[str],
    screenplay_characters: list[str],
) -> list[str]:
    """Filter character list: remove ghosts not in the screenplay."""
    if not characters or not screenplay_characters:
        return characters

    screenplay_lower = {c.lower().strip() for c in screenplay_characters}
    filtered = []

    for char in characters:
        char_lower = char.lower().strip()
        # Skip generic enemy/monster group names
        if char_lower in NON_CHARACTER_NAMES:
            print(f"[~] prompt_adapter: '{char}' filtered — generic enemy term, not a character")
            continue
        if char_lower in screenplay_lower:
            filtered.append(char)
        else:
            print(f"[~] prompt_adapter: character '{char}' filtered — not in screenplay")

    return filtered
