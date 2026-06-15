"""
PromptBuilder — сборка финальных промптов для ComfyUI.

Конкатенирует:
- action/cinematic информацию из анализа
- описания персонажей из CharacterRegistry (с фильтрацией по плану камеры)
- описания монстров (только если явно указаны в кадре)
- шаблоны сцен из scene_templates.json
"""

import os
import re
import json
from typing import Optional
from pipeline.character_registry import CharacterRegistry
from pipeline.prompt_adapter import (
    detect_shot_type,
    filter_character_description,
    filter_monsters_for_shot,
    filter_characters_for_shot,
)

# Стили загружаются ТОЛЬКО из stylesheet.md через style_loader в server.py.
# styles_registry.json больше не используется.

print("\033[36m    [!] prompt_builder init...\033[0m")

class SceneTemplateRegistry:
    """Реестр шаблонов сцен из scene_templates.json."""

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
            print(f"[-] Файл шаблонов сцен не найден: {self.templates_path}")
            return
        try:
            with open(self.templates_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._templates = data.get("templates", {})
            print(f"[+] Загружено шаблонов сцен: {len(self._templates)}")
        except Exception as e:
            print(f"[-] Ошибка загрузки шаблонов сцен: {e}")

    def get_template(self, template_key: str) -> Optional[dict]:
        """Возвращает шаблон по ключу."""
        return self._templates.get(template_key.lower())

    def get_default_template(self) -> dict:
        """Возвращает шаблон по умолчанию."""
        return self._templates.get("default", {})


class PromptBuilder:
    """Сборщик финальных промптов для ComfyUI."""

    def __init__(self, base_dir: str, config: Optional[dict] = None):
        """
        Args:
            base_dir: Базовая директория проекта (AI_Film_Factory_Sandbox).
            config: Конфигурация проекта.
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
    ) -> str:
        """Собирает финальный промпт из структурированных данных кадра.

        Args:
            shot_data: Данные кадра из DirectorAgent:
                - cinematic_description: описание действия
                - main_characters: список имён персонажей
                - reusable_prompt: сырой промпт с секциями
                - location: локация
            style_key: Ключ стиля (например, "lineart").
            scene_type: Тип сцены (например, "action", "dialogue").
            screenplay_characters: Все персонажи сценария (для фильтрации «призраков»).
            screenplay_monsters: Монстры сценария (для фильтрации гибридов).

        Returns:
            Готовый промпт для отправки в ComfyUI.
        """
        parts = []

        # 1. Извлекаем cinematic description (основное действие)
        cinematic = shot_data.get("cinematic_description", "") or shot_data.get("description", "")
        if cinematic and cinematic.strip() not in ["...", "...", ""]:
            parts.append(cinematic)

        # 2. Парсим reusable_prompt для извлечения секций
        rp = shot_data.get("reusable_prompt", "")
        parsed_sections = self._parse_reusable_prompt(rp)

        # 3. Определяем тип плана (shot_type) для фильтрации описаний
        composition_text = parsed_sections.get("composition", "")
        shot_type = detect_shot_type(
            cinematic_description=cinematic,
            composition=composition_text,
            composition_from_reusable=rp,
        )

        # 4. Добавляем описания персонажей (с фильтрацией по плану камеры)
        characters = shot_data.get("main_characters", [])
        if not characters and "subject" in parsed_sections:
            characters = self._extract_names_from_section(
                parsed_sections["subject"]
            )

        # Фильтрация «призрачных» персонажей
        if screenplay_characters and characters:
            characters = filter_characters_for_shot(characters, screenplay_characters)

        character_descriptions = []
        for char_name in characters:
            # get_description пробует и character, и monster registry
            desc = self.character_registry.get_description(char_name)
            if desc:
                # Адаптивная фильтрация по плану камеры
                filtered_desc = filter_character_description(desc, shot_type)
                if filtered_desc:
                    character_descriptions.append(filtered_desc)
            else:
                character_descriptions.append(f"character: {char_name}")

        if character_descriptions:
            parts.append(". ".join(character_descriptions))

        # 5. Монстры — ТОЛЬКО если явно указаны в shot_data["enemies"]
        # Убран агрессивный авто-поиск монстров по ключевым словам
        enemies = shot_data.get("enemies", [])
        if not enemies and "enemies" in parsed_sections:
            enemies = self._extract_names_from_section(parsed_sections["enemies"])

        # Фильтрация монстров: убираем тех, кого нет в сценарии
        if enemies and screenplay_monsters is not None:
            enemies = filter_monsters_for_shot(enemies, screenplay_characters or [], screenplay_monsters)

        monster_descriptions = []
        for monster_name in enemies:
            desc = self.character_registry.get_monster_description(monster_name)
            if desc:
                monster_descriptions.append(desc)
            else:
                monster_descriptions.append(f"monster: {monster_name}")

        if monster_descriptions:
            parts.append(". ".join(monster_descriptions))

        # 6. Добавляем шаблон сцены
        if not scene_type:
            scene_type = self._detect_scene_type(shot_data, parsed_sections)
        scene_template = self.scene_registry.get_template(scene_type)
        if scene_template:
            composition_hints = scene_template.get("composition_hints", [])
            lighting_hints = scene_template.get("lighting_hints", [])
            if composition_hints:
                parts.append(", ".join(composition_hints))
            if lighting_hints:
                parts.append(", ".join(lighting_hints))

        # 7. Добавляем локацию
        location = shot_data.get("location", "")
        if not location and "composition" in parsed_sections:
            location = self._extract_location(parsed_sections["composition"])

        if location:
            parts.append(f"location: {location}")

        # 8. Собираем финальный промпт
        final_prompt = ". ".join(filter(None, parts))

        # Очищаем от лишних пробелов и повторяющихся точек
        final_prompt = re.sub(r"\.+", ".", final_prompt)
        final_prompt = re.sub(r"\s+", " ", final_prompt).strip()

        return final_prompt

    def build_negative_prompt(
        self, style_key: Optional[str] = None
    ) -> str:
        """Возвращает пустой негативный промпт (для FLUX2 не нужен)."""
        return ""

    def get_reference_images(
        self, characters: list[str], max_images: int = 7
    ) -> list[str]:
        """Возвращает пути к референсным изображениям персонажей."""
        images = []
        for char_name in characters:
            if len(images) >= max_images:
                break
            img_path = self.character_registry.get_character_image_path(char_name)
            if img_path and os.path.exists(img_path):
                images.append(img_path)
        return images

    def _parse_reusable_prompt(self, rp: str) -> dict[str, str]:
        """Парсит reusable_prompt на секции."""
        sections = {}
        pattern = r"\[([^\]]+)\]:\s*(.*?)(?=\n\[|$)"
        matches = re.findall(pattern, rp, re.DOTALL | re.IGNORECASE)
        for name, content in matches:
            sections[name.strip().lower()] = content.strip()
        return sections

    def _extract_names_from_section(self, section_text: str) -> list[str]:
        """Извлекает имена персонажей из секции."""
        if not section_text:
            return []
        names = re.split(r"[,\s]+(?:and|и)\s*|[,\s]+", section_text)
        return [n.strip() for n in names if n.strip()]

    def _extract_location(self, composition_text: str) -> str:
        """Извлекает локацию из текста композиции."""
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
        """Определяет тип сцены по данным кадра."""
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