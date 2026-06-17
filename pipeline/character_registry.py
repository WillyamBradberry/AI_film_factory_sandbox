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
from pipeline.translit import (
    TRANSLIT_TABLE, NAME_ALIASES, DEFAULT_DESCRIPTIONS,
    REVERSE_TRANSLIT_TABLE,
    normalize_name, transliterate,
    resolve_name,
)


class CharacterRegistry:
    """Реестр персонажей и монстров с загрузкой описаний из базы."""
    # Таблицы транслитерации и aliases импортируются из pipeline.translit

    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.characters_dir = os.path.normpath(
            os.path.join(base_dir, "database", "characters")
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
            # Убираем суффиксы: -text-description, -description и т.д.
            clean_name = re.sub(r'[-_](?:text[_-]?description|description)$', '', basename, flags=re.IGNORECASE)
            entity_name = clean_name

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
            # Also store under transliterated key (bidirectional lookup)
            self._store_translit_alternative(self._monster_descriptions, normalized_name, description)
            if entity_key:
                normalized_key = self._normalize_name(entity_key)
                self._monster_descriptions[normalized_key] = description
        else:
            self._character_descriptions[normalized_name] = description
            # Also store under transliterated key (bidirectional lookup)
            self._store_translit_alternative(self._character_descriptions, normalized_name, description)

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
        return normalize_name(name)

    def _transliterate(self, name: str) -> str:
        normalized = self._normalize_name(name)
        return TRANSLIT_TABLE.get(normalized, name)

    def _store_translit_alternative(
        self, store: dict[str, str], normalized_name: str, description: str
    ):
        """Store description under transliterated key for bidirectional lookup.

        If the primary key is Latin (e.g. 'komandante'), also store under
        Cyrillic form ('команданте') and vice versa.
        """
        # Latin → Cyrillic (via TRANSLIT_TABLE)
        forward_key = TRANSLIT_TABLE.get(normalized_name)
        if forward_key and forward_key != normalized_name:
            forward_norm = self._normalize_name(forward_key)
            if forward_norm not in store:
                store[forward_norm] = description
        # Cyrillic → Latin (via REVERSE_TRANSLIT_TABLE)
        reverse_key = REVERSE_TRANSLIT_TABLE.get(normalized_name)
        if reverse_key and reverse_key != normalized_name:
            if reverse_key not in store:
                store[reverse_key] = description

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
        # Fallback: отбрасываем trailing 's' (множественное число → единственное)
        if normalized_name.endswith('s'):
            singular = normalized_name[:-1]
            for stored_name, desc in self._monster_descriptions.items():
                if stored_name == singular or singular in stored_name:
                    return desc
        # Fallback: ищем по вхождению без дефисов (hellcats → hellcat)
        no_hyphen = normalized_name.replace('-', ' ').replace('_', ' ')
        if no_hyphen != normalized_name:
            for stored_name, desc in self._monster_descriptions.items():
                if no_hyphen in stored_name or stored_name in no_hyphen:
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
        # Reverse transliteration: кириллица → латиница
        reverse_key = REVERSE_TRANSLIT_TABLE.get(normalized)
        if reverse_key and reverse_key != normalized:
            desc = self._character_descriptions.get(reverse_key)
            if desc:
                return desc
        alias = NAME_ALIASES.get(normalized)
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
        return DEFAULT_DESCRIPTIONS.get(normalized)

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
        # Reverse transliteration: кириллица → латиница
        reverse_key = REVERSE_TRANSLIT_TABLE.get(normalized)
        if reverse_key and reverse_key != normalized:
            desc = self._monster_descriptions.get(reverse_key)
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