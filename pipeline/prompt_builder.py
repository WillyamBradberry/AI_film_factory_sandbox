"""
PromptBuilder — structured prompt assembly for Flux2 Klein.

Each prompt is assembled from independent blocks:

1. Scene Action      — what happens
2. Character Definitions  — descriptions for all characters in frame
3. Composition       — framing and placement
4. Camera            — shot type from controlled vocabulary
5. Location          — single line
6. Style             — from Style Profile only
7. Lighting          — single scheme only

Validation layer ensures:
- Every character in main_characters has a description
- No 'character:' prefix
- No mixed languages
- No conflicting shot types / lighting / camera
- No artistic garbage outside allowed blocks
"""

import os
import re
import json
from typing import Optional
from pipeline.character_registry import CharacterRegistry
from pipeline.prompt_adapter import (
    detect_shot_type,
    normalize_shot_type,
    filter_character_description,
    filter_monsters_for_shot,
    filter_characters_for_shot,
    extract_enemies_from_characters,
    get_monster_suffix,
    resolve_conflicts,
    CONTROLLED_SHOT_TYPES,
)
from pipeline.prompt_validator import (
    PromptValidationError,
    CharacterDescriptionMissingError,
    CharacterPrefixError,
    ConflictError,
    ArtisticInjectionError,
    run_all_validations,
    validate_character_coverage,
    validate_no_character_prefix,
)
from pipeline.prompt_adapter import SHOT_TYPE_NORMALIZE as _STN

SHOT_TYPE_NORMALIZE = _STN

print("\033[36m    [!] prompt_builder init...\033[0m")


class SceneTemplateRegistry:
    """Scene template registry from scene_templates.json."""

    def __init__(self, base_dir: str):
        rules_dir = os.path.normpath(os.path.join(base_dir, "prompts"))
        self.templates_path = os.path.join(rules_dir, "templates", "scene_templates.json")
        # Fallback for backward compatibility
        if not os.path.exists(self.templates_path):
            self.templates_path = os.path.join(rules_dir, "scene_templates.json")
        self._templates: dict[str, dict] = {}
        self._load()

    def _load(self):
        if not os.path.exists(self.templates_path):
            print(f"[-] Scene template file not found: {self.templates_path}")
            return
        try:
            with open(self.templates_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._templates = data.get("templates", {})
            print(f"[+] Loaded scene templates: {len(self._templates)}")
        except Exception as e:
            print(f"[-] Error loading scene templates: {e}")

    def get_template(self, template_key: str) -> Optional[dict]:
        """Return template by key."""
        return self._templates.get(template_key.lower())

    def get_default_template(self) -> dict:
        """Return default template."""
        return self._templates.get("default", {})


# ---------- Prompt Block Assembly ----------


def _extract_composition_from_reusable(rp: str) -> str:
    """Extract [Composition] section from reusable_prompt."""
    match = re.search(r'\[Composition\]:\s*(.*?)(?=\n\[|\Z)', rp, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def _extract_lighting_from_reusable(rp: str) -> list[str]:
    """Extract lighting info from reusable_prompt."""
    lighting_values = []
    # Check [Lighting] section
    match = re.search(r'\[Lighting\]:\s*(.*?)(?=\n\[|\Z)', rp, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
        # Split by common delimiters
        lighting_values.extend(re.split(r'[,\n]+', text))

    # Also check cinematic_description for lighting keywords
    return [l.strip() for l in lighting_values if l.strip()]


def _extract_camera_from_reusable(rp: str) -> list[str]:
    """Extract camera info from reusable_prompt (angle, framing)."""
    camera_values = []
    # Check [Camera] section
    match = re.search(r'\[Camera\]:\s*(.*?)(?=\n\[|\Z)', rp, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
        camera_values.extend(re.split(r'[,\n]+', text))
    return [c.strip() for c in camera_values if c.strip()]


def _extract_shot_types_from_text(text: str) -> list[str]:
    """Extract all shot type mentions from text.

    Checks against controlled vocabulary and normalized forms.
    """
    found = []
    text_lower = text.lower()
    for raw, canonical in SHOT_TYPE_NORMALIZE.items():
        if raw in text_lower:
            found.append(canonical)
    return found


def _format_character_block(char_name: str, description: str) -> str:
    """Format a single character definition block.

    Uses: 'Character name: description'
    Never uses 'character: NAME' format.
    """
    return f"{char_name}: {description}"


def _format_monster_block(monster_name: str, description: str) -> str:
    """Format a monster definition block with optional suffix."""
    suffix = get_monster_suffix(monster_name)
    if suffix:
        return f"{monster_name}: {description}. {suffix}"
    return f"{monster_name}: {description}"


class PromptBuilder:
    """Structured prompt assembler for Flux2 Klein.

    Builds prompts from 7 independent blocks with validation layer.
    """

    def __init__(self, base_dir: str, config: Optional[dict] = None):
        """
        Args:
            base_dir: Project root directory (AI_Film_Factory_Sandbox).
            config: Project configuration.
        """
        self.base_dir = base_dir
        self.config = config or {}
        self.character_registry = CharacterRegistry(base_dir)
        self.scene_registry = SceneTemplateRegistry(base_dir)

    def build_prompt(
        self,
        shot_data: dict,
        style_key: Optional[str] = None,
        scene_type: Optional[str] = None,
        screenplay_characters: Optional[list[str]] = None,
        screenplay_monsters: Optional[list[str]] = None,
        style_block: Optional[str] = None,
    ) -> str:
        """Build final structured prompt from shot data.

        Args:
            shot_data: Shot data from DirectorAgent:
                - cinematic_description or description: scene action
                - main_characters or characters: list of character names
                - reusable_prompt: raw prompt with sections
                - location: location name
                - enemies: list of enemy names
            style_key: Style key (deprecated, use style_block).
            scene_type: Scene type (action, dialogue, etc.).
            screenplay_characters: All screenplay characters (for ghost filtering).
            screenplay_monsters: All screenplay monsters (for hybrid filtering).
            style_block: Visual style block from stylesheet.md.

        Returns:
            Structured prompt with [Block Name]: sections.

        Raises:
            PromptValidationError: If validation fails.
        """
        parts = []

        # Get shot ID for error context
        shot_id = shot_data.get("shot_id", "?")

        # ======== EXTRACT DATA ========

        # 1. Scene Action (cinematic_description)
        cinematic = shot_data.get("cinematic_description", "") or shot_data.get("description", "")
        if cinematic and cinematic.strip() not in ["...", "...", ""]:
            parts.append(("[Scene Action]:\n" + cinematic.strip()))

        # 2. Parse reusable_prompt for sections
        rp = shot_data.get("reusable_prompt", "")
        parsed_sections = self._parse_reusable_prompt(rp)

        # 3. Characters
        characters = shot_data.get("main_characters", [])
        if not characters and "subject" in parsed_sections:
            characters = self._extract_names_from_section(parsed_sections["subject"])

        # Extract enemies from generic terms BEFORE filtering characters
        # (e.g. "Мутанты" in main_characters → ["hell-dog", "hellcat"] in enemies)
        extracted_enemies = extract_enemies_from_characters(characters)
        if extracted_enemies:
            print(f"[~] prompt_builder: extracted enemies from generic terms: {extracted_enemies}")

        # Filter ghosts
        if screenplay_characters and characters:
            characters = filter_characters_for_shot(characters, screenplay_characters)

        # Build character definitions block
        # Track all found descriptions for validation
        found_descriptions: dict[str, Optional[str]] = {}
        character_lines = []
        monster_lines = []

        for char_name in characters:
            desc = self.character_registry.get_description(char_name)
            found_descriptions[char_name] = desc  # None if not found

            if desc:
                # Adaptive filtering by shot type
                composition_text = parsed_sections.get("composition", "")
                shot_type = detect_shot_type(
                    cinematic_description=cinematic,
                    composition=composition_text,
                    composition_from_reusable=rp,
                )
                filtered_desc = filter_character_description(desc, shot_type)
                # Use controlled shot type in output
                controlled_shot = normalize_shot_type(shot_type) or "Full body shot"
                character_lines.append(_format_character_block(char_name, filtered_desc or desc))
            else:
                # This will be caught by validation below
                character_lines.append(f"character: {char_name}")

        # 4. Enemies / monsters
        enemies = shot_data.get("enemies", [])
        if not enemies and "enemies" in parsed_sections:
            enemies = self._extract_names_from_section(parsed_sections["enemies"])
        # Merge extracted enemies from generic terms (backward compat)
        if extracted_enemies:
            for ee in extracted_enemies:
                if ee not in enemies:
                    enemies.append(ee)

        if enemies and screenplay_monsters is not None:
            enemies = filter_monsters_for_shot(enemies, screenplay_characters or [], screenplay_monsters)

        for monster_name in enemies:
            desc = self.character_registry.get_monster_description(monster_name)
            if desc:
                monster_lines.append(_format_monster_block(monster_name, desc))
            else:
                monster_lines.append(f"character: {monster_name}")

        all_character_lines = character_lines + monster_lines
        if all_character_lines:
            parts.append("[Character Definitions]:\n" + "\n".join(all_character_lines))

        # 5. Composition
        composition_text = parsed_sections.get("composition", "")
        if composition_text:
            parts.append("[Composition]:\n" + composition_text)

        # 6. Camera — detect shot type and use controlled vocabulary
        # Collect shot type candidates
        shot_type_candidates: list[str] = []
        detected = detect_shot_type(
            cinematic_description=cinematic,
            composition=composition_text,
            composition_from_reusable=rp,
        )
        controlled_detected = normalize_shot_type(detected)
        if controlled_detected:
            shot_type_candidates.append(controlled_detected)

        # Also check for explicit shot types in reusable_prompt and composition
        explicit_shot_types = _extract_shot_types_from_text(
            f"{cinematic} {composition_text} {rp}"
        )
        shot_type_candidates.extend(explicit_shot_types)

        # Resolve conflicts: if multiple shot types, keep first
        resolved_shot_type = resolve_conflicts("shot_type", shot_type_candidates)
        if not resolved_shot_type:
            resolved_shot_type = "Full body shot"

        # Collect camera info
        camera_values = _extract_camera_from_reusable(rp)
        # Also check cinematic description for camera keywords
        camera_keywords = ["eye level", "low angle", "high angle", "top down",
                           "bird's eye", "dutch angle", "overhead", "canted"]
        for kw in camera_keywords:
            if kw in cinematic.lower() or kw in composition_text.lower():
                camera_values.append(kw)

        resolved_camera = resolve_conflicts("camera", camera_values)

        camera_lines = [resolved_shot_type]
        if resolved_camera:
            camera_lines.append(resolved_camera)
        parts.append("[Camera]:\n" + "\n".join(camera_lines))

        # 7. Location
        location = shot_data.get("location", "")
        if not location and "composition" in parsed_sections:
            location = self._extract_location(parsed_sections["composition"])
        if location:
            parts.append("[Location]:\n" + f"location: {location}")

        # 8. Style
        if style_block:
            parts.append("[Style]:\n" + style_block)

        # 9. Lighting — collect and resolve conflicts
        lighting_values = _extract_lighting_from_reusable(rp)
        # Also check cinematic_description for lighting keywords
        lighting_keywords = [
            "harsh daylight", "soft light", "neon glow", "dark", "dim",
            "moody", "high contrast", "low light", "backlit", "silhouette",
            "ambient", "dramatic", "shadow", "bright", "overcast",
        ]
        for kw in lighting_keywords:
            if kw in cinematic.lower() or kw in composition_text.lower():
                lighting_values.append(kw)

        resolved_lighting = resolve_conflicts("lighting", lighting_values)
        if resolved_lighting:
            parts.append("[Lighting]:\n" + resolved_lighting)

        # ======== ASSEMBLE FINAL PROMPT ========
        final_prompt = "\n\n".join(parts)

        # Clean up: remove empty parts, normalize whitespace
        final_prompt = re.sub(r"\n{3,}", "\n\n", final_prompt)
        final_prompt = final_prompt.strip()

        # ======== VALIDATION ========
        # 1. Character coverage
        coverage_errors = validate_character_coverage(
            characters, found_descriptions, shot_id
        )
        if coverage_errors:
            # Raise the first error
            raise coverage_errors[0]

        # 2. No 'character:' prefix in final output
        prefix_errors = validate_no_character_prefix(final_prompt, shot_id)
        if prefix_errors:
            # We found 'character:' even after our attempt to avoid it
            # This is a fallback that shouldn't happen with new code, but validate anyway
            raise prefix_errors[0]

        # 3. Full validation suite
        # Pass RESOLVED values (not raw lists) — conflicts already resolved above
        shot_types_for_validation = [resolved_shot_type] if resolved_shot_type else []
        lighting_for_validation = [resolved_lighting] if resolved_lighting else []
        camera_for_validation = [resolved_camera] if resolved_camera else []
        validation_errors = run_all_validations(
            prompt_text=final_prompt,
            characters_in_shot=characters,
            found_descriptions=found_descriptions,
            shot_types_found=shot_types_for_validation,
            lighting_values=lighting_for_validation,
            camera_values=camera_for_validation,
            shot_id=shot_id,
        )
        if validation_errors:
            # Raise the first critical error
            raise validation_errors[0]

        return final_prompt

    def build_negative_prompt(
        self, style_key: Optional[str] = None
    ) -> str:
        """Return empty negative prompt (FLUX2 doesn't need one)."""
        return ""

    def get_reference_images(
        self, characters: list[str], max_images: int = 7
    ) -> list[str]:
        """Return paths to reference images for characters."""
        images = []
        for char_name in characters:
            if len(images) >= max_images:
                break
            img_path = self.character_registry.get_character_image_path(char_name)
            if img_path and os.path.exists(img_path):
                images.append(img_path)
        return images

    def _parse_reusable_prompt(self, rp: str) -> dict[str, str]:
        """Parse reusable_prompt into sections."""
        sections = {}
        pattern = r"\[([^\]]+)\]:\s*(.*?)(?=\n\[|$)"
        matches = re.findall(pattern, rp, re.DOTALL | re.IGNORECASE)
        for name, content in matches:
            sections[name.strip().lower()] = content.strip()
        return sections

    def _extract_names_from_section(self, section_text: str) -> list[str]:
        """Extract character names from a section."""
        if not section_text:
            return []
        names = re.split(r"[,\s]+(?:and|и)\s*|[,\s]+", section_text)
        return [n.strip() for n in names if n.strip()]

    def _extract_location(self, composition_text: str) -> str:
        """Extract location from composition text."""
        location_match = re.search(
            r"(?:location:?\s*|in\s+|at\s+)([a-zA-Z\s,]+?)(?:\.|$)",
            composition_text,
            re.IGNORECASE,
        )
        if location_match:
            return location_match.group(1).strip()
        return ""

    def _detect_scene_type(
        self, shot_data: dict, parsed_sections: dict
    ) -> str:
        """Detect scene type from shot data."""
        cinematic = (shot_data.get("cinematic_description", "") or shot_data.get("description", "")).lower()
        composition = parsed_sections.get("composition", "").lower()
        text = f"{cinematic} {composition}"

        if any(w in text for w in ["fight", "shoot", "run", "attack", "explode", "action"]):
            return "action"
        if any(w in text for w in ["talk", "speak", "dialogue", "conversation"]):
            return "dialogue"
        if any(w in text for w in ["wide", "panorama", "establish", "far"]):
            return "establishing"
        if any(w in text for w in ["monster", "horror", "scary", "terror", "hell"]):
            return "horror"
        if any(w in text for w in ["tension", "suspense", "danger", "threat"]):
            return "tension"

        return "default"