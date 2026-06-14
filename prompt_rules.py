import os
import re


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

    def build_storyboard_system_instruction(self, target_style: str = "lineart") -> str:
        # ВАЖНО: раньше сюда вставлялся self.content целиком (весь файл правил),
        # включая его собственные секции "Output Format Template" и
        # "Technical Metadata" — они описывают ОДНОСТРОЧНЫЙ формат промпта и
        # просьбу дописывать CFG/Steps в конце ответа. Это конфликтует с
        # требованием "только JSON" и со СТРУКТУРОЙ reusable_prompt из
        # director_agent (см. STRICT FORMAT блок), а также задваивало правила
        # длины/запрещённых токенов (они уже перечислены в "Core Model
        # Constraints"). Теперь берём только применимую часть файла правил.
        core_constraints = self.get_section("Core Model Constraints")

        # Добавляем явный запрет на рассуждения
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
            f"Use the prompt rules from '{self.name}' to generate storyboard shot descriptions and reusable prompts for {target_style} lineart.",
            "Answer ONLY with a valid JSON array of objects. No prose, no explanations.",
            "Each object must include: shot_id, cinematic_description, reusable_prompt, main_characters, location.",
        ]

        if core_constraints:
            parts.append("Follow these model-specific prompt rules without exceptions:")
            parts.append(core_constraints)

        return "\n\n".join(p for p in parts if p)

    def build_vision_system_instruction(self, entity_type: str, entity_key: str, extra_context: str = "") -> str:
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

        prohibited = self.get_section("Prohibited Tokens (Strict Ban List)")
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
