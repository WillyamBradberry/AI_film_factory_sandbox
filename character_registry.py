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
        "commander": "команданте",
        "comandante": "команданте",
        "kreker": "крекер",
        "krekер": "крекер",
        "devochka": "девочка",
        "girl": "девочка",
        "gusar": "гусар",
        "lara": "лара",
        "donatello": "донателло",
        "gik": "гик",
        "matt": "мэтт",
        "helldog": "хелл дог",
        "hell-dog": "хелл дог",
        "hellcat": "хелл кот",
        "hell-cat": "хелл кот",
        "hell cat": "хелл кот",
        "hell cat": "кошак",
        "hell cat": "кот",
        "hell cat": "кошка",
    }
    
    # Псевдонимы: разные формы имён → нормализованный ключ
    _NAME_ALIASES = {
        "commandante": "komandante",
        "commander": "komandante",
        "comandante": "komandante",
        "kreker": "крэкер",
        "krekер": "крэкер",
        "donatello": "донателло",
        "lara": "лара",
        "gusar": "гусар",
        "gik": "гик",
        "devochka": "девочка",
        "girl": "девочка",
        "Lara girl": "девочка Лара",
        "tor": "тор",
    }
    
    # Дефолтные описания для персонажей без описания в базе
    _DEFAULT_DESCRIPTIONS = {
        "matt": "Average man 30yo",
        "мэтт": "Average man 30yo",
    }

    def __init__(self, base_dir: str):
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
        self._character_descriptions: dict[str, str] = {}
        self._monster_descriptions: dict[str, str] = {}
        self._character_images: dict[str, str] = {}
        self._monster_images: dict[str, str] = {}
        self._load_all()

    def _load_all(self):
        if os.path.isdir(self.descriptions_dir):
            self._load_descriptions_from_folder(self.descriptions_dir)
        if os.path.isdir(self.characters_dir):
            self._load_md_files_from_folder(self.characters_dir)
        if os.path.isdir(self.character_sheet_dir):
            self._load_images_from_folder(self.character_sheet_dir)

    def _load_descriptions_from_folder(self, folder: str):
        for filename in os.listdir(folder):
            if not filename.endswith(".md"):
                continue
            filepath = os.path.join(folder, filename)
            self._load_single_description(filepath)

    def _load_md_files_from_folder(self, folder: str):
        for filename in os.listdir(folder):
            if not filename.endswith(".md"):
                continue
            filepath = os.path.join(folder, filename)
            self._load_single_description(filepath)

    def _load_single_description(self, filepath: str):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[-] Ошибка чтения {filepath}: {e}")
            return

        entity_type = self._extract_frontmatter_field(content, "type")
        entity_name = self._extract_frontmatter_field(content, "name")
        entity_key = self._extract_frontmatter_field(content, "entity_key")

        if not entity_name:
            basename = os.path.splitext(os.path.basename(filepath))[0]
            entity_name = basename

        if not entity_name:
            return

        description = self._extract_description(content)
        if not description:
            return

        is_monster = (
            entity_type
            and entity_type.lower() in ["monster", "hell_dog", "hell-dog", "hellcat", "hell-cat"]
        ) or any(
            kw in filepath.lower()
            for kw in ["monster", "enemy", "hell-dog", "hell_dog", "hellcat", "hell-cat"]
        )
        if not is_monster and entity_type is None:
            fname_lower = filepath.lower()
            if "hell" in fname_lower and not ("hellcat" in fname_lower or "hell-cat" in fname_lower):
                is_monster = True

        normalized_name = self._normalize_name(entity_name)

        if is_monster:
            self._monster_descriptions[normalized_name] = description
            if entity_key:
                normalized_key = self._normalize_name(entity_key)
                self._monster_descriptions[normalized_key] = description
        else:
            self._character_descriptions[normalized_name] = description

        print(f"[+] Загружено описание: {entity_name} ({'monster' if is_monster else 'character'})")

    def _load_images_from_folder(self, folder: str):
        for filename in os.listdir(folder):
            if filename.startswith("."):
                continue
            if not filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp")):
                continue
            basename = os.path.splitext(filename)[0]
            normalized_name = self._normalize_name(basename)
            image_path = os.path.join(folder, filename)
            self._character_images[normalized_name] = image_path

    def _extract_frontmatter_field(self, content: str, field: str) -> Optional[str]:
        fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return None
        frontmatter = fm_match.group(1)
        for line in frontmatter.splitlines():
            line_match = re.match(r"^\s*" + re.escape(field) + r":\s*\"?([^\"]+?)\"?\s*$", line)
            if line_match:
                return line_match.group(1).strip()
        return None

    def _extract_description(self, content: str) -> str:
        code_match = re.search(r"```(?:text)?\s*\n(.*?)\n```", content, re.DOTALL)
        if code_match:
            desc = code_match.group(1).strip()
            desc = re.sub(r"\[Subject\s*-\s*[^\]]*\]:\s*", "", desc, flags=re.IGNORECASE)
            return desc
        text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)
        desc_match = re.search(
            r"#{1,3}\s*(?:Описание|Description)\s*\n+(.*?)(?=\n#{1,3}|$)",
            text, re.DOTALL | re.IGNORECASE,
        )
        if desc_match:
            desc_text = desc_match.group(1).strip()
            desc_text = re.sub(r"!\[\[.*?\]\]", "", desc_text)
            desc_text = re.sub(r"```.*?```", "", desc_text, flags=re.DOTALL)
            desc_text = re.sub(r"#{1,6}\s*", "", desc_text)
            return desc_text.strip()
        first_para = re.match(r"^(.+?)(?=\n\n|\n#|$)", text, re.DOTALL)
        if first_para:
            para_text = first_para.group(1).strip()
            para_text = re.sub(r"!\[\[.*?\]\]", "", para_text)
            para_text = re.sub(r"#{1,6}\s*", "", para_text)
            if para_text and not para_text.startswith("```"):
                return para_text.strip()
        return ""

    @staticmethod
    def _normalize_name(name: str) -> str:
        if not name:
            return ""
        normalized = name.lower().strip()
        normalized = re.sub(r"[\s\-_]+", " ", normalized)
        return normalized

    def _transliterate(self, name: str) -> str:
        normalized = self._normalize_name(name)
        return self._TRANSLIT_TABLE.get(normalized, name)

    def _fuzzy_find_character(self, normalized_name: str) -> Optional[str]:
        if not normalized_name:
            return None
        for stored_name, desc in self._character_descriptions.items():
            if stored_name.startswith(normalized_name) or normalized_name.startswith(stored_name):
                return desc
        for stored_name, desc in self._character_descriptions.items():
            if normalized_name in stored_name or stored_name in normalized_name:
                return desc
        return None

    def _fuzzy_find_monster(self, normalized_name: str) -> Optional[str]:
        if not normalized_name:
            return None
        for stored_name, desc in self._monster_descriptions.items():
            if stored_name.startswith(normalized_name) or normalized_name.startswith(stored_name):
                return desc
        for stored_name, desc in self._monster_descriptions.items():
            if normalized_name in stored_name or stored_name in normalized_name:
                return desc
        return None

    def get_character_description(self, name: str) -> Optional[str]:
        normalized = self._normalize_name(name)
        desc = self._character_descriptions.get(normalized)
        if desc:
            return desc
        translit = self._transliterate(name)
        if translit != normalized:
            desc = self._character_descriptions.get(translit)
            if desc:
                return desc
        alias = self._NAME_ALIASES.get(normalized)
        if alias:
            desc = self._character_descriptions.get(alias)
            if desc:
                return desc
            alias_normalized = self._normalize_name(alias)
            if alias_normalized != alias:
                desc = self._character_descriptions.get(alias_normalized)
                if desc:
                    return desc
        desc = self._fuzzy_find_character(normalized)
        if desc:
            return desc
        return self._DEFAULT_DESCRIPTIONS.get(normalized)

    def get_monster_description(self, name: str) -> Optional[str]:
        normalized = self._normalize_name(name)
        desc = self._monster_descriptions.get(normalized)
        if desc:
            return desc
        translit = self._transliterate(name)
        if translit != normalized:
            desc = self._monster_descriptions.get(translit)
            if desc:
                return desc
        desc = self._fuzzy_find_monster(normalized)
        if desc:
            return desc
        return None

    def get_description(self, name: str) -> Optional[str]:
        desc = self.get_character_description(name)
        if desc:
            return desc
        return self.get_monster_description(name)

    def get_character_image_path(self, name: str) -> Optional[str]:
        normalized = self._normalize_name(name)
        img = self._character_images.get(normalized)
        if img:
            return img
        translit = self._transliterate(name)
        if translit != normalized:
            return self._character_images.get(translit)
        return None

    def list_characters(self) -> list[str]:
        return list(self._character_descriptions.keys())

    def list_monsters(self) -> list[str]:
        return list(self._monster_descriptions.keys())

    def get_all_descriptions(self) -> dict[str, str]:
        result = {}
        result.update(self._character_descriptions)
        result.update(self._monster_descriptions)
        return result