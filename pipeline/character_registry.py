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
        # Entity metadata registry (id → {name, type, aliases})
        self._entities: list[dict] = []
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

        # Determine the canonical id for this entity
        canon_id = (entity_key or entity_name).lower().strip()
        canon_id = re.sub(r"[^a-zа-яё0-9\-]", "-", canon_id)
        canon_id = re.sub(r"-+", "-", canon_id).strip("-")

        # Collect aliases from frontmatter list and transliteration
        name_list = self._extract_frontmatter_list(content, "name") or []
        aliases: list[str] = [a for a in name_list if a.lower() != canon_id]
        # Add transliterated variants as implicit aliases
        translit_name = self._transliterate(entity_name)
        if translit_name and translit_name not in aliases:
            aliases.append(translit_name)

        is_character = not is_monster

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

        # Register entity metadata (deduplicate by id)
        existing_ids = {e["id"] for e in self._entities}
        if canon_id not in existing_ids:
            self._entities.append({
                "id": canon_id,
                "name": name_list[0] if name_list else entity_name,
                "type": "monster" if is_monster else "character",
                "aliases": aliases,
                "description": description,
            })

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

    def _extract_frontmatter_list(self, content: str, field: str) -> Optional[list[str]]:
        """Extract a YAML list field from frontmatter.

        Example:
            name:
                - Komandante
                - Команданте
        Returns list of strings or None if not found.
        """
        fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return None
        frontmatter = fm_match.group(1)

        # Find the field header line
        lines = frontmatter.splitlines()
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            if line_stripped.startswith(field + ":") or line_stripped == field + "":
                # Collect list items (lines starting with "- ")
                items = []
                for j in range(i + 1, len(lines)):
                    item_line = lines[j].strip()
                    if item_line.startswith("- "):
                        val = item_line[2:].strip().strip('"').strip("'")
                        if val:
                            items.append(val)
                    elif not item_line.startswith("#"):
                        # Non-indented non-comment line ends the list
                        break
                return items if items else None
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

    def list_all_entities(self) -> list[dict]:
        """Return all registered entities with id, name, type, aliases.

        Each entity dict has:
            - id (str): canonical slug (e.g., 'komandante')
            - name (str): display name
            - type ('character'|'monster'): entity kind
            - aliases (list[str]): alternative names / transliterations
        """
        return [dict(e) for e in self._entities]

    def get_entity_by_id(self, entity_id: str) -> Optional[dict]:
        """Look up an entity by its canonical id."""
        canon = entity_id.lower().strip()
        canon = re.sub(r"[^a-zа-яё0-9\-]", "-", canon)
        canon = re.sub(r"-+", "-", canon).strip("-")
        for e in self._entities:
            if e["id"] == canon:
                return dict(e)
        # Also try matching against aliases
        for e in self._entities:
            if canon in [a.lower() for a in e.get("aliases", [])]:
                return dict(e)
        return None

    def get_entity_by_name(self, name: str) -> Optional[dict]:
        """Look up an entity by any known name (canonical or alias)."""
        normalized = self._normalize_name(name)
        translit = self._transliterate(name) if self._normalize_name(name) != name else None

        candidates = [normalized]
        if translit:
            candidates.append(self._normalize_name(translit))

        for e in self._entities:
            if any(c.lower() == e["id"] for c in candidates):
                return dict(e)
            if any(
                a.lower().replace(" ", "").replace("-", "") in normalized.replace(" ", "").replace("-", "")
                or normalized.replace(" ", "").replace("-", "") in a.lower().replace(" ", "").replace("-", "")
                for a in e.get("aliases", [])
            ):
                return dict(e)

        # Fallback: fuzzy match against aliases
        name_clean = re.sub(r"[^a-zа-яё0-9]", "", normalized, flags=re.IGNORECASE).lower()
        if not name_clean:
            return None
        for e in self._entities:
            all_names = [e["id"]] + [a.lower() for a in e.get("aliases", [])]
            for n in all_names:
                clean_n = re.sub(r"[^a-zа-яё0-9]", "", n).lower()
                if name_clean and (name_clean in clean_n or clean_n in name_clean):
                    return dict(e)
        return None

    def get_entity_description(self, name_or_id: str) -> Optional[str]:
        """Get description by entity id or any known alias."""
        entity = self.get_entity_by_id(name_or_id)
        if entity:
            return entity.get("description")
        entity = self.get_entity_by_name(name_or_id)
        if entity:
            return entity.get("description")
        # Fall back to direct description lookup
        desc = self.get_description(name_or_id)
        if desc:
            return desc
        return None

    def get_entity_image_path(self, name_or_id: str) -> Optional[str]:
        """Get character image path by entity id or any known alias."""
        entity = self.get_entity_by_name(name_or_id)
        if entity and entity["type"] == "character":
            for alt in [entity["id"]] + entity.get("aliases", []):
                img = self.get_character_image_path(alt)
                if img:
                    return img
        return None

    def get_entities_by_type(self, entity_type: str) -> list[dict]:
        """Get all entities of a given type ('character' or 'monster')."""
        return [dict(e) for e in self._entities if e["type"] == entity_type]

    def resolve_name_to_id(self, name: str) -> Optional[str]:
        """Resolve any known name/alias to the canonical id."""
        entity = self.get_entity_by_name(name)
        if entity:
            return entity["id"]
        # Direct check against registered ids
        normalized = self._normalize_name(name).lower()
        for e in self._entities:
            if e["id"].lower() == normalized:
                return e["id"]
        return None
