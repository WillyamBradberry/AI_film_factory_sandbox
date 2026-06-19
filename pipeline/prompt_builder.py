"""
PromptBuilder — structured prompt assembly, prose-first approach.

Prompt format (from flux2klein_rules.md):

    {scene_action prose}
    {characters inline prose}
    {monsters inline prose}
    [Camera]: {shot_type}
    [Location]: {location}
    [Style]: {style_block}
    [Lighting & Color]: {lighting}

Key changes vs previous version:
- [Scene Action]: and [Character Definitions]: block headers REMOVED from output.
  Flux2 Klein reads prose naturally; block headers break semantic flow.
- Characters rendered as inline prose: "Name, key traits."
- Monster groups merged into one line when 2+ types share a shot.
- Word limits loaded from the active rules file (flux2klein_rules.md).
  Swapping to sdxl_rules.md changes limits automatically.
- Validation unchanged — errors still raised for missing character descriptions,
  mixed languages, 'character:' prefix, conflicting shot types / lighting / camera.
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
    build_character_inline,
    build_monster_group_line,
    resolve_conflicts,
    CONTROLLED_SHOT_TYPES,
    SHOT_TYPE_NORMALIZE,
    trim_to_word_limit,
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
from pipeline.prompt_rules import DEFAULT_WORD_LIMITS

SHOT_TYPE_NORMALIZE = SHOT_TYPE_NORMALIZE

print("\033[36m    [!] prompt_builder init...\033[0m")


class SceneTemplateRegistry:
    """Scene template registry from scene_templates.json."""

    def __init__(self, base_dir: str):
        rules_dir = os.path.normpath(os.path.join(base_dir, "prompts"))
        self.templates_path = os.path.join(rules_dir, "templates", "scene_templates.json")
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
        return self._templates.get(template_key.lower())

    def get_default_template(self) -> dict:
        return self._templates.get("default", {})


# ---------- Internal helpers ----------

def _extract_lighting_from_reusable(rp: str) -> list[str]:
    """Extract lighting values from reusable_prompt [Lighting] section."""
    match = re.search(r'\[Lighting[^\]]*\]:\s*(.*?)(?=\n\[|\Z)', rp, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
        return [l.strip() for l in re.split(r'[,\n]+', text) if l.strip()]
    return []


def _extract_camera_from_reusable(rp: str) -> list[str]:
    """Extract camera angle info from reusable_prompt [Camera] section."""
    match = re.search(r'\[Camera\]:\s*(.*?)(?=\n\[|\Z)', rp, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
        return [c.strip() for c in re.split(r'[,\n]+', text) if c.strip()]
    return []


def _extract_shot_types_from_text(text: str) -> list[str]:
    """Extract all shot type mentions from text against controlled vocabulary."""
    found = []
    text_lower = text.lower()
    for raw, canonical in SHOT_TYPE_NORMALIZE.items():
        if raw in text_lower:
            found.append(canonical)
    return found


def _extract_scene_action(cinematic: str, max_words: int) -> str:
    """Clean and trim the scene action text.

    Removes any accidental block headers that the LLM may have injected,
    then trims to max_words.
    """
    if not cinematic:
        return ""

    # Strip injected block headers (LLM sometimes echoes them)
    cleaned = re.sub(
        r"^\s*\[(Scene Action|Character Definitions|Subject[^\]]*)\]:\s*",
        "",
        cinematic,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    cleaned = cleaned.strip()

    return trim_to_word_limit(cleaned, max_words)


def _strip_artistic_meta(text: str) -> str:
    """Remove cinematic meta-language that confuses flux2-klein.

    Phrases like "A terrifying depiction of...", "rendered in black and white
    lineart style", "featuring clean ink contours" are self-referential and
    instruct the model about the image format rather than describing what to draw.
    """
    meta_patterns = [
        r"(?:A|an)\s+terrifying depiction of\s+",
        r"rendered in\s+[^,.]+(?:style|format)",
        r"featuring\s+clean\s+ink\s+contours?",
        r"in\s+(?:a\s+)?black\s+and\s+white\s+(?:comic\s+book\s+)?lineart\s+style",
        r"with\s+(?:clean\s+)?ink\s+contours?\s+and\s+stark\s+high[- ]contrast\s+sketch\s+shading",
        r"stark\s+high[- ]contrast\s+sketch\s+shading",
    ]
    for pattern in meta_patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)

    # Collapse multiple spaces/commas/periods left by removal
    text = re.sub(r"[,\s]{2,}", " ", text)
    # Fix leading punctuation on a sentence: ", The foo" → "The foo"
    text = re.sub(r"^[,.\s]+", "", text)
    text = re.sub(r"\.\s+,\s*", ". ", text)
    text = text.strip(" ,.")
    return text


class PromptBuilder:
    """Structured prompt assembler.

    Builds prose-first prompts from shot data, applying word limits
    loaded from the active prompt rules file (e.g. flux2klein_rules.md).
    """

    def __init__(self, base_dir: str, config: Optional[dict] = None):
        self.base_dir = base_dir
        self.config = config or {}
        self.character_registry = CharacterRegistry(base_dir)
        self.scene_registry = SceneTemplateRegistry(base_dir)

        # Load word limits from active rules file if available
        self._word_limits: dict[str, int] = dict(DEFAULT_WORD_LIMITS)
        self._load_word_limits()

    def _load_word_limits(self):
        """Attempt to load word limits from the configured rules file."""
        try:
            from pipeline.prompt_rules import PromptRulesRegistry
            registry = PromptRulesRegistry(self.config, self.base_dir)
            rule_set = registry.get_rule_set()
            if rule_set:
                loaded = rule_set.get_word_limits()
                self._word_limits.update(loaded)
                print(f"[+] prompt_builder: word limits loaded from '{rule_set.name}'")
            else:
                print(f"[~] prompt_builder: no rules file configured, using defaults")
        except Exception as e:
            print(f"[~] prompt_builder: could not load word limits ({e}), using defaults")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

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

        Prose section (scene + characters + monsters) is assembled first,
        followed by structured [Block]: fields for Camera, Location, Style, Lighting.

        Args:
            shot_data: Shot data dict from DirectorAgent:
                - cinematic_description or description
                - main_characters or characters
                - reusable_prompt
                - location
                - enemies
            style_key: Deprecated; use style_block.
            scene_type: Optional scene type hint.
            screenplay_characters: Full screenplay character list (ghost filtering).
            screenplay_monsters: Full screenplay monster list (hybrid filtering).
            style_block: Visual style block text from stylesheet.

        Returns:
            Final prompt string.

        Raises:
            PromptValidationError: On validation failure.
        """
        wl = self._word_limits
        shot_id = shot_data.get("shot_id", "?")

        # ── 1. Resolve shot type first (needed for character filtering) ──────
        cinematic_raw = (
            shot_data.get("cinematic_description", "")
            or shot_data.get("description", "")
        )
        rp = shot_data.get("reusable_prompt", "")
        parsed_sections = self._parse_reusable_prompt(rp)
        composition_text = parsed_sections.get("composition", "")

        detected_shot = detect_shot_type(
            cinematic_description=cinematic_raw,
            composition=composition_text,
            composition_from_reusable=rp,
        )
        # Also check explicit shot type mentions in all text
        explicit_shots = _extract_shot_types_from_text(
            f"{cinematic_raw} {composition_text} {rp}"
        )
        all_shot_candidates = [normalize_shot_type(detected_shot) or detected_shot] + explicit_shots
        resolved_shot_type = resolve_conflicts("shot_type", all_shot_candidates) or "Full body shot"

        # ── 2. Characters ─────────────────────────────────────────────────────
        characters = shot_data.get("main_characters", []) or shot_data.get("characters", [])
        if not characters and "subject" in parsed_sections:
            characters = self._extract_names_from_section(parsed_sections["subject"])

        # Extract enemies from generic terms before filtering
        extracted_enemies = extract_enemies_from_characters(characters)
        if extracted_enemies:
            print(f"[~] prompt_builder: extracted enemies from generic terms: {extracted_enemies}")

        if screenplay_characters and characters:
            characters = filter_characters_for_shot(characters, screenplay_characters)

        # Build character prose lines
        found_descriptions: dict[str, Optional[str]] = {}
        character_prose_lines: list[str] = []

        for char_name in characters:
            desc = self.character_registry.get_description(char_name)
            found_descriptions[char_name] = desc

            if desc:
                inline = build_character_inline(
                    char_name=char_name,
                    description=desc,
                    shot_type=resolved_shot_type,
                    max_words=wl.get("character_single", 45),
                )
                character_prose_lines.append(inline)
            else:
                # Will be caught by validation below; placeholder keeps structure
                character_prose_lines.append(f"{char_name} (no description found)")

        # ── 3. Monsters/Enemies ───────────────────────────────────────────────
        enemies: list[str] = shot_data.get("enemies", []) or []
        if not enemies and "enemies" in parsed_sections:
            enemies = self._extract_names_from_section(parsed_sections["enemies"])
        for ee in extracted_enemies:
            if ee not in enemies:
                enemies.append(ee)

        if enemies and screenplay_monsters is not None:
            enemies = filter_monsters_for_shot(enemies, screenplay_characters or [], screenplay_monsters)

        monster_prose_line = ""
        if enemies:
            monster_descriptions: dict[str, str] = {}
            for monster_name in enemies:
                desc = self.character_registry.get_monster_description(monster_name)
                if desc:
                    # Strip meta-language before applying word limits
                    clean_desc = _strip_artistic_meta(desc)
                    # Per-monster budget: use single or group limit
                    budget = (
                        wl.get("monster_single", 40)
                        if len(enemies) == 1
                        else wl.get("monster_group", 50)
                    )
                    monster_descriptions[monster_name] = trim_to_word_limit(clean_desc, budget)
                else:
                    monster_descriptions[monster_name] = monster_name

            monster_prose_line = build_monster_group_line(
                monster_names=enemies,
                descriptions=monster_descriptions,
                max_words=wl.get("monster_group", 50),
            )

        # ── 4. Scene Action (prose) ───────────────────────────────────────────
        # Clean and trim the director's description
        scene_action = _extract_scene_action(
            cinematic_raw,
            max_words=wl.get("scene_action", 70),
        )

        # ── 5. Assemble prose block ───────────────────────────────────────────
        prose_parts: list[str] = []

        if scene_action:
            prose_parts.append(scene_action)

        if character_prose_lines:
            # Join characters: each on its own sentence, flowing naturally
            prose_parts.append(" ".join(character_prose_lines))

        if monster_prose_line:
            prose_parts.append(monster_prose_line)

        prose_block = "\n".join(prose_parts)

        # ── 6. Structured fields ──────────────────────────────────────────────
        structured_parts: list[str] = []

        # [Camera]
        # camera_values contains angle modifiers (eye level, low angle etc.) — NOT shot type
        # shot type goes first, then optional angle modifier
        camera_values = _extract_camera_from_reusable(rp)
        camera_keywords = ["eye level", "low angle", "high angle", "top down",
                           "bird's eye", "dutch angle", "overhead", "canted"]
        for kw in camera_keywords:
            if kw in cinematic_raw.lower() or kw in composition_text.lower():
                camera_values.append(kw)
        # Remove any shot-type strings that crept into camera_values
        shot_type_strings = {s.lower() for s in CONTROLLED_SHOT_TYPES}
        camera_values = [v for v in camera_values if v.strip().lower() not in shot_type_strings]
        resolved_camera = resolve_conflicts("camera", camera_values)

        camera_line = resolved_shot_type
        if resolved_camera and resolved_camera.lower() != resolved_shot_type.lower():
            camera_line += f", {resolved_camera}"
        structured_parts.append(f"[Camera]: {camera_line}")

        # [Location]
        location = shot_data.get("location", "")
        if not location and "composition" in parsed_sections:
            location = self._extract_location(parsed_sections["composition"])
        if location:
            loc_trimmed = trim_to_word_limit(location, wl.get("location", 12))
            structured_parts.append(f"[Location]: {loc_trimmed}")

        # [Style]
        if style_block:
            style_trimmed = trim_to_word_limit(style_block, wl.get("style", 40))
            structured_parts.append(f"[Style]: {style_trimmed}")

        # [Lighting & Color]
        lighting_values = _extract_lighting_from_reusable(rp)
        lighting_keywords = [
            "harsh daylight", "soft light", "neon glow", "dark", "dim",
            "moody", "high contrast", "low light", "backlit", "silhouette",
            "ambient", "dramatic", "shadow", "bright", "overcast",
        ]
        for kw in lighting_keywords:
            if kw in cinematic_raw.lower() or kw in composition_text.lower():
                lighting_values.append(kw)
        resolved_lighting = resolve_conflicts("lighting", lighting_values)
        if resolved_lighting:
            lighting_trimmed = trim_to_word_limit(resolved_lighting, wl.get("lighting", 35))
            structured_parts.append(f"[Lighting & Color]: {lighting_trimmed}")

        # ── 7. Final assembly ─────────────────────────────────────────────────
        sections = []
        if prose_block.strip():
            sections.append(prose_block.strip())
        if structured_parts:
            sections.append("\n".join(structured_parts))

        final_prompt = "\n".join(sections)
        final_prompt = re.sub(r"\n{3,}", "\n\n", final_prompt).strip()

        # ── 8. Word count guard ───────────────────────────────────────────────
        total_words = len(final_prompt.split())
        hard_limit = wl.get("total_hard", 280)
        if total_words > hard_limit:
            print(
                f"[!] prompt_builder: shot {shot_id} — {total_words} words exceeds "
                f"hard limit {hard_limit}. Trimming prose block."
            )
            # Trim the prose block (not the structured fields)
            prose_words_budget = hard_limit - len("\n".join(structured_parts).split()) - 5
            prose_block = trim_to_word_limit(prose_block, max(prose_words_budget, 30))
            sections[0] = prose_block
            final_prompt = "\n".join(sections).strip()

        # ── 9. Validation ─────────────────────────────────────────────────────
        coverage_errors = validate_character_coverage(characters, found_descriptions, shot_id)
        if coverage_errors:
            raise coverage_errors[0]

        prefix_errors = validate_no_character_prefix(final_prompt, shot_id)
        if prefix_errors:
            raise prefix_errors[0]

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
            raise validation_errors[0]

        return final_prompt

    def build_negative_prompt(self, style_key: Optional[str] = None) -> str:
        """Return empty negative prompt (FLUX2 doesn't need one)."""
        return ""

    def get_reference_images(self, characters: list[str], max_images: int = 7) -> list[str]:
        """Return paths to reference images for characters."""
        images = []
        for char_name in characters:
            if len(images) >= max_images:
                break
            img_path = self.character_registry.get_character_image_path(char_name)
            if img_path and os.path.exists(img_path):
                images.append(img_path)
        return images

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _parse_reusable_prompt(self, rp: str) -> dict[str, str]:
        """Parse reusable_prompt into named sections."""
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

    def _detect_scene_type(self, shot_data: dict, parsed_sections: dict) -> str:
        """Detect scene type from shot data."""
        cinematic = (
            shot_data.get("cinematic_description", "") or shot_data.get("description", "")
        ).lower()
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
