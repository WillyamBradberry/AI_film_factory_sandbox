"""
CharacterRegistry — реестр персонажей и монстров.

Загружает описания из существующей структуры базы:
- AI_Film_Factory_Sandbox/02_Database/Characters/descriptions/
- AI_Film_Factory_Sandbox/02_Database/Characters/*.md

Предоставляет интерфейс для получения описаний по именам-якорям.
"""

import os
import re
import json
from typing import Optional


class CharacterRegistry:
    """Реестр персонажей и монстров с загрузкой описаний из базы."""

    # Таблица транслитерации: латиница → кириллица
    _TRANSLIT_TABLE = {
        "tor": "тор",
        "komandante": "команданте",
        "komendant": "команданте",
        "kreker": "крекер",
        "devochka": "девочка",
        "girl": "девочка",
        "aleksei": "алексей",
        "smirnov": "смирнов",
    }

    def __init__(self, base_dir: str):
        """
        Args:
            base_dir: Базовая директория проекта (AI_Film_Factory_Sandbox).
        """
        self.base_dir = base_dir
        self.characters_dir = os.path.normpath(
            os.path.join(base_dir, "02_Database", "Characters")
        )
        self.descriptions_dir = os.path.normpath(
            os.path.join(self.characters_dir, "descriptions")
        )
        self.character_sheet_dir = os.path.normpath(
            os.path.join(self.characters_dir, "character-sheet")
        )

        # Кэши описаний
        self._character_descriptions: dict[str, str] = {}
        self._monster_descriptions: dict[str, str] = {}
        self._character_images: dict[str, str] = {}
        self._monster_images: dict[str, str] = {}

        self._load_all()

    def _load_all(self):
        """Загружает все описания персонажей и монстров."""
        # 1. Загружаем из папки descriptions/
        if os.path.isdir(self.descriptions_dir):
            self._load_descriptions_from_folder(self.descriptions_dir)

        # 2. Загружаем из .md файлов в корне characters/
        if os.path.isdir(self.characters_dir):
            self._load_md_files_from_folder(self.characters_dir)

        # 3. Загружаем изображения из character-sheet/
        if os.path.isdir(self.character_sheet_dir):
            self._load_images_from_folder(self.character_sheet_dir)

    def _load_descriptions_from_folder(self, folder: str):
        """Загружает описания из .md файлов в папке descriptions/."""
        for filename in os.listdir(folder):
            if not filename.endswith(".md"):
                continue
            filepath = os.path.join(folder, filename)
            self._load_single_description(filepath)

    def _load_md_files_from_folder(self, folder: str):
        """Загружает описания из .md файлов в корне characters/."""
        for filename in os.listdir(folder):
            if not filename.endswith(".md"):
                continue
            filepath = os.path.join(folder, filename)
            self._load_single_description(filepath)

    def _load_single_description(self, filepath: str):
        """Загружает описание из одного .md файла."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[-] Ошибка чтения {filepath}: {e}")
            return

        # Извлекаем метаданные из frontmatter
        entity_type = self._extract_frontmatter_field(content, "type")
        entity_name = self._extract_frontmatter_field(content, "name")
        entity_key = self._extract_frontmatter_field(content, "entity_key")

        # Если нет name в frontmatter, пробуем извлечь из имени файла
        if not entity_name:
            basename = os.path.splitext(os.path.basename(filepath))[0]
            entity_name = basename

        if not entity_name:
            return

        # Извлекаем текстовое описание
        description = self._extract_description(content)

        if not description:
            return

        # Определяем тип (character или monster)
        is_monster = (
            entity_type
            and entity_type.lower() in ["monster", "hell_dog", "hell-dog"]
        ) or any(
            kw in filepath.lower()
            for kw in ["monster", "enemy", "hell", "hell-dog", "hell_dog"]
        )

        # Нормализуем имя для поиска (после определения типа)
        normalized_name = self._normalize_name(entity_name)

        if is_monster:
            self._monster_descriptions[normalized_name] = description
            # Сохраняем также по entity_key если есть
            if entity_key:
                self._monster_descriptions[entity_key.lower()] = description
        else:
            self._character_descriptions[normalized_name] = description

        print(f"[+] Загружено описание: {entity_name} ({'monster' if is_monster else 'character'})")

    def _load_images_from_folder(self, folder: str):
        """Загружает пути к изображениям из character-sheet/."""
        for filename in os.listdir(folder):
            if filename.startswith("."):
                continue
            # Пропускаем не изображения
            if not filename.lower().endswith(
                (".jpg", ".jpeg", ".png", ".webp", ".bmp")
            ):
                continue

            # Извлекаем имя персонажа из имени файла
            basename = os.path.splitext(filename)[0]
            normalized_name = self._normalize_name(basename)

            image_path = os.path.join(folder, filename)

            # Сохраняем в соответствующий словарь
            # (пока не можем точно определить, персонаж это или монстр)
            self._character_images[normalized_name] = image_path

    def _extract_frontmatter_field(
        self, content: str, field: str
    ) -> Optional[str]:
        """Извлекает значение поля из frontmatter .md файла.

        YAML frontmatter между --- и ---.
        Ищем строку вида "field: value" только в пределах frontmatter.
        """
        # Извлекаем frontmatter блок (между --- и ---)
        fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return None

        frontmatter = fm_match.group(1)

        # Ищем в frontmatter строку "field: value"
        for line in frontmatter.splitlines():
            line_match = re.match(
                r"^\s*" + re.escape(field) + r":\s*\"?([^\"]+?)\"?\s*$",
                line,
            )
            if line_match:
                return line_match.group(1).strip()

        return None

    def _extract_description(self, content: str) -> str:
        """Извлекает текстовое описание из .md файла.

        Ищет:
        1. Текст в блоке ``` ... ``` (очищенный от префиксов типа "[Subject - Name]:")
        2. Текст после заголовка "### Описание" или "## Description"
        3. Первый абзац после frontmatter
        """
        # 1. Ищем код-блок с описанием
        code_match = re.search(r"```(?:text)?\s*\n(.*?)\n```", content, re.DOTALL)
        if code_match:
            desc = code_match.group(1).strip()
            # Очищаем от префиксов типа "[Subject - Komandante]: " или "[Subject - Komandante]:"
            desc = re.sub(r"\[Subject\s*-\s*[^\]]*\]:\s*", "", desc, flags=re.IGNORECASE)
            return desc

        # 2. Ищем секцию с описанием
        # Удаляем frontmatter
        text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)

        # Ищем заголовок "Описание" или "Description"
        desc_match = re.search(
            r"#{1,3}\s*(?:Описание|Description)\s*\n+(.*?)(?=\n#{1,3}|$)",
            text,
            re.DOTALL | re.IGNORECASE,
        )
        if desc_match:
            desc_text = desc_match.group(1).strip()
            # Убираем Obsidian-вставки ![[...]]
            desc_text = re.sub(r"!\[\[.*?\]\]", "", desc_text)
            # Убираем код-блоки
            desc_text = re.sub(r"```.*?```", "", desc_text, flags=re.DOTALL)
            # Убираем markdown-заголовки
            desc_text = re.sub(r"#{1,6}\s*", "", desc_text)
            return desc_text.strip()

        # 3. Берём первый абзац после frontmatter
        first_para = re.match(r"^(.+?)(?=\n\n|\n#|$)", text, re.DOTALL)
        if first_para:
            para_text = first_para.group(1).strip()
            # Убираем Obsidian-вставки
            para_text = re.sub(r"!\[\[.*?\]\]", "", para_text)
            # Убираем markdown-заголовки
            para_text = re.sub(r"#{1,6}\s*", "", para_text)
            if para_text and not para_text.startswith("```"):
                return para_text.strip()

        return ""

    @staticmethod
    def _normalize_name(name: str) -> str:
        """Нормализует имя для поиска (нижний регистр, без спецсимволов)."""
        if not name:
            return ""
        # Приводим к нижнему регистру
        normalized = name.lower().strip()
        # Заменяем дефисы, пробелы, подчёркивания на единый разделитель
        normalized = re.sub(r"[\s\-_]+", " ", normalized)
        return normalized

    def _transliterate(self, name: str) -> str:
        """Пытается транслитерировать латинское имя в кириллицу."""
        normalized = self._normalize_name(name)
        return self._TRANSLIT_TABLE.get(normalized, name)

    def get_character_description(self, name: str) -> Optional[str]:
        """Возвращает описание персонажа по имени.

        Сначала ищет по прямому совпадению (нормализованному).
        Если не находит — пробует транслитерацию латиницы → кириллицу.
        """
        normalized = self._normalize_name(name)
        desc = self._character_descriptions.get(normalized)
        if desc:
            return desc
        # Fallback: транслитерация
        translit = self._transliterate(name)
        if translit != normalized:
            return self._character_descriptions.get(translit)
        return None

    def get_monster_description(self, name: str) -> Optional[str]:
        """Возвращает описание монстра по имени."""
        normalized = self._normalize_name(name)
        desc = self._monster_descriptions.get(normalized)
        if desc:
            return desc
        # Fallback: транслитерация
        translit = self._transliterate(name)
        if translit != normalized:
            return self._monster_descriptions.get(translit)
        return None

    def get_description(self, name: str) -> Optional[str]:
        """Возвращает описание (персонажа или монстра) по имени.

        Порядок поиска:
        1. Прямое совпадение в персонажах
        2. Транслитерация в персонажах
        3. Прямое совпадение в монстрах
        4. Транслитерация в монстрах
        """
        desc = self.get_character_description(name)
        if desc:
            return desc
        return self.get_monster_description(name)

    def get_character_image_path(self, name: str) -> Optional[str]:
        """Возвращает путь к изображению персонажа.

        Сначала ищет по прямому совпадению (нормализованному).
        Если не находит — пробует транслитерацию латиницы → кириллицу.
        """
        normalized = self._normalize_name(name)
        img = self._character_images.get(normalized)
        if img:
            return img
        # Fallback: транслитерация
        translit = self._transliterate(name)
        if translit != normalized:
            return self._character_images.get(translit)
        return None

    def list_characters(self) -> list[str]:
        """Возвращает список всех доступных имён персонажей."""
        return list(self._character_descriptions.keys())

    def list_monsters(self) -> list[str]:
        """Возвращает список всех доступных имён монстров."""
        return list(self._monster_descriptions.keys())

    def get_all_descriptions(self) -> dict[str, str]:
        """Возвращает все описания (персонажи + монстры)."""
        result = {}
        result.update(self._character_descriptions)
        result.update(self._monster_descriptions)
        return result