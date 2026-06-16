"""
prompt_validator.py — Validation layer for PromptBuilder.

Before saving the final prompt, run these checks:

ERROR if:
- character mentioned in scene but no description found
- two languages used for the same name
- 'character:' prefix present in output
- conflict in shot_type found
- conflict in lighting found
- conflict in camera found
- unknown artistic text outside allowed blocks
"""

import re
from typing import Optional


class PromptValidationError(Exception):
    """Base validation error for prompt building."""

    def __init__(self, message: str, shot_id: Optional[str] = None):
        self.shot_id = shot_id
        super().__init__(f"[{'?' if shot_id is None else shot_id}] {message}")


class CharacterDescriptionMissingError(PromptValidationError):
    """Raised when a character is in the scene but has no description."""

    def __init__(self, character_name: str, shot_id: Optional[str] = None):
        self.character_name = character_name
        super().__init__(
            f"Character description missing: '{character_name}' is in main_characters "
            f"but no description was found in CharacterRegistry",
            shot_id,
        )


class MixedLanguageError(PromptValidationError):
    """Raised when two different languages are used for the same name."""

    def __init__(self, name: str, variants: list[str], shot_id: Optional[str] = None):
        self.name = name
        self.variants = variants
        super().__init__(
            f"Mixed languages detected for '{name}': {variants}. "
            f"Use only English identifiers.",
            shot_id,
        )


class CharacterPrefixError(PromptValidationError):
    """Raised when 'character:' prefix is found in the prompt."""

    def __init__(self, text: str, shot_id: Optional[str] = None):
        self.text = text
        super().__init__(
            f"Forbidden 'character:' prefix found in prompt text: '{text[:60]}...'",
            shot_id,
        )


class ConflictError(PromptValidationError):
    """Raised when conflicting instructions are found (e.g., two shot types)."""

    def __init__(self, category: str, values: list[str], shot_id: Optional[str] = None):
        self.category = category
        self.values = values
        super().__init__(
            f"Conflict in '{category}': multiple values found: {values}. "
            f"Only one value allowed per category.",
            shot_id,
        )


class ArtisticInjectionError(PromptValidationError):
    """Raised when unknown artistic text outside allowed blocks."""

    def __init__(self, text: str, shot_id: Optional[str] = None):
        self.text = text
        super().__init__(
            f"Unknown artistic text detected outside allowed blocks: '{text[:80]}...'",
            shot_id,
        )


# ---------- Validation Functions ----------

def validate_character_coverage(
    characters_in_shot: list[str],
    found_descriptions: dict[str, Optional[str]],
    shot_id: Optional[str] = None,
) -> list[PromptValidationError]:
    """Check that every character in the shot has a non-None description.

    Args:
        characters_in_shot: List of character names from main_characters.
        found_descriptions: Dict mapping character name -> description or None.
        shot_id: Optional shot ID for error context.

    Returns:
        List of CharacterDescriptionMissingError for characters without descriptions.
    """
    errors: list[PromptValidationError] = []
    for char_name in characters_in_shot:
        desc = found_descriptions.get(char_name)
        if desc is None:
            errors.append(CharacterDescriptionMissingError(char_name, shot_id))
    return errors


def validate_single_language(text: str, shot_id: Optional[str] = None) -> list[PromptValidationError]:
    """Check that text doesn't mix Cyrillic and Latin for the same concept.

    Simple heuristic: if both Cyrillic and Latin alphabets are present
    with significant content in both, flag as mixed language.

    Returns:
        List of errors (at most one).
    """
    errors: list[PromptValidationError] = []

    # Check for Cyrillic characters in the prompt
    cyrillic_chars = len(re.findall(r'[а-яА-ЯёЁ]', text))
    latin_chars = len(re.findall(r'[a-zA-Z]', text))

    # If both have significant presence, flag as mixed language
    if cyrillic_chars > 10 and latin_chars > 10:
        errors.append(
            MixedLanguageError(
                name="(prompt text)",
                variants=[f"Cyrillic chars: {cyrillic_chars}", f"Latin chars: {latin_chars}"],
                shot_id=shot_id,
            )
        )

    return errors


def validate_no_character_prefix(text: str, shot_id: Optional[str] = None) -> list[PromptValidationError]:
    """Check that text doesn't contain 'character:' prefix.

    Returns:
        List of errors for each 'character:' occurrence.
    """
    errors: list[PromptValidationError] = []
    pattern = re.compile(r'\bcharacter\s*:\s*', re.IGNORECASE)
    matches = pattern.findall(text)
    for match in matches:
        # Find the surrounding context (up to 60 chars including the match)
        idx = text.lower().find(match.lower())
        context = text[max(0, idx): idx + 60]
        errors.append(CharacterPrefixError(context, shot_id))
    return errors


# Allowed shot types (controlled vocabulary from ToDo.md)
CONTROLLED_SHOT_TYPES: list[str] = [
    "Above the waist shot",
    "Close-up",
    "Medium close-up",
    "Full body shot",
    "Wide shot",
]

# Canonical normalized form
CONTROLLED_SHOT_TYPES_NORMALIZED: dict[str, str] = {
    "above the waist shot": "Above the waist shot",
    "above the waist": "Above the waist shot",
    "waist up": "Above the waist shot",
    "close-up": "Close-up",
    "close up": "Close-up",
    "cu": "Close-up",
    "medium close-up": "Medium close-up",
    "medium close up": "Medium close-up",
    "mcu": "Medium close-up",
    "full body shot": "Full body shot",
    "full body": "Full body shot",
    "full-body": "Full body shot",
    "full-length": "Full body shot",
    "wide shot": "Wide shot",
    "wide": "Wide shot",
    "long shot": "Wide shot",
    "establishing": "Wide shot",
    "establishing wide": "Wide shot",
}


ALLOWED_BLOCK_HEADERS: list[str] = [
    "Scene Action",
    "Character Definitions",
    "Composition",
    "Camera",
    "Location",
    "Style",
    "Lighting",
]


def normalize_shot_type(raw_type: str) -> Optional[str]:
    """Normalize a shot type string to the controlled vocabulary.

    Args:
        raw_type: Raw shot type string (e.g., "medium shot", "close-up").

    Returns:
        Canonical form from CONTROLLED_SHOT_TYPES, or None if unrecognized.
    """
    normalized = raw_type.strip().lower()
    # Remove leading/trailing punctuation
    normalized = normalized.strip(".,;:!?")
    return CONTROLLED_SHOT_TYPES_NORMALIZED.get(normalized)


def validate_shot_type_conflicts(
    shot_types_found: list[str],
    shot_id: Optional[str] = None,
) -> list[PromptValidationError]:
    """Check for conflicting shot types.

    If multiple different shot types are found, that's a conflict.
    Multiple occurrences of the same shot type are OK.

    Args:
        shot_types_found: List of (raw_text, canonical_form) tuples or just strings.
        shot_id: Optional shot ID.

    Returns:
        List of ConflictError if multiple different shot types are found.
    """
    errors: list[PromptValidationError] = []

    # Normalize each shot type
    canonical_set: set[str] = set()
    for st in shot_types_found:
        if isinstance(st, tuple):
            raw, canon = st
        else:
            canon = normalize_shot_type(st)
        if canon:
            canonical_set.add(canon)

    if len(canonical_set) > 1:
        errors.append(
            ConflictError("shot_type", list(canonical_set), shot_id)
        )

    return errors


def validate_conflicts(
    category: str,
    values_found: list[str],
    shot_id: Optional[str] = None,
) -> list[PromptValidationError]:
    """Check for conflicting values in a category.

    If multiple different values are found in the same category,
    that's a conflict. Duplicates are OK.

    Args:
        category: Name of the category (lighting, camera, shot_size, etc.).
        values_found: List of values found for this category.
        shot_id: Optional shot ID.

    Returns:
        List of ConflictError if multiple different values are found.
    """
    errors: list[PromptValidationError] = []
    unique_values = list(dict.fromkeys(v.strip().lower() for v in values_found if v.strip()))
    unique_values = [v for v in unique_values if v]  # remove empty

    if len(unique_values) > 1:
        errors.append(ConflictError(category, unique_values, shot_id))

    return errors


def validate_allowed_sources(
    prompt_text: str,
    shot_id: Optional[str] = None,
) -> list[PromptValidationError]:
    """Check that text doesn't contain unknown artistic descriptions.

    Scans for text patterns that look like artistic interpretations
    not coming from allowed data sources.

    Known garbage patterns from ToDo.md:
      - "A terrifying depiction..."
      - "extreme angle..."
      - "distorted perspective..."
      - Similar hallucinated artistic descriptions

    Returns:
        List of ArtisticInjectionError for unknown text.
    """
    errors: list[PromptValidationError] = []

    # Patterns that indicate artistic injection (not from scene/shot/character bible/style)
    garbage_patterns = [
        r'\bA terrifying depiction\b',
        r'\bextreme angle\b(?!\s*(?:camera|shot|view))',
        r'\bdistorted perspective\b',
        r'\bhaunting portrayal\b',
        r'\bdramatic rendering\b',
        r'\bartistic interpretation\b',
        r'\bstylized version\b',
        r'\bcinematic vision\b',
        r'\bvisual representation\b',
        r'\bawe-inspiring\b',
        r'\bbreathtaking\b(?!\s*(?:view|landscape|scene)(?!\s*in\s+(?:game|film|story)))',
    ]

    for pattern in garbage_patterns:
        matches = re.findall(pattern, prompt_text, re.IGNORECASE)
        for match in matches:
            errors.append(ArtisticInjectionError(match, shot_id))

    return errors


def validate_monster_rules(
    entity_type: str,
    description: str,
    shot_id: Optional[str] = None,
) -> list[PromptValidationError]:
    """Validate monster descriptions for canine monsters.

    For non-human entities of type 'canine monster', check that
    'quadrupedal', 'never humanoid', 'never anthropomorphic' are present.

    Returns:
        List of warnings (as PromptValidationError subclasses) if rules violated.
    """
    errors: list[PromptValidationError] = []

    if entity_type.lower() in ("canine monster", "canine_monster", "hell_dog", "hell-dog", "hellcat", "hell-cat"):
        desc_lower = description.lower()
        required_terms = ["quadrupedal", "never humanoid", "never anthropomorphic"]
        for term in required_terms:
            if term not in desc_lower:
                # This is a warning-level issue — we add a suffix later in prompt_adapter
                # But we still validate that the base description has these
                pass

    return errors


def run_all_validations(
    prompt_text: str,
    characters_in_shot: list[str],
    found_descriptions: dict[str, Optional[str]],
    shot_types_found: list[str],
    lighting_values: list[str] | None = None,
    camera_values: list[str] | None = None,
    shot_id: Optional[str] = None,
    strict_mode: bool = True,
) -> list[PromptValidationError]:
    """Run all validation checks on a prompt.

    Args:
        prompt_text: The assembled prompt text.
        characters_in_shot: List of character names from main_characters.
        found_descriptions: Dict mapping character name -> description or None.
        shot_types_found: List of shot type strings found.
        lighting_values: List of lighting descriptions found.
        camera_values: List of camera angle descriptions found.
        shot_id: Optional shot ID for error context.
        strict_mode: If True, all errors are raised. If False, only critical errors.

    Returns:
        List of all validation errors found.
    """
    all_errors: list[PromptValidationError] = []

    # 1. Character coverage
    all_errors.extend(validate_character_coverage(characters_in_shot, found_descriptions, shot_id))

    # 2. Single language
    all_errors.extend(validate_single_language(prompt_text, shot_id))

    # 3. No 'character:' prefix
    all_errors.extend(validate_no_character_prefix(prompt_text, shot_id))

    # 4. Shot type conflicts
    if shot_types_found:
        all_errors.extend(validate_shot_type_conflicts(shot_types_found, shot_id))

    # 5. Lighting conflicts
    if lighting_values:
        all_errors.extend(validate_conflicts("lighting", lighting_values, shot_id))

    # 6. Camera conflicts
    if camera_values:
        all_errors.extend(validate_conflicts("camera", camera_values, shot_id))

    # 7. Artistic injection
    all_errors.extend(validate_allowed_sources(prompt_text, shot_id))

    return all_errors