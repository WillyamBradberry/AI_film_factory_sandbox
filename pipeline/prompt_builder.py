"""
PromptBuilder — сборка финальных промптов для ComfyUI.

Конкатенирует:
- action/cinematic информацию из анализа
- описания персонажей из CharacterRegistry
- описания монстров из CharacterRegistry
- шаблоны стилей из styles_registry.json
- шаблоны сцен из scene_templates.json
"""

import os
import re
import json
from typing import Optional
from pipeline.character_registry import CharacterRegistry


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

        # 3. Добавляем описания персонажей
        characters = shot_data.get("main_characters", [])
        if not characters and "subject" in parsed_sections:
            # Пытаемся извлечь имена из секции subject
            characters = self._extract_names_from_section(
                parsed_sections["subject"]
            )

        character_descriptions = []
        for char_name in characters:
            desc = self.character_registry.get_character_description(char_name)
            if desc:
                character_descriptions.append(desc)
            else:
                # Если описание не найдено, хотя бы добавим имя
                character_descriptions.append(f"character: {char_name}")

        if character_descriptions:
            parts.append(". ".join(character_descriptions))

        # 4. Добавляем описания монстров (если есть)
        enemies = shot_data.get("enemies", [])
        if not enemies and "enemies" in parsed_sections:
            enemies = self._extract_names_from_section(parsed_sections["enemies"])
        
        # Также ищем упоминания монстров в описании кадра
        description_text = (shot_data.get("cinematic_description", "") + " " + 
                           shot_data.get("description", "") + " " +
                           parsed_sections.get("composition", ""))
        monster_keywords = ["hell", "mutant", "monster", "dog", "cat", "creature", "beast", "hound"]
        if not enemies and description_text:
            # Проверяем, есть ли в описании известные монстры из registry
            for monster_key in self.character_registry.list_monsters():
                monster_normalized = monster_key.lower()
                if monster_normalized in description_text.lower():
                    enemies.append(monster_key)
                    break  # Добавляем только первого найденного

        monster_descriptions = []
        for monster_name in enemies:
            desc = self.character_registry.get_monster_description(monster_name)
            if desc:
                monster_descriptions.append(desc)
            else:
                monster_descriptions.append(f"monster: {monster_name}")

        if monster_descriptions:
            parts.append(". ".join(monster_descriptions))
        elif description_text:
            # Если враги не указаны явно, но в описании есть ключевые слова — добавляем общее описание
            if any(kw in description_text.lower() for kw in monster_keywords):
                # Ищем в описании названия монстров ("hell-dog", "hellcat", etc.)
                monster_patterns = ["hell.?dog", "hell.?cat", "hellhound", "mutant", "hellspawn"]
                found_monsters = []
                for pattern in monster_patterns:
                    if re.search(pattern, description_text, re.IGNORECASE):
                        # Ищем в реестре по ключу, содержащему этот паттерн
                        for mkey in self.character_registry.list_monsters():
                            if re.search(pattern, mkey, re.IGNORECASE):
                                desc = self.character_registry.get_monster_description(mkey)
                                if desc and desc not in found_monsters:
                                    found_monsters.append(desc)
                if found_monsters:
                    parts.append(". ".join(found_monsters))
                else:
                    # Fallback: добавляем дефолтное описание мутантов
                    default_monster = self.character_registry.get_monster_description("all monsters average descriptions")
                    if default_monster:
                        parts.append(default_monster)

        # 5. Стиль не добавляется — он передаётся отдельно через style_block
        #    из stylesheet.md в server.py -> comfy.generate_image()
        #    (см. server.py строки 407-408)
        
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
            # Пытаемся извлечь локацию из composition секции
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
        """Возвращает пустой негативный промпт (для FLUX2 не нужен).

        Args:
            style_key: Не используется (заглушка для совместимости).

        Returns:
            Всегда пустая строка.
        """
        return ""

    def get_reference_images(
        self, characters: list[str], max_images: int = 7
    ) -> list[str]:
        """Возвращает пути к референсным изображениям персонажей.

        Args:
            characters: Список имён персонажей.
            max_images: Максимальное количество изображений (лимит ComfyUI).

        Returns:
            Список путей к изображениям.
        """
        images = []
        for char_name in characters:
            if len(images) >= max_images:
                break
            img_path = self.character_registry.get_character_image_path(char_name)
            if img_path and os.path.exists(img_path):
                images.append(img_path)
        return images

    def _parse_reusable_prompt(self, rp: str) -> dict[str, str]:
        """Парсит reusable_prompt на секции.

        Ожидает формат:
        [Composition]: text
        [Subject]: text
        [Enemies]: text
        [Style]: text
        [Lighting]: text
        """
        sections = {}
        # Ищем секции в формате [Name]: content
        pattern = r"\[([^\]]+)\]:\s*(.*?)(?=\n\[|$)"
        matches = re.findall(pattern, rp, re.DOTALL | re.IGNORECASE)
        for name, content in matches:
            sections[name.strip().lower()] = content.strip()
        return sections

    def _extract_names_from_section(self, section_text: str) -> list[str]:
        """Извлекает имена персонажей из секции.

        Ожидает формат: "Name1, Name2, Name3" или "Name1 and Name2"
        """
        if not section_text:
            return []
        # Разделяем по запятым, "and", "и"
        names = re.split(r"[,\s]+(?:and|и)\s*|[,\s]+", section_text)
        return [n.strip() for n in names if n.strip()]

    def _extract_location(self, composition_text: str) -> str:
        """Извлекает локацию из текста композиции."""
        # Простая эвристика: ищем после слов "location:", "in", "at"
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

        # Простая эвристика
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