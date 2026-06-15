"""
prompt_adapter.py — Адаптивная фильтрация описаний персонажей по плану камеры.

Задачи:
1. Определяет тип плана (shot_type) по тексту cinematic_description/composition.
2. Фильтрует описание персонажа: оставляет только видимые части тела.
3. Фильтрует монстров: убирает, если они не указаны в сценарии.
4. Убирает «призрачных» персонажей, которых нет в списке сценария.
"""

import re
from typing import Optional


# Маппинг shot_type → список частей тела, которые должны описываться
SHOT_TYPE_VISIBLE_PARTS: dict[str, list[str]] = {
    "extreme_close_up": [
        "head", "face", "eyes", "hair", "forehead", "eyebrows",
    ],
    "close_up": [
        "head", "face", "neck", "shoulders", "hair",
    ],
    "medium_close_up": [
        "head", "face", "neck", "shoulders", "chest", "upper torso",
    ],
    "medium_shot": [
        "head", "face", "torso", "arms", "visible equipment",
    ],
    "american_shot": [
        "head", "face", "torso", "arms", "belt", "upper legs", "equipment",
    ],
    "full_body": [],  # пусто = всё тело, полное описание
    "extreme_wide_shot": ["silhouette"],  # минимальное описание
    "wide_shot": [],  # всё тело + окружение
}

# Ключевые слова для эвристического определения shot_type
SHOT_TYPE_KEYWORDS: dict[str, list[str]] = {
    "extreme_close_up": [
        "ecu", "extreme close", "eyes only", "face only", "extreme close-up",
        "micro close", "just the eyes",
    ],
    "close_up": [
        "close-up", "close up", "cu", "portrait", "face shot",
        "head and shoulders", "bust shot",
    ],
    "medium_close_up": [
        "medium close", "mcu", "shoulders up", "chest up",
    ],
    "medium_shot": [
        "medium shot", "waist up", "ms", "from the waist",
        "torso shot", "mid shot",
    ],
    "american_shot": [
        "american shot", "knee shot", "3/4 shot", "cowboy shot",
        "from the knees", "thigh up",
    ],
    "full_body": [
        "full body", "full-length", "full length", "standing",
        "full figure", "whole body", "feet to head",
    ],
    "extreme_wide_shot": [
        "extreme wide", "ews", "tiny figure", "vast", "distant",
        "establishing wide", "bird's eye",
    ],
    "wide_shot": [
        "wide shot", "wide angle", "long shot", "ls",
        "panorama", "establishing", "full scene",
    ],
}

# Ключевые слова, описывающие части тела / одежду для фильтрации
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


def detect_shot_type(
    cinematic_description: str = "",
    composition: str = "",
    composition_from_reusable: str = "",
) -> str:
    """Эвристически определяет тип плана по текстовым полям кадра.

    Приоритет: explicit composition > cinematic_description > composition_from_reusable.

    Returns:
        Один из ключей SHOT_TYPE_VISIBLE_PARTS (default: "full_body").
    """
    text = " ".join(filter(None, [
        composition or "",
        cinematic_description or "",
        composition_from_reusable or "",
    ])).lower()

    if not text.strip():
        return "full_body"

    # Проверяем от коротких к более длинным (чтобы EWS не ловился на "wide")
    # Сначала extreme variants
    for shot_type in [
        "extreme_close_up",
        "medium_close_up",
        "close_up",
        "american_shot",
        "medium_shot",
        "extreme_wide_shot",
        "full_body",
        "wide_shot",
    ]:
        keywords = SHOT_TYPE_KEYWORDS.get(shot_type, [])
        for kw in keywords:
            if kw in text:
                return shot_type

    return "full_body"


def filter_character_description(
    description: str,
    shot_type: str,
    visible_parts: Optional[list[str]] = None,
) -> str:
    """Фильтрует описание персонажа, оставляя только видимые части тела.

    Если visible_parts пустой — описание не фильтруется (full body).
    Если shot_type = "extreme_wide_shot" — возвращает минимальное описание.

    Args:
        description: Полное описание персонажа из CharacterRegistry.
        shot_type: Тип плана (из detect_shot_type).
        visible_parts: Список видимых частей тела (переопределяет SHOT_TYPE_VISIBLE_PARTS).

    Returns:
        Отфильтрованное описание.
    """
    if not description or not description.strip():
        return ""

    # Если full_body или wide_shot — не фильтруем
    if shot_type in ("full_body", "wide_shot"):
        return description.strip()

    if visible_parts is None:
        visible_parts = SHOT_TYPE_VISIBLE_PARTS.get(shot_type, [])

    # extreme_wide_shot — только силуэт
    if shot_type == "extreme_wide_shot":
        return "silhouette figure, minimal detail"

    if not visible_parts:
        return description.strip()

    # Строим набор ключевых слов для видимых частей
    allowed_keywords: set[str] = set()
    for part in visible_parts:
        part_lower = part.lower()
        if part_lower in BODY_PART_KEYWORDS:
            allowed_keywords.update(BODY_PART_KEYWORDS[part_lower])
        allowed_keywords.add(part_lower)

    # Разбиваем описание на предложения/фразы и фильтруем
    # Используем разделители: точка, запятая, перенос строки
    segments = re.split(r'[.\n]+', description)
    kept_segments = []

    for segment in segments:
        segment_stripped = segment.strip()
        if not segment_stripped:
            continue

        segment_lower = segment_stripped.lower()

        # Проверяем, содержит ли сегмент хотя бы одно ключевое слово видимой части
        has_match = any(kw in segment_lower for kw in allowed_keywords)

        # Также сохраняем «общие» сегменты (цвет, тип телосложения, возраст и т.д.)
        general_keywords = [
            "color", "colour", "skin", "build", "体型", "age", "young",
            "old", "slim", "muscular", "lean", "tall", "short",
            "expression", "mood", "emotion", "intense", "calm",
            "rugged", "weathered", "scarred", "tattoo",
        ]
        is_general = any(gk in segment_lower for gk in general_keywords)

        if has_match or is_general:
            kept_segments.append(segment_stripped)

    result = ". ".join(kept_segments)
    return result.strip() if result else description.strip()


def filter_monsters_for_shot(
    enemies: list[str],
    screenplay_characters: list[str],
    all_monsters_in_story: Optional[list[str]] = None,
) -> list[str]:
    """Фильтрует список монстров кадра: убирает тех, кто не в сценарии.

    Args:
        enemies: Список имён монстров из shot_data["enemies"] или авто-поиска.
        screenplay_characters: Список всех персонажей (включая монстров) из сценария.
        all_monsters_in_story: Список имён монстров, которые реально есть в сценарии.
                              Если None — используются все enemies (нет фильтрации).

    Returns:
        Отфильтрованный список монстров.
    """
    if not enemies:
        return []

    if all_monsters_in_story is None:
        # Если список монстров сценария не передан — не фильтруем
        # (но логируем предупреждение)
        print(f"[~] prompt_adapter: all_monsters_in_story не передан, "
              f"монстры не фильтруются: {enemies}")
        return enemies

    filtered = []
    monsters_lower = {m.lower().strip() for m in all_monsters_in_story}

    for enemy in enemies:
        enemy_lower = enemy.lower().strip()
        if enemy_lower in monsters_lower:
            filtered.append(enemy)
        else:
            print(f"[~] prompt_adapter: монстр '{enemy}' отфильтрован — нет в сценарии")

    return filtered


def filter_characters_for_shot(
    characters: list[str],
    screenplay_characters: list[str],
) -> list[str]:
    """Фильтрует список персонажей кадра: убирает «призраков».

    Args:
        characters: Список имён персонажей из shot_data["main_characters"].
        screenplay_characters: Список всех персонажей, упомянутых в сценарии.

    Returns:
        Отфильтрованный список персонажей.
    """
    if not characters or not screenplay_characters:
        return characters

    screenplay_lower = {c.lower().strip() for c in screenplay_characters}
    filtered = []

    for char in characters:
        char_lower = char.lower().strip()
        if char_lower in screenplay_lower:
            filtered.append(char)
        else:
            print(f"[~] prompt_adapter: персонаж '{char}' отфильтрован — нет в сценарии")

    return filtered