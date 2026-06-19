import os
import re


# Default word limits used when no rules file is loaded
DEFAULT_WORD_LIMITS: dict[str, int] = {
    "scene_action": 70,
    "character_single": 45,
    "monster_single": 40,
    "monster_group": 50,
    "camera": 10,
    "location": 12,
    "style": 40,
    "lighting": 35,
    "total_hard": 280,
    "total_target": 180,
}


class PromptRuleSet:
    def __init__(self, name: str, path: str, content: str):
        self.name = name
        self.path = path
        self.content = content
        self.sections = self._parse_sections(content)

    @staticmethod
    def _normalize_heading(heading: str) -> str:
        cleaned = re.sub(r"[^a-z0-9]+", "_", heading.strip().lower())
        return cleaned.strip("_")

    def _parse_sections(self, text: str) -> dict[str, str]:
        sections: dict[str, list[str]] = {}
        current = "root"
        sections[current] = []

        for line in text.splitlines():
            heading_match = re.match(r"^(#{1,6})\s*(.+)$", line)
            if heading_match:
                current = self._normalize_heading(heading_match.group(2))
                sections[current] = []
                continue
            sections.setdefault(current, []).append(line)

        return {name: "\n".join(lines).strip() for name, lines in sections.items()}

    def get_section(self, heading: str, default: str = "") -> str:
        return self.sections.get(self._normalize_heading(heading), default)

    # ------------------------------------------------------------------
    # Word limit parsing
    # ------------------------------------------------------------------

    def get_word_limits(self) -> dict[str, int]:
        """Parse word limits from 'Word Limits Per Section' table in rules.md.

        Falls back to DEFAULT_WORD_LIMITS for any key not found.

        Table format expected (markdown):
            | scene_action (prose) | 40–55 words | 70 |
        Reads the 'Hard max' column (3rd column).

        Returns:
            dict mapping limit key → max word count (int).
        """
        limits = dict(DEFAULT_WORD_LIMITS)

        section_text = self.get_section("Word Limits Per Section")
        if not section_text:
            return limits

        # Key-mapping: text fragments in the first column → limit key
        key_map = {
            "scene action": "scene_action",
            "hero character": "character_single",
            "single hero": "character_single",
            "single character": "character_single",
            "single monster": "monster_single",
            "monster group": "monster_group",
            "camera": "camera",
            "location": "location",
            "style": "style",
            "lighting": "lighting",
        }

        for line in section_text.splitlines():
            # Match markdown table rows: | text | target | hard_max |
            row_match = re.match(r"\|\s*(.+?)\s*\|\s*[\d–\-]+.*?\s*\|\s*(\d+)\s*\|", line)
            if not row_match:
                continue
            col_label = row_match.group(1).lower()
            hard_max = int(row_match.group(2))

            for fragment, limit_key in key_map.items():
                if fragment in col_label:
                    limits[limit_key] = hard_max
                    break

        # Also parse total limits from 'Core Model Constraints' section
        core_text = self.get_section("Core Model Constraints")
        if core_text:
            # "Hard limit: 280 words" or "hard limit: 280"
            hard_match = re.search(r"hard\s+limit[:\s]+(\d+)", core_text, re.IGNORECASE)
            if hard_match:
                limits["total_hard"] = int(hard_match.group(1))

            # "Target: 160–180 words" → use upper bound as target
            target_match = re.search(r"target[:\s]+\d+[–\-](\d+)", core_text, re.IGNORECASE)
            if target_match:
                limits["total_target"] = int(target_match.group(1))

        return limits

    def get_prohibited_tokens(self) -> list[str]:
        """Parse prohibited tokens list from 'Prohibited Tokens' section.

        Returns:
            List of prohibited token strings.
        """
        section_text = self.get_section("Prohibited Tokens")
        if not section_text:
            return []

        tokens = []
        for line in section_text.splitlines():
            # Markdown list items: "- `token`" or "- token text"
            item_match = re.match(r"^[-*]\s+`?(.+?)`?\s*(?:—.*)?$", line.strip())
            if item_match:
                token = item_match.group(1).strip()
                if token:
                    tokens.append(token)
        return tokens

    def get_prompt_structure(self) -> str:
        """Return the prompt structure template from 'Prompt Structure' section."""
        return self.get_section("Prompt Structure")

    # ------------------------------------------------------------------
    # System instruction builders (for DirectorAgent / VisionAgent)
    # ------------------------------------------------------------------

    def build_storyboard_system_instruction(self, target_style: str = "lineart") -> str:
        """Build system instruction for DirectorAgent (storyboard shot generation).

        Uses only 'Core Model Constraints' from the rules file — NOT the full
        content, which would conflict with JSON-only output requirements.

        Adds explicit anti-reasoning preamble for local LLMs (qwen, mistral etc.)
        that tend to emit chain-of-thought before JSON.
        """
        core_constraints = self.get_section("Core Model Constraints")

        no_reasoning = (
            "IMPORTANT: Do NOT think out loud. Do NOT explain your reasoning process. "
            "Do NOT write any preambles like 'Here's a thinking process' or 'Let me analyze'. "
            "Do NOT include any text before the JSON array. "
            "Start your response IMMEDIATELY with a JSON array: [{...}]. "
            "Any text before the JSON array will be discarded."
        )

        parts = [
            no_reasoning,
            "You are an expert AI Film Director and Storyboard Artist.",
            (
                f"Use the prompt rules from '{self.name}' to generate storyboard shot "
                f"descriptions and reusable prompts for {target_style} lineart."
            ),
            "Answer ONLY with a valid JSON array of objects. No prose, no explanations.",
            "Each object must include: shot_id, cinematic_description, reusable_prompt, main_characters, location.",
        ]

        if core_constraints:
            parts.append("Follow these model-specific prompt rules without exceptions:")
            parts.append(core_constraints)

        return "\n\n".join(p for p in parts if p)

    def build_vision_system_instruction(
        self, entity_type: str, entity_key: str, extra_context: str = ""
    ) -> str:
        """Build system instruction for VisionAgent (image-to-prompt analysis)."""
        parts = [
            "You are an expert Vision-to-Prompt Engineer.",
            "Analyze the provided reference image and return only a single optimized prompt in English.",
            "Do not add any explanations, metadata, or extra text beyond the final prompt.",
            f"Entity Key: {entity_key}",
            f"Entity Type: {entity_type}",
        ]

        if extra_context:
            parts.append(extra_context.strip())

        core_constraints = self.get_section("Core Model Constraints")
        if core_constraints:
            parts.append("Model constraints:")
            parts.append(core_constraints)

        style_example = self.get_section("Task 1: SDXL Translation Rules (The De-Tagging Pipeline)")
        if style_example:
            parts.append(style_example)

        prohibited = self.get_section("Prohibited Tokens")
        if prohibited:
            parts.append("Do not include any prohibited tokens:")
            parts.append(prohibited)

        return "\n\n".join(p for p in parts if p)


class PromptRulesRegistry:
    def __init__(self, config: dict, base_dir: str):
        self.config = config
        self.base_dir = base_dir
        self.rule_sets = config.get("prompt_rule_sets", {})
        self.default_key = config.get("default_prompt_rule_set")

    def resolve_path(self, rule_path: str) -> str:
        if os.path.isabs(rule_path):
            return os.path.normpath(rule_path)
        return os.path.normpath(os.path.join(self.base_dir, rule_path))

    def get_rule_set(self, rule_key: str | None = None) -> PromptRuleSet | None:
        if rule_key is None:
            rule_key = self.default_key

        if not rule_key:
            return None

        rule_path = self.rule_sets.get(rule_key)
        if not rule_path:
            return None

        abs_path = self.resolve_path(rule_path)
        if not os.path.exists(abs_path):
            print(f"[-] Prompt rule file not found: {abs_path}")
            return None

        try:
            with open(abs_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[-] Ошибка чтения файла правил промпта: {e}")
            return None

        return PromptRuleSet(rule_key, abs_path, content)

    def available_rule_keys(self) -> list[str]:
        return list(self.rule_sets.keys())
