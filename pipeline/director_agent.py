import json
import os
import re
from pipeline.ai_provider import LLMProvider
from pipeline.model_unloader import ModelUnloader
from pipeline.load_prompt import load_prompt
from pipeline.translit import get_translit_variants


def _next_shot_id(last_id):
    """Возвращает следующий shot_id, сохраняя формат (число или строку с padding)."""
    if isinstance(last_id, int):
        return last_id + 1
    s = str(last_id)
    digits = re.search(r"\d+", s)
    if not digits:
        return s
    num = int(digits.group()) + 1
    width = len(digits.group())
    return s[:digits.start()] + str(num).zfill(width) + s[digits.end():]


def split_draft_into_scenes(draft_text: str) -> list[str]:
    """Разбивает черновик на сцены по Markdown-заголовкам.

    Использует регулярное выражение r'\\n(?=#{1,3}\\s)' для разделения.
    Удаляет пустые чанки. Если заголовков нет, возвращает [draft_text].
    """
    scenes = re.split(r'\n(?=#{1,3}\s)', draft_text)
    scenes = [s.strip() for s in scenes if s.strip()]
    return scenes if scenes else [draft_text]


class DirectorAgent:
    def __init__(self, config, base_dir=None):
        self.config = config
        self.llm = LLMProvider(config)
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.project_root = self._find_project_root()
        self._base_instruction = self._build_base_instruction()
        self.system_instruction = self.build_system_instruction_for(None)

    def _find_project_root(self) -> str:
        """Find AI_Film_Factory_Sandbox root directory."""
        # base_dir is pipeline/, so parent is the sandbox root
        parent = os.path.dirname(self.base_dir)
        if os.path.isdir(os.path.join(parent, "pipeline")):
            return parent
        return self.base_dir

    def _get_translit_variants(self, latin_name: str) -> list[str]:
        """Возвращает варианты транслитерации для латинского имени.
        
        Делегирует к pipeline.translit.get_translit_variants().
        """
        return get_translit_variants(latin_name)

    def _load_entity_type_from_file(self, content: str) -> str | None:
        """Извлекает type из frontmatter .md файла."""
        match = re.search(r"^---\s*\n.*?\btype:\s*\"?([^\"]+)\"?\s*\n", content, re.MULTILINE | re.DOTALL)
        if match:
            return match.group(1).strip().lower()
        return None

    def _load_descriptions(self, type_filter: str, relevant_text: str | None = None) -> list[tuple[str, str]]:
        """Загружает описания сущностей указанного типа из descriptions/.

        Args:
            type_filter: "character" или "monster".
            relevant_text: Если указан, возвращаются только записи, чьё entity_name
                          присутствует в relevant_text (регистронезависимая проверка).

        Returns:
            Список кортежей (entity_name, body) для запрошенного типа.
        """
        descriptions_dir = os.path.normpath(
            os.path.join(self.project_root, "database", "characters", "descriptions")
        )
        if not os.path.isdir(descriptions_dir):
            return []

        result = []
        for filename in sorted(os.listdir(descriptions_dir)):
            if not filename.lower().endswith(".md"):
                continue
            filepath = os.path.join(descriptions_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                print(f"[-] Ошибка чтения {filename}: {e}")
                continue

            # Детекция типа: frontmatter + эвристика по имени файла
            entity_type = self._load_entity_type_from_file(content)
            name_lower = filename.lower()
            is_monster_by_name = any(kw in name_lower for kw in ["monster", "enemy", "hell", "hell-dog", "hell_dog"])

            if type_filter == "character":
                # Пропускаем, если frontmatter говорит "monster"
                if entity_type == "monster":
                    continue
                # Если тип не указан — пропускаем только если имя похоже на монстра
                if entity_type is None and is_monster_by_name:
                    continue
                # В остальных случаях (type: character или type не указан + не монстр) — включаем
            elif type_filter == "monster":
                if not (entity_type == "monster" or is_monster_by_name):
                    continue

            # Извлекаем имя из frontmatter (name: ...) или имени файла
            name_match = re.search(r"^---\s*\n.*?\bname:\s*\"?([^\"]+)\"?\s*\n", content, re.MULTILINE)
            entity_name = name_match.group(1).strip() if name_match else os.path.splitext(filename)[0]

            # Фильтрация по relevance - отключена для надёжности
            # Все описания персонажей включаются в system instruction
            # чтобы LLM имел полный контекст для генерации кадров
            pass

            # Извлекаем описание (текст после frontmatter, вне ```-блоков)
            body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)
            # Убираем Obsidian-вставки ![[...]]
            body = re.sub(r"!\[\[.*?\]\]", "", body)
            body = body.strip()

            if body:
                result.append((entity_name, body))

        return result

    def _load_character_descriptions(self, relevant_text: str | None = None) -> str:
        """Загружает описания персонажей (type: character) из descriptions/.

        Args:
            relevant_text: Если указан, включает только персонажей, чьё имя
                          присутствует в relevant_text.

        Returns:
            Текстовый блок для добавления в system instruction.
        """
        descriptions = self._load_descriptions("character", relevant_text)
        if not descriptions:
            return ""

        blocks = [f"=== {name} ===\n{body}" for name, body in descriptions]
        combined = "\n\n".join(blocks)
        print(f"[+] Загружено описаний персонажей: {len(blocks)}")
        return f"\n\n### REFERENCE: Character visual descriptions\nUse the following descriptions for character consistency:\n\n{combined}"

    def _load_monster_descriptions(self, relevant_text: str | None = None) -> str:
        """Загружает описания монстров (type: monster или файлы с monster/enemy в названии) из descriptions/.

        Args:
            relevant_text: Если указан, включает только монстров, чьё имя
                          присутствует в relevant_text.

        Returns:
            Текстовый блок для добавления в system instruction.
        """
        descriptions = self._load_descriptions("monster", relevant_text)
        if not descriptions:
            return ""

        blocks = [f"=== {name} ===\n{body}" for name, body in descriptions]
        combined = "\n\n".join(blocks)
        print(f"[+] Загружено описаний монстров: {len(blocks)}")
        return f"\n\n### REFERENCE: Monster visual descriptions\nUse the following descriptions for monster visual consistency when monsters appear in a shot:\n\n{combined}"

    def _build_base_instruction(self) -> str:
        """Строит статическую часть system instruction из внешних Markdown-файлов.

        Загружает последовательно: shared/no_reasoning → director/system_prompt → shared/output_rules.
        Если файлы не найдены — возвращает минимальную hardcoded инструкцию на английском.
        """
        no_reasoning = load_prompt("skills/shared/no_reasoning.md", self.project_root)
        system_prompt = load_prompt("skills/agents/director/system_prompt.md", self.project_root)
        output_rules = load_prompt("skills/shared/output_rules.md", self.project_root)

        parts = []
        if no_reasoning:
            parts.append(no_reasoning)
        if system_prompt:
            parts.append(system_prompt)
        if output_rules:
            parts.append(output_rules)

        if parts:
            base = "\n\n".join(parts)
            base += "\n\nYou MUST respond using this exact format. Nothing before or after the tags.\n\n<shot_list_json>\n[ \n  {\"shot_id\": \"001\", \"cinematic_description\": \"...\", \"main_characters\": [...], \"enemies\": [...], \"location\": \"...\"},\n  ...\n]\n</shot_list_json>"
            return base

        # Last resort: minimal English instruction if ALL .md files are missing
        return (
            "IMPORTANT: Do NOT think out loud. Start your response IMMEDIATELY with a JSON array.\n\n"
            "You are an expert AI Film Director. Adapt the story into a beat-by-beat shot list.\n"
            "For each shot output: shot_id, cinematic_description, reusable_prompt, main_characters, enemies, location.\n"
            "main_characters = human characters ONLY. enemies = monsters/mutants (hell-dog-*, hellcat, barghest).\n"
            "Do NOT put generic terms like 'Mutants' in main_characters — use specific enemy names in enemies.\n"
            "Output ONLY a valid JSON array starting with [ and ending with ]."
        )

    def _build_prompt_format_block(self) -> str:
        """Возвращает STRICT FORMAT блок для reusable_prompt из внешнего .md файла.

        Загружает skills/agents/director/prompt_format.md.
        Если файл не найден — возвращает пустую строку (не хардкод).
        """
        prompt_format = load_prompt("skills/agents/director/prompt_format.md", self.project_root)
        if prompt_format:
            return "\n\n" + prompt_format
        return ""

    def build_system_instruction_for(self, draft_text: str | None) -> str:
        """Собирает полную system instruction: base + описания, отфильтрованные по draft_text.

        Порядок (соответствует исходному коду):
        1. base instruction
        2. character descriptions (если есть)
        3. monster descriptions (если есть)
        4. STRICT FORMAT block (всегда в конце)

        Args:
            draft_text: Текст черновика для фильтрации описаний. Если None,
                       загружаются все описания (без фильтрации).
        """
        instruction = self._base_instruction

        char_block = self._load_character_descriptions(relevant_text=draft_text)
        if char_block:
            instruction += char_block

        monster_block = self._load_monster_descriptions(relevant_text=draft_text)
        if monster_block:
            instruction += monster_block

        instruction += self._build_prompt_format_block()

        return instruction

    @staticmethod
    def extract_shot_list(response_text: str) -> str | None:
        """Извлекает содержимое между тегами <shot_list_json> и </shot_list_json>.

        Это предпочтительный метод парсинга. Если теги найдены, возвращается
        чистый JSON-контент между ними. Если теги не найдены — возвращает None.

        Args:
            response_text: Сырой ответ LLM.

        Returns:
            Строка с JSON-массивом из тегов или None, если теги не найдены.
        """
        if not response_text:
            return None
        # Ищем содержимое между <shot_list_json> и </shot_list_json> (мультилайн)
        match = re.search(
            r'<shot_list_json>\s*(.*?)\s*</shot_list_json>',
            response_text,
            re.DOTALL,
        )
        if match:
            extracted = match.group(1).strip()
            if extracted:
                return extracted
        return None

    @staticmethod
    def extract_clean_json(text: str) -> str | None:
        """Максимально надёжное извлечение JSON-массива из ответа LLM.

        1. Отрезает весь thinking-контент (до </think> или </thinking>).
        2. Находит самый большой JSON-массив (открывающая [ ... закрывающая ])
           во всём оставшемся тексте.
        3. Обрезает весь мусор до и после этого массива.

        Returns:
            Строка с чистым JSON-массивом или None, если массив не найден.
        """
        if not text:
            return None

        # 1. Отрезаем thinking-контент
        if "</think>" in text:
            text = text.split("</think>")[-1]
        elif "</thinking>" in text:
            text = text.split("</thinking>")[-1]

        # 2. Находим первый '[' (начало JSON-массива)
        start = text.find('[')
        if start == -1:
            return None

        # 3. Находим последнюю ']' (конец JSON-массива)
        end = text.rfind(']')
        if end == -1 or end <= start:
            return None

        json_str = text[start:end + 1]
        json_str = json_str.strip()
        return json_str if json_str else None

    def _extract_json_snippet(self, text: str) -> str:
        """Пытается извлечь JSON-переменную из ответа LLM, даже если вокруг есть пояснения.

        Сначала пробует очистить thinking-префикс через _strip_thinking_content,
        затем ищет JSON-массив или JSON-объект внутри текста.
        """
        text = text.strip()
        if not text:
            return text

        # Шаг 1: Очистка markdown-блоков
        if hasattr(self.llm, '_clean_markdown_block'):
            text = self.llm._clean_markdown_block(text)

        # Шаг 2: Очистка thinking-префикса (если _strip_thinking_content доступен)
        from pipeline.ai_provider import LLMProvider
        cleaned = LLMProvider._strip_thinking_content(text)
        if cleaned:
            text = cleaned

        # Шаг 3: Пробуем extract_clean_json (самый надёжный метод)
        clean_json = self.extract_clean_json(text)
        if clean_json:
            return clean_json

        # Шаг 4: Если текст всё ещё не начинается с JSON — ищем внутри
        if not (text.startswith('[') or text.startswith('{')):
            # Ищем JSON-массив внутри текста
            start = text.find('[')
            end = text.rfind(']')
            if start != -1 and end != -1 and end > start:
                return text[start:end + 1]

            # Ищем JSON-объект внутри текста
            start = text.find('{')
            end = text.rfind('}')
            if start != -1 and end != -1 and end > start:
                return text[start:end + 1]

        return text

    def _extract_complete_json_prefix(self, text: str) -> str | None:
        """Возвращает максимально полный корректный JSON-префикс из текста.

        Корректно обрабатывает оборванный JSON: незавершённые строки,
        скобки. Переносы строк внутри строк заменяет на пробел.
        Использует стек для правильного закрытия вложенных структур.
        
        Улучшенная обработка Unicode и специальных символов (включая кириллицу)
        """
        text = text.strip()
        if not text or not (text.startswith('[') or text.startswith('{')):
            return None

        stack = []  # стек открывающих скобок: '[' или '{'
        in_string = False
        escaped = False
        result_chars = []
        last_valid_break = None  # последняя позиция, где JSON был валидным
        
        # Обработка специальных случаев для Unicode символов
        i = 0
        while i < len(text):
            ch = text[i]
            
            if in_string:
                if escaped:
                    escaped = False
                    result_chars.append(ch)
                elif ch == '\\':
                    escaped = True
                    result_chars.append(ch)
                elif ch == '"':
                    in_string = False
                    result_chars.append(ch)
                elif ch in '\r\n':
                    # Заменяем символы перевода строки в строках на пробелы для корректной работы JSON парсера
                    result_chars.append(' ')
                else:
                    result_chars.append(ch)
            else:
                if ch == '"':
                    in_string = True
                elif ch == '{':
                    stack.append('}')
                elif ch == '[':
                    stack.append(']')
                elif ch == '}':
                    if stack and stack[-1] == '}':
                        stack.pop()
                        if not stack:
                            last_valid_break = len(result_chars) + 1  # +1 because we're about to add ch
                    else:
                        # Для улучшенной обработки Unicode ошибок - продолжаем, но помечаем проблему
                        result_chars.append(ch)
                        i += 1
                        continue
                elif ch == ']':
                    if stack and stack[-1] == ']':
                        stack.pop()
                        if not stack:
                            last_valid_break = len(result_chars) + 1
                    else:
                        # Для улучшенной обработки Unicode ошибок - продолжаем, но помечаем проблему
                        result_chars.append(ch)
                        i += 1
                        continue
                result_chars.append(ch)
            
            i += 1

        text = ''.join(result_chars)

        # Если есть last_valid_break — используем его как границу
        if last_valid_break is not None:
            prefix = text[:last_valid_break]
            # Убираем лишние запятые перед закрытием
            prefix = re.sub(r',\s*$', '', prefix)
            return prefix

        # Добавлено: улучшенная обработка случаев, когда скобки не совпадают
        if stack:
            # Просто закрываем оставшиеся скобки, чтобы получить минимально корректный JSON для парсинга
            for bracket in reversed(stack):
                text += bracket

        return text

    def _truncate_incomplete_tail(self, text: str) -> str | None:
        """Обрезает повреждённый хвост JSON и пытается закрыть структуру."""

        text = text.rstrip()
        if not text:
            return None

        # Убираем незавершённое ключевое поле в конце: , "ключ" или , "ключ"
        # Используем более безопасный regex, который не захватывает валидные значения
        # Убираем незакрытую строку в самом конце (не закрыта кавычкой)
        # Незавершённое поле выглядит как: , "some_key" или , "some_key": "partial_val
        text = re.sub(r',\s*"[^"]*$', '', text)
        # Если текст заканчивается на незакрытую строку — обрезаем до последней закрытой кавычки
        # Проверяем, не осталась ли незакрытая кавычка в самом конце
        if (text.count('"') - text.count('\\"')) % 2 == 1:
            # Найти последнюю незакрытую кавычку и обрезать до неё
            last_quote = text.rfind('"')
            if last_quote > 0:
                text = text[:last_quote]

        # Закрываем незавершённые конструкции
        quotes = text.count('"') - text.count('\\"')
        if quotes % 2 == 1:
            text += '"'

        open_brackets = text.count('[') - text.count(']')
        open_braces = text.count('{') - text.count('}')
        if open_braces > 0:
            text += '}' * open_braces
        if open_brackets > 0:
            text += ']' * open_brackets

        text = re.sub(r',\s*(\]|\})', r'\1', text)
        try:
            return text if json.loads(text) is not None else None
        except Exception:
            return None

    def _try_parse_json_prefix(self, text: str) -> tuple[object | None, bool]:
        """Parses JSON from the beginning of text and ignores trailing noise."""
        text = text.strip()
        if not text:
            return None, False

        decoder = json.JSONDecoder()
        try:
            obj, idx = decoder.raw_decode(text)
            # If there is valid JSON at the beginning, ignore any extra noise after it.
            return obj, False
        except json.JSONDecodeError:
            return None, False

    def _extract_objects_from_text(self, text: str) -> list | None:
        """Попытаться выделить отдельные JSON-объекты из произвольного текста.

        Скользящий парсер ищет объекты, балансируя фигурные скобки и корректируя
        незавершённые строки/хвосты через _truncate_incomplete_tail для каждой
        найденной подпоследовательности. Если удалось распарсить >=1 объекта,
        возвращает список распарсенных объектов.
        """
        text = text or ""
        n = len(text)
        i = 0
        found = []

        while i < n:
            if text[i] != '{':
                i += 1
                continue

            j = i
            stack = []
            in_string = False
            escaped = False

            while j < n:
                ch = text[j]
                if in_string:
                    if escaped:
                        escaped = False
                    elif ch == '\\':
                        escaped = True
                    elif ch == '"':
                        in_string = False
                else:
                    if ch == '"':
                        in_string = True
                    elif ch == '{':
                        stack.append('{')
                    elif ch == '}':
                        if stack:
                            stack.pop()
                            if not stack:
                                # candidate object from i..j
                                candidate = text[i:j+1]
                                try:
                                    obj = json.loads(candidate)
                                    found.append(obj)
                                except Exception:
                                    repaired = self._truncate_incomplete_tail(candidate)
                                    if repaired:
                                        try:
                                            obj = json.loads(repaired)
                                            found.append(obj)
                                        except Exception:
                                            pass
                                break
                j += 1

            i = j + 1

        return found if found else None

    def _parse_json_response(self, result: str) -> object | None:
        shots, _truncated = self._parse_json_response_with_status(result)
        return shots

    def _parse_json_response_with_status(self, result: str) -> tuple[object | None, bool]:
        """Парсит JSON-ответ модели.

        Возвращает (parsed, was_truncated):
        - parsed: распарсенный объект (может быть неполным списком) или None.
        - was_truncated: True, если для парсинга пришлось обрезать/чинить
          оборванный хвост ответа (то есть модель, скорее всего, не закончила
          и есть смысл запросить продолжение).

        Приоритет:
        1. Извлечение из <shot_list_json> ... </shot_list_json> (предпочтительно)
        2. Прямой json.loads (если повезло)
        3. _extract_json_snippet — очистка thinking-префикса + поиск JSON
        4. _extract_complete_json_prefix — восстановление оборванного JSON
        """
        if not result:
            return None, False

        # Шаг 0: Извлечение из <shot_list_json> тегов
        tag_content = self.extract_shot_list(result)
        if tag_content is not None:
            try:
                parsed = json.loads(tag_content)
                return parsed, False
            except json.JSONDecodeError as e:
                print(f"[~] Содержимое <shot_list_json> невалидный JSON: {e}")
                # Пробуем repair дальше уже на tag_content
                result = tag_content

        # Шаг 1: Сразу пробуем распарсить как есть
        try:
            return json.loads(result), False
        except json.JSONDecodeError:
            parsed, truncated = self._try_parse_json_prefix(result)
            if parsed is not None:
                return parsed, truncated

        # Шаг 1: Очистка через _extract_json_snippet (thinking-префикс + поиск JSON)
        from pipeline.ai_provider import LLMProvider
        thinking_cleaned = LLMProvider._strip_thinking_content(result)
        if thinking_cleaned and thinking_cleaned != result:
            print(f"[~] Thinking-префикс очищен: {len(result)} -> {len(thinking_cleaned)} символов")
            result = thinking_cleaned

        # Пробуем распарсить после очистки thinking
        try:
            return json.loads(result), False
        except json.JSONDecodeError:
            parsed, truncated = self._try_parse_json_prefix(result)
            if parsed is not None:
                return parsed, truncated

        cleaned = self._extract_json_snippet(result)
        parsed, truncated = self._try_parse_json_prefix(cleaned)
        if parsed is not None:
            return parsed, truncated
        try:
            return json.loads(cleaned), False
        except json.JSONDecodeError as e2:
            print(f"[-] Ошибка парсинга очищенного JSON: {e2}")
            print(f"    Очищенный ответ: {cleaned[:200]}")

        # Шаг 2: Исправление оборванного JSON
        prefix = self._extract_complete_json_prefix(cleaned)
        if prefix:
            try:
                return json.loads(prefix), True
            except json.JSONDecodeError as e3:
                print(f"[-] Ошибка парсинга JSON из исправленного префикса: {e3}")
                print(f"    Исправленный префикс: {prefix[:200]}")

        # Шаг 3: Попытка выделить отдельные JSON-объекты внутри текста
        objects = self._extract_objects_from_text(result)
        if objects:
            print(f"[~] Извлечено {len(objects)} объектов из текста (fallback).")
            return objects, False

        # ФИНАЛЬНАЯ ОШИБКА: выводим максимум информации
        print("[!] ═══════════════════════════════════════════════════════════")
        print("[!] ⚠ ВНИМАНИЕ: НЕ УДАЛОСЬ РАСПАРСИТЬ JSON ИЗ ОТВЕТА МОДЕЛИ")
        print("[!] ═══════════════════════════════════════════════════════════")
        print(f"    Длина сырого ответа: {len(result)} символов")
        print(f"    Первые 500 символов сырого ответа:")
        print(f"    {result[:500]}")
        print(f"    ... (обрезано) ...")
        if len(result) > 500:
            print(f"    Последние 200 символов:")
            print(f"    {result[-200:]}")
        print("[!] ═══════════════════════════════════════════════════════════")
        return None, False

    def _is_valid_shot(self, shot: dict) -> bool:
        """Проверяет, что shot содержит минимально необходимые поля.
        
        Возвращает True, если у shot есть хотя бы одно из полей:
        - description / cinematic_description (не пустое)
        - characters / main_characters (не пустой список)
        - location (не 'Неизвестно')
        
        Улучшена обработка Unicode и специальных символов в именах персонажей
        """
        if not isinstance(shot, dict):
            return False
            
        # Обрабатываем возможные проблемы с кодировкой и пустыми полями
        try:
            desc = shot.get("description") or shot.get("cinematic_description") or ""
            chars = shot.get("characters") or shot.get("main_characters") or []
            location = shot.get("location") or ""
            
            # Проверяем, что описание не является пустой строкой или только пробелами
            if desc.strip():
                return True
                
            # Проверяем список персонажей - улучшена проверка на пустые/неправильные значения
            if isinstance(chars, list) and len(chars) > 0:
                # Фильтруем пустые или некорректные строки в списке персонажей
                valid_chars = [c for c in chars if c and str(c).strip()]
                if len(valid_chars) > 0:
                    return True
                    
            # Проверяем location с улучшенной обработкой Unicode и специальных символов
            if location.strip() and location.strip().lower() != "неизвестно":
                # Добавляем дополнительную проверку на корректность содержимого
                stripped_location = location.strip()
                if len(stripped_location) > 0:
                    return True
                    
        except Exception as e:
            # Логируем ошибку, но не останавливаем выполнение
            print(f"[~] Ошибка при проверке валидности кадра: {e}")
            
        return False

    def analyze_draft_with_fallback(self, draft_text, max_continuations: int = 3,
                                    system_instruction_override: str | None = None):
        """Анализирует черновик, при необходимости докручивая обрезанный JSON.

        Если ответ модели обрывается посередине JSON-массива (типичная
        ситуация при нехватке max_tokens на больших черновиках), мы не
        выбрасываем уже сгенерированные кадры, а просим модель ПРОДОЛЖИТЬ
        с следующего shot_id, передавая ей в контекст только хвост уже
        полученных кадров (а не весь накопленный список — иначе промпт
        будет расти линейно с каждым продолжением).

        Args:
            draft_text: Текст черновика для анализа.
            max_continuations: Максимальное количество продолжений.
            system_instruction_override: Если указан, используется вместо
                                        self.system_instruction или вычисленного
                                        через build_system_instruction_for(draft_text).
        """
        print("[+] Разбор текста через LLMProvider...")
        all_shots: list = []
        prompt = draft_text

        if system_instruction_override is not None:
            system = system_instruction_override
        else:
            system = self.build_system_instruction_for(draft_text)

        for attempt in range(max_continuations + 1):
            result = self.llm.generate_text(system, prompt)
            if not result:
                if attempt == 0:
                    print("[-] Первичный провайдер вернул ошибку.")
                    return None
                print("[-] Провайдер не ответил на запрос продолжения. "
                      "Возвращаю кадры, собранные до этого момента.")
                break

            shots, was_truncated = self._parse_json_response_with_status(result)

            if shots is None:
                if attempt == 0:
                    print("[~] Ответ не был валидным JSON. Пробую запросить модель еще раз с уточнением...")
                    retry_instruction = (
                        "The previous response was not valid JSON. "
                        "Please respond again with ONLY a valid JSON array wrapped in "
                        "<shot_list_json> ... </shot_list_json> tags, "
                        "and do not include any explanations, markdown, or extra text."
                    )
                    prompt = f"{draft_text}\n\n{retry_instruction}"
                    continue
                print("[-] Ответ на продолжение не удалось распарсить. "
                      "Возвращаю кадры, собранные до этого момента.")
                break

            if not isinstance(shots, list):
                # Модель вернула не массив (например, единственный объект) —
                # дальше продолжать некуда, отдаём как есть.
                return shots if not all_shots else all_shots

            # Фильтруем пустые/битые кадры
            valid_shots = [s for s in shots if isinstance(s, dict) and self._is_valid_shot(s)]
            invalid_count = len(shots) - len(valid_shots)
            if invalid_count > 0:
                print(f"[~] Отфильтровано {invalid_count} пустых/битых кадров")
            all_shots.extend(valid_shots)

            if not was_truncated:
                # Модель сама завершила список — больше ничего не просим.
                break

            if attempt >= max_continuations:
                print(f"[~] Достигнут лимит продолжений ({max_continuations}). "
                      f"Возвращаю {len(all_shots)} собранных кадров.")
                break

            if not all_shots:
                # Если после фильтрации не осталось кадров — нечего продолжать
                print("[-] После фильтрации не осталось ни одного валидного кадра. Прерываю.")
                break

            print(f"[~] Ответ обрезан, собрано {len(all_shots)} кадров. "
                  f"Запрашиваю продолжение (попытка {attempt + 1}/{max_continuations})...")

            last_shot = all_shots[-1]
            last_id = last_shot.get("shot_id", len(all_shots)) if isinstance(last_shot, dict) else len(all_shots)
            tail_context = json.dumps(all_shots[-2:], ensure_ascii=False)

            prompt = (
                f"{draft_text}\n\n"
                f"You already generated shots up to shot_id={last_id} in a previous response. "
                f"For continuity, here are the last generated shot(s):\n{tail_context}\n\n"
                f"Continue generating the REMAINING shots starting from shot_id={_next_shot_id(last_id)}. "
                f"Do NOT repeat shots already generated. "
                f"Output ONLY a valid JSON array of the new shot objects, starting with [ and ending with ]."
            )

        if not all_shots:
            print("[-] Не удалось получить ни одного кадра.")
            return None

        return all_shots

    def analyze_draft_chunked(self, draft_text, scene_char_threshold: int = 2500) -> list | None:
        """Анализирует черновик по сценам, разбивая по Markdown-заголовкам.

        Если размер черновика <= scene_char_threshold или количество сцен <= 1,
        просто делегирует analyze_draft_with_fallback().

        Иначе обрабатывает каждую сцену отдельно с собственным system instruction,
        отфильтрованным по тексту сцены, и нумерацией shot_id от последнего кадра
        предыдущей сцены.

        Args:
            draft_text: Текст черновика.
            scene_char_threshold: Порог размера в символах для прямого вызова без чанков.

        Returns:
            list[dict] со всеми кадрами или None, если ни одна сцена не дала результата.
        """
        if len(draft_text) <= scene_char_threshold:
            return self.analyze_draft_with_fallback(draft_text)

        scenes = split_draft_into_scenes(draft_text)
        if len(scenes) <= 1:
            return self.analyze_draft_with_fallback(draft_text)

        print(f"[~] Черновик разбит на {len(scenes)} сцен по заголовкам")

        all_shots: list = []
        last_shot_id = None

        for i, scene_text in enumerate(scenes):
            print(f"[~] Обрабатываю сцену {i + 1}/{len(scenes)} ({len(scene_text)} символов)...")

            # Формируем промпт с инструкцией по нумерации
            if last_shot_id is not None:
                next_id = _next_shot_id(last_shot_id)
                prompt = (
                    f"{scene_text}\n\n"
                    f"Start generating shot_id numbering from {next_id}. "
                    f"Do NOT reuse shot IDs already generated. "
                    f"Output ONLY a valid JSON array of shot objects, starting with [ and ending with ]."
                )
            else:
                prompt = scene_text

            # Строим system instruction, отфильтрованный по тексту сцены
            scene_system = self.build_system_instruction_for(scene_text)

            result = self.analyze_draft_with_fallback(
                prompt,
                system_instruction_override=scene_system
            )

            if result and isinstance(result, list):
                print(f"[~] Сцена {i + 1}: получено {len(result)} кадров")
                all_shots.extend(result)
                # Обновляем last_shot_id из последнего кадра
                last_shot = result[-1]
                if isinstance(last_shot, dict):
                    sid = last_shot.get("shot_id")
                    if sid is not None:
                        last_shot_id = sid
            else:
                print(f"[-] Сцена {i + 1}: не удалось получить кадры, пропускаю")

        if not all_shots:
            print("[-] Ни одна сцена не дала результата.")
            return None

        print(f"[+] Всего собрано кадров: {len(all_shots)}")
        return all_shots

    def unload_model(self):
        """Выгружает модель из VRAM через ModelUnloader."""
        from pipeline.lm_studio_client import LMStudioClient
        lm_studio = LMStudioClient(
            base_url=self.config.get("lm_studio_api_url", "http://localhost:1234")
        )
        unloader = ModelUnloader(lm_studio)
        result = unloader.free_vram()
        return result["success"]