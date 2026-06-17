"""
translit.py — Единая таблица транслитерации и aliases для имён персонажей.

Центральный источник правды для маппинга латинских имён → кириллица.
Используется character_registry.py и director_agent.py.
"""

# Нормализованная таблица транслитерации: латиница (lowercase) → кириллица
# Объединяет _TRANSLIT_TABLE из character_registry.py и translit_table из director_agent.py
TRANSLIT_TABLE: dict[str, str] = {
    "tor": "тор",
    "komandante": "команданте",
    "komendant": "команданте",
    "commander": "команданте",
    "commandante": "команданте",
    "comandante": "команданте",
    "kreker": "крэкер",
    "kracker": "крэкер",
    "kraker": "крэкер",
    "devochka": "девочка",
    "girl": "девочка",
    "gusar": "гусар",
    "lara": "лара",
    "donatello": "донателло",
    "gik": "гик",
    "matt": "мэтт",
    "helldog": "хелл-дог",
    "hell-dog": "хелл-дог",
    "hell dog": "хелл-дог",
    "hellcat": "хелл-кот",
    "hell-cat": "хелл-кот",
    "hell cat": "хелл-кот",
}

# Псевдонимы: разные формы имён → нормализованный ключ (латиница)
NAME_ALIASES: dict[str, str] = {
    "commandante": "komandante",
    "commander": "komandante",
    "comandante": "komandante",
    "tor": "tor",
    "kreker": "kreker",
    "kracker": "kreker",
    "kraker": "kreker",
    "donatello": "donatello",
    "lara": "devochka",          # lara → devochka
    "девочка": "lara",            # девочка → lara
    "devochka": "devochka",
    "girl": "devochka",
    "gusar": "gusar",
    "gik": "gik",
}

# Варианты транслитерации (для director_agent._get_translit_variants)
TRANSLIT_VARIANTS: dict[str, list[str]] = {
    "tor": ["тор"],
    "komandante": ["команданте"],
    "komendant": ["команданте"],
    "commander": ["команданте"],
    "commandante": ["команданте"],
    "kreker": ["крекер"],
    "kraker": ["крэкер"],
    "devochka": ["девочка"],
    "girl": ["девочка"],
    "gusar": ["гусар"],
    "lara": ["лара"],
    "donatello": ["донателло"],
    "gik": ["гик"],
    "matt": ["мэтт"],
    "hell-dog": ["хелл-дог", "хелл дог", "собака", "мутант"],
    "hell dog": ["хелл-дог", "хелл дог", "собака", "мутант"],
    "helldog": ["хелл-дог", "хелл дог", "собака", "мутант"],
    "hell-cat": ["хелл-кот", "хелл кот", "кошка"],
    "hell cat": ["хелл-кот", "хелл кот", "кошка"],
    "hellcat": ["хелл-кот", "хелл кот", "кошка"],
}

# Обратная таблица: кириллица → латиница (вычисляется из TRANSLIT_TABLE)
REVERSE_TRANSLIT_TABLE: dict[str, str] = {v: k for k, v in TRANSLIT_TABLE.items()}

# Дефолтные описания для персонажей без описания в базе
# "wearing casual outfit" prevents model from generating mutant-like appearance
DEFAULT_DESCRIPTIONS: dict[str, str] = {
    "matt": "Average man 30yo wearing casual outfit",
    "мэтт": "Average man 30yo wearing casual outfit",
}


def normalize_name(name: str) -> str:
    """Нормализует имя: lowercase + trim + замена пробелов/дефисов/подчёркиваний."""
    if not name:
        return ""
    import re
    normalized = name.lower().strip()
    normalized = re.sub(r"[\s\-_]+", " ", normalized)
    return normalized


def transliterate(name: str) -> str:
    """Возвращает кириллический вариант имени или имя как есть."""
    normalized = normalize_name(name)
    return TRANSLIT_TABLE.get(normalized, name)


def get_translit_variants(latin_name: str) -> list[str]:
    """Возвращает список кириллических вариантов для латинского имени.

    Пример: "komandante" → ["команданте"]
    """
    normalized = latin_name.lower().strip()
    return TRANSLIT_VARIANTS.get(normalized, [])


def resolve_name(normalized_name: str) -> str:
    """Резолвит нормализованное имя через алиасы → ключ транслитерации.

    Пример: "lara girl" → "devochka" (через NAME_ALIASES)
    """
    alias = NAME_ALIASES.get(normalized_name)
    if alias:
        return alias
    return normalized_name