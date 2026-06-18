import os
import re

print("\033[36m    [!] style_loader init...\033[0m")

def load_style_from_template(style_name: str, template_path: str = None) -> str | None:
    """Загружает блок визуального стиля из stylesheet.md по имени стиля.

    Ищет блок вида:
        [!Terminator 1 style]+
        ```
        Create the image as...
        ```

    Args:
        style_name: Имя стиля, например "Terminator 1" или "GTA"
        template_path: Полный путь к stylesheet.md.
                       По умолчанию: app/templates/stylesheet.md

    Returns:
        Текст стиля (содержимое ```-блока) или None если не найден.
    """
    if template_path is None:
        template_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "templates", "stylesheet.md")
        )

    if not os.path.exists(template_path):
        print(f"[-] Файл шаблонов стилей не найден: {template_path}")
        return None

    try:
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"[-] Ошибка чтения {template_path}: {e}")
        return None

    # Normalize style name (kebab-case ↔ Title Case)
    search_name = style_name.strip()

    # Strip trailing " style" or "-style" suffix if present
    base_name = None
    if search_name.lower().endswith(' style'):
        base_name = search_name[:-len(' style')].strip()
    elif search_name.lower().endswith('-style'):
        base_name = search_name[:-len('-style')].strip()

    # Try exact match first (using the original name without "style" suffix)
    match_target = base_name if base_name else search_name
    pattern = re.compile(
        rf'\[!{re.escape(match_target)}\s*style\]\+.*?```\s*\n(.*?)```',
        re.DOTALL | re.IGNORECASE
    )
    match = pattern.search(content)
    if match:
        style_text = match.group(1).strip()
        # Убираем символы > в начале строк (блоки в Obsidian callout)
        style_text = re.sub(r'^>\s?', '', style_text, flags=re.MULTILINE)
        print(f"[+] Загружен стиль '{search_name}' ({len(style_text)} chars)")
        return style_text

    # Fallback: normalize kebab-case / slug vs Title Case
    if '-' in search_name and ' ' not in search_name:
        # Could be slugified version — try to find by scanning file
        # Also strip trailing "style" or "-style" suffix before comparing
        fallback_input = search_name.lower().replace('_', '-')
        if fallback_input.endswith('-style'):
            fallback_input = fallback_input[:-len('-style')]
        available = list_available_styles(template_path)
        for name in available:
            normalized_style = name.lower().replace(' ', '-').replace('_', '-')
            # Also strip trailing " style" from the stored name before normalizing
            if normalized_style.endswith('-style'):
                normalized_style = normalized_style[:-len('-style')]
            if normalized_style == fallback_input:
                # Found match after normalization, now load it
                pattern = re.compile(
                    rf'\[!{re.escape(name)}\s*style\]\+.*?```\s*\n(.*?)```',
                    re.DOTALL | re.IGNORECASE
                )
                match = pattern.search(content)
                if match:
                    style_text = match.group(1).strip()
                    style_text = re.sub(r'^>\s?', '', style_text, flags=re.MULTILINE)
                    print(f"[+] Загружен стиль '{name}' (по запросу '{search_name}') ({len(style_text)} chars)")
                    return style_text

    print(f"[-] Стиль '{style_name}' не найден в {template_path}")
    return None


def list_available_styles(template_path: str = None) -> list[str]:
    """Возвращает список доступных имён стилей из stylesheet.md."""
    if template_path is None:
        template_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "templates", "stylesheet.md")
        )

    if not os.path.exists(template_path):
        return []

    try:
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return []

    # Ищем все заголовки вида [!... style]+
    names = re.findall(r'\[!\s*(.+?)\s*style\]\+', content, re.IGNORECASE)
    return [n.strip() for n in names]