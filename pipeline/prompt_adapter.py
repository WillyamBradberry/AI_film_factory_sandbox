"""
prompt_adapter.py — Prompt adaptation utilities for PromptBuilder.

Tasks:
1. Define controlled shot type vocabulary.
2. Resolve conflicts: if multiple values for one category, keep only one.
3. Filter character descriptions by shot type (visible body parts).
4. Inject monster suffix for canine monsters.
5. Filter monsters and ghosts.
6. NEW: Trim descriptions to word limits from rules file.
7. NEW: Build inline prose lines for characters and monster groups.
"""

import re
from typing import Optional


# ---------- Controlled Shot Type Vocabulary ----------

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
    # Generic/legacy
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
    """Normalize a shot type string to controlled vocabulary."""
    normalized = raw.strip().lower().strip(".,;:!?")
    return SHOT_TYPE_NORMALIZE.get(normalized)


# ---------- Monster Suffix Rules ----------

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

MONSTER_SUFFIX: str = "quadrupedal, never humanoid"


def get_monster_suffix(entity_name: str) -> Optional[str]:
    """Get the monster suffix for a given entity name."""
    normalized = entity_name.strip().lower()
    monster_type = MONSTER_TYPES.get(normalized)
    if monster_type == "canine monster":
        return MONSTER_SUFFIX
    return None


def is_canine_monster(entity_name: str) -> bool:
    """Return True if entity is a known canine monster type."""
    return MONSTER_TYPES.get(entity_name.strip().lower()) == "canine monster"


# ---------- Word Limit Trimming ----------

def trim_to_word_limit(text: str, max_words: int) -> str:
    """Trim text to at most max_words words, cutting at sentence boundary if possible.

    Strategy:
    1. If text is already within limit — return as-is.
    2. Try to cut at the last sentence boundary ('. ') before the limit.
    3. If no sentence boundary — cut at last comma before limit.
    4. Hard cut at word boundary as last resort.

    Args:
        text: Input text to trim.
        max_words: Maximum number of words allowed.

    Returns:
        Trimmed text string.
    """
    if not text:
        return ""

    words = text.split()
    if len(words) <= max_words:
        return text

    # Build truncated version up to max_words
    truncated = " ".join(words[:max_words])

    # Try to cut at last sentence boundary
    last_period = truncated.rfind(". ")
    if last_period > len(truncated) * 0.5:  # only if not cutting too much (>50% kept)
        return truncated[: last_period + 1].strip()

    # Try to cut at last comma
    last_comma = truncated.rfind(", ")
    if last_comma > len(truncated) * 0.5:
        return truncated[: last_comma].strip()

    # Hard cut at word boundary
    return truncated.strip()


# ---------- Inline Prose Builders ----------

def build_character_inline(
    char_name: str,
    description: str,
    shot_type: str,
    max_words: int = 45,
) -> str:
    """Build an inline prose line for a character.

    Format: "{Name}, {filtered description}."
    Never uses block headers or 'character:' prefix.

    Args:
        char_name: Character name (display form).
        description: Full description from CharacterRegistry.
        shot_type: Resolved shot type (for description filtering).
        max_words: Hard word limit for the description part.

    Returns:
        Inline prose string, e.g. "Komandante, a muscular bearded soldier in tactical gear."
    """
    filtered = filter_character_description(description, shot_type)
    trimmed = trim_to_word_limit(filtered, max_words)
    if not trimmed:
        return char_name

    # Ensure it reads as natural prose: "Name, description."
    trimmed = trimmed.rstrip(".,;")
    return f"{char_name}, {trimmed}."


def build_monster_group_line(
    monster_names: list[str],
    descriptions: dict[str, str],
    max_words: int = 50,
) -> str:
    """Build an inline prose line for one or more monsters.

    Rules:
    - Single monster: "{name}: {description}[, canine_suffix]."
    - Monster group (2+): "{name1} and {name2} are {merged compact description}[, canine_suffix]."

    For groups, descriptions are merged by taking shared key phrases from all
    descriptions, staying within max_words. The approach:
      1. Collect unique comma/period-separated segments from ALL descriptions.
      2. Deduplicate by normalized first 25 chars.
      3. Trim merged result to budget.

    Args:
        monster_names: List of monster entity keys in this shot.
        descriptions: Dict mapping entity key → description text (already trimmed/cleaned).
        max_words: Hard word limit for the entire monster line.

    Returns:
        Prose string for the monster(s).
    """
    if not monster_names:
        return ""

    any_canine = any(is_canine_monster(n) for n in monster_names)
    canine_suffix = f", {MONSTER_SUFFIX}" if any_canine else ""
    suffix_words = len(canine_suffix.split()) if canine_suffix else 0

    if len(monster_names) == 1:
        name = monster_names[0]
        desc = descriptions.get(name, "").strip().rstrip(".,;")
        desc_budget = max(max_words - suffix_words - len(name.split()) - 1, 8)
        trimmed = trim_to_word_limit(desc, desc_budget).rstrip(".,;")
        if trimmed:
            return f"{name}: {trimmed}{canine_suffix}."
        return f"{name}{canine_suffix}."

    # Group: collect unique segments from all descriptions
    names_str = " and ".join(monster_names)
    name_words = len(names_str.split()) + 1  # +1 for "are"
    desc_budget = max(max_words - suffix_words - name_words, 10)

    seen_keys: set[str] = set()
    merged_segments: list[str] = []

    for mname in monster_names:
        desc = descriptions.get(mname, "")
        for seg in re.split(r"[.,]+", desc):
            seg = seg.strip()
            if not seg:
                continue
            # Deduplicate by first 25 normalized chars
            key = re.sub(r"\s+", " ", seg.lower())[:25]
            if key not in seen_keys:
                seen_keys.add(key)
                merged_segments.append(seg)

    merged_desc = ", ".join(merged_segments)
    trimmed = trim_to_word_limit(merged_desc, desc_budget).rstrip(".,;")

    if trimmed:
        return f"{names_str} are {trimmed}{canine_suffix}."
    return f"{names_str}{canine_suffix}."


# ---------- Conflict Resolution ----------

def resolve_conflicts(category: str, values: list[str]) -> Optional[str]:
    """Resolve conflicting values for a single category.

    If multiple different values found, keep only the first one
    (priority-based resolution) and log a warning.
    """
    if not values:
        return None

    unique = list(dict.fromkeys(v.strip() for v in values if v.strip()))

    if len(unique) > 1:
        print(f"[~] Conflict resolved for '{category}': {unique} → '{unique[0]}'")
        return unique[0]

    return unique[0] if unique else None


# ---------- Shot Type Detection ----------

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
    "Close-up": ["head", "face", "neck", "shoulders", "hair"],
    "Medium close-up": ["head", "face", "neck", "shoulders", "chest", "upper torso"],
    "Above the waist shot": ["head", "face", "torso", "arms", "visible equipment"],
    "Full body shot": [],    # empty = full description
    "Wide shot": [],         # silhouette handled separately below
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

# Wide-shot silhouette keywords — only these matter at distance
WIDE_SHOT_KEYWORDS: dict[str, list[str]] = {
    "build": ["muscular", "slim", "lean", "tall", "short", "broad", "stocky"],
    "clothing": [
        "shirt", "pants", "jacket", "coat", "boots", "cap", "hat", "helmet",
        "armor", "vest", "tactical", "uniform", "khaki", "grey", "camouflage",
    ],
    "equipment": ["rifle", "gun", "holster", "knife", "harness", "weapon", "backpack", "pouch"],
}


def filter_character_description(
    description: str,
    shot_type: str,
    visible_parts: Optional[list[str]] = None,
) -> str:
    """Filter character description to only visible body parts for the shot type.

    Args:
        description: Full character description from CharacterRegistry.
        shot_type: Shot type (from CONTROLLED_SHOT_TYPES or internal key).
        visible_parts: Override list of visible body parts.

    Returns:
        Filtered description string.
    """
    if not description or not description.strip():
        return ""

    controlled = normalize_shot_type(shot_type) or shot_type

    # Full body — no filtering
    if controlled == "Full body shot":
        return description.strip()

    # Wide shot — silhouette only (build + clothing + equipment)
    if controlled == "Wide shot":
        desc_lower = description.lower()
        kept = []
        for segment in re.split(r"[.\n,]+", description):
            seg_lower = segment.lower().strip()
            if not seg_lower:
                continue
            matched = any(
                w in seg_lower
                for keywords in WIDE_SHOT_KEYWORDS.values()
                for w in keywords
            )
            if matched:
                kept.append(segment.strip())
        if kept:
            return ", ".join(kept)
        # Fallback: first descriptor before first comma/period
        first_part = description.split(",")[0].split(".")[0].strip()
        return first_part if len(first_part) > 10 else description.strip()[:60]

    if visible_parts is None:
        visible_parts = SHOT_TYPE_VISIBLE_PARTS.get(controlled, [])

    if not visible_parts:
        return description.strip()

    # Build allowed keyword set for visible parts
    allowed_keywords: set[str] = set()
    for part in visible_parts:
        part_lower = part.lower()
        if part_lower in BODY_PART_KEYWORDS:
            allowed_keywords.update(BODY_PART_KEYWORDS[part_lower])
        allowed_keywords.add(part_lower)

    # Split and filter by visible parts
    segments = re.split(r"[.\n]+", description)
    kept_segments = []
    general_keywords = [
        "color", "colour", "skin", "build", "age", "young",
        "old", "slim", "muscular", "lean", "tall", "short",
        "expression", "mood", "emotion", "intense", "calm",
        "rugged", "weathered", "scarred", "tattoo",
    ]

    for segment in segments:
        segment_stripped = segment.strip()
        if not segment_stripped:
            continue
        segment_lower = segment_stripped.lower()
        has_match = any(kw in segment_lower for kw in allowed_keywords)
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
        print(f"[~] prompt_adapter: all_monsters_in_story not provided, monsters not filtered: {enemies}")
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
NON_CHARACTER_NAMES: set[str] = {
    "мутанты", "mutants", "monster", "монстры", "monsters",
    "beasts", "зверьё", "звери", "creatures", "существа",
    "enemies", "враги", "pack", "стая",
}

# Mapping: generic enemy group names → specific enemy types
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


def extract_enemies_from_characters(characters: list[str]) -> list[str]:
    """Extract specific enemy names from generic enemy terms in characters list."""
    enemies = []
    for char in characters:
        char_lower = char.lower().strip()
        if char_lower in GENERIC_ENEMY_MAP:
            enemies.extend(GENERIC_ENEMY_MAP[char_lower])
    return list(dict.fromkeys(enemies))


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
        if char_lower in NON_CHARACTER_NAMES:
            print(f"[~] prompt_adapter: '{char}' filtered — generic enemy term, not a character")
            continue
        if char_lower in screenplay_lower:
            filtered.append(char)
        else:
            print(f"[~] prompt_adapter: character '{char}' filtered — not in screenplay")

    return filtered
