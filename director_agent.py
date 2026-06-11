import json
import os
import re
import requests
from ai_provider import LLMProvider
from model_unloader import ModelUnloader
from prompt_rules import PromptRulesRegistry


class DirectorAgent:
    def __init__(self, config, base_dir=None):
        self.config = config
        self.llm = LLMProvider(config)
        self.unloader = ModelUnloader(None)  # будет инициализирован при вызове unload
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.prompt_rules = PromptRulesRegistry(config, self.base_dir)
        self.rule_set = self.prompt_rules.get_rule_set()
        self.character_descriptions = self._load_character_descriptions()
        self.monster_descriptions = self._load_monster_descriptions()
        self.system_instruction = self._build_system_instruction()

    def _load_entity_type_from_file(self, content: str) -> str | None:
        """Извлекает type из frontmatter .md файла."""
        match = re.search(r"^---\s*\n.*?\btype:\s*\"?([^\"]+)\"?\s*\n", content, re.MULTILINE | re.DOTALL)
        if match:
            return match.group(1).strip().lower()
        return None

    def _load_character_descriptions(self) -> str:
        """Загружает описания персонажей (type: character) из descriptions/.

        Собирает .md файлы с type: character в frontmatter, парсит имя и описание,
        возвращает единый текстовый блок для добавления в system instruction.
        """
        descriptions_dir = os.path.normpath(
            os.path.join(self.base_dir, "..", "02_Database", "Characters", "descriptions")
        )
        if not os.path.isdir(descriptions_dir):
            return ""

        blocks = []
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

            # Проверяем тип: только type: character
            entity_type = self._load_entity_type_from_file(content)
            if entity_type and entity_type != "character":
                continue

            # Если тип не указан — пропускаем (это монстры или общие файлы без frontmatter)
            if entity_type is None:
                # Эвристика: если в названии файла есть monster/enemy/hell — пропускаем
                name_lower = filename.lower()
                if any(kw in name_lower for kw in ["monster", "enemy", "hell", "hell-dog", "hell_dog"]):
                    continue

            # Извлекаем имя из frontmatter (name: ...)
            name_match = re.search(r"^---\s*\n.*?\bname:\s*\"?([^\"]+)\"?\s*\n", content, re.MULTILINE)
            char_name = name_match.group(1).strip() if name_match else os.path.splitext(filename)[0]

            # Извлекаем описание (текст после frontmatter, вне ```-блоков)
            body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)
            # Убираем Obsidian-вставки ![[...]]
            body = re.sub(r"!\[\[.*?\]\]", "", body)
            body = body.strip()

            if body:
                blocks.append(f"=== {char_name} ===\n{body}")

        if not blocks:
            return ""

        combined = "\n\n".join(blocks)
        print(f"[+] Загружено описаний персонажей: {len(blocks)}")
        return f"\n\n### REFERENCE: Character visual descriptions\nUse the following descriptions for character consistency:\n\n{combined}"

    def _load_monster_descriptions(self) -> str:
        """Загружает описания монстров (type: monster или файлы с monster/enemy в названии) из descriptions/.

        Возвращает текстовый блок для добавления в system instruction.
        """
        descriptions_dir = os.path.normpath(
            os.path.join(self.base_dir, "..", "02_Database", "Characters", "descriptions")
        )
        if not os.path.isdir(descriptions_dir):
            return ""

        blocks = []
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

            # Проверяем: type: monster в frontmatter ИЛИ ключевые слова в имени файла
            entity_type = self._load_entity_type_from_file(content)
            name_lower = filename.lower()
            is_monster_by_type = (entity_type == "monster")
            is_monster_by_name = any(kw in name_lower for kw in ["monster", "enemy", "hell", "hell-dog", "hell_dog"])

            if not (is_monster_by_type or is_monster_by_name):
                continue

            # Извлекаем имя
            name_match = re.search(r"^---\s*\n.*?\bname:\s*\"?([^\"]+)\"?\s*\n", content, re.MULTILINE)
            monster_name = name_match.group(1).strip() if name_match else os.path.splitext(filename)[0]

            # Извлекаем описание
            body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)
            body = re.sub(r"!\[\[.*?\]\]", "", body)
            body = body.strip()

            if body:
                blocks.append(f"=== {monster_name} ===\n{body}")

        if not blocks:
            return ""

        combined = "\n\n".join(blocks)
        print(f"[+] Загружено описаний монстров: {len(blocks)}")
        return f"\n\n### REFERENCE: Monster visual descriptions\nUse the following descriptions for monster visual consistency when monsters appear in a shot:\n\n{combined}"

    def _build_system_instruction(self) -> str:
        base_instruction = ""
        if self.rule_set:
            base_instruction = self.rule_set.build_storyboard_system_instruction(
                target_style=self.config.get("target_style", "lineart")
            )
        else:
            base_instruction = (
                "You are an expert AI Film Director and Storyboard Artist. Your job is to adapt a raw story/idea "
                "into a highly cinematic, beat-by-beat shot list for a comic/graphic novel or film storyboard.\n\n"
                "For each shot, you must generate:\n"
                "1. Shot ID (e.g., '001', '002').\n"
                "2. Cinematic Description (action, framing, camera angle, lighting, emotions).\n"
                "3. Reusable prompt for generation. It must be in English, descriptive, "
                "and focus on anatomical correctness, specific gear, and character consistency.\n"
            "4. characters — list of character names involved in the shot.\n"
            "5. location — name of the location.\n\n"
            "CRITICAL: You must output ONLY a valid JSON array of objects. No prose, no conversation. "
            "Your output must start with [ and end with ]"
            )

        # Добавляем описания персонажей, если они есть
        if self.character_descriptions:
            base_instruction += self.character_descriptions

        # Добавляем описания монстров, если они есть
        if self.monster_descriptions:
            base_instruction += self.monster_descriptions

        # --- СТРОГИЙ ФОРМАТ ДЛЯ reusable_prompt ---
        prompt_format_block = """

### STRICT FORMAT for reusable_prompt
The reusable_prompt field in each shot MUST use the following section-based structure.
Each section is a bracketed header followed by a detailed description on the SAME line or next line.

STRUCTURE:
[Composition & Scene]: framing, camera angle, action description, background/environment details.

[Subject - {Character Name}]: Full detailed visual description of the character. Include age, build, hair, beard, facial expression, clothing, gear, weapons. Use the exact details from the provided REFERENCE: Character visual descriptions block above.

[Enemies - {Name}]: (ONLY if monsters/enemies appear in this shot) Full detailed visual description of the monsters. Use the exact details from the provided REFERENCE: Monster visual descriptions block above.

[Art Style]: (will be added separately - leave empty or write "see style template")

[Lighting & Color]: (will be added separately - leave empty or write "see style template")

IMPORTANT RULES:
- Total prompt length: 100 to 200 words. Strict maximum: 360 words.
- Do NOT use Booru-style tags (1girl, solo, etc.). Use natural declarative English sentences.
- Do NOT use quality buzzwords: masterpiece, best quality, 8k, highly detailed, ultra realistic.
- The prompt must be directly usable for FLUX.2-Klein-9B-FP8 image generation.
- Use the REFERENCE character/monster descriptions to ensure visual consistency across shots.
"""
        base_instruction += prompt_format_block

        return base_instruction

    def _extract_json_snippet(self, text: str) -> str:
        """Пытается извлечь JSON-переменную из ответа LLM, даже если вокруг есть пояснения."""
        text = text.strip()

        if hasattr(self.llm, '_clean_markdown_block'):
            text = self.llm._clean_markdown_block(text)

        # Если ответ уже валидный JSON
        if text.startswith('[') or text.startswith('{'):
            return text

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
        """
        text = text.strip()
        if not text or not (text.startswith('[') or text.startswith('{')):
            return None

        stack = []  # стек открывающих скобок: '[' или '{'
        in_string = False
        escaped = False
        result_chars = []
        last_valid_break = None  # последняя позиция, где JSON был валидным

        for ch in text:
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
                        break  # несоответствие скобок — обрываем
                elif ch == ']':
                    if stack and stack[-1] == ']':
                        stack.pop()
                        if not stack:
                            last_valid_break = len(result_chars) + 1
                    else:
                        break
                result_chars.append(ch)

        text = ''.join(result_chars)

        # Если есть last_valid_break — используем его как границу
        if last_valid_break is not None:
            prefix = text[:last_valid_break]
            # Убираем лишние запятые перед закрытием
            import re
            prefix = re.sub(r',\s*$', '', prefix)
            return prefix

        # Закрываем незавершённую строку
        if in_string:
            text = text + '"'

        # Закрываем незавершённые скобки в правильном порядке
        if stack:
            for bracket in reversed(stack):
                text = text + bracket

        # Убираем запятые перед последней закрывающей скобкой
        # (могли остаться от незавершённых полей объекта)
        import re
        # Ищем последнюю закрывающую скобку
        last_close = max(text.rfind('}'), text.rfind(']'))
        if last_close >= 1:
            # Убираем запятые и пробелы между последним значением и скобкой
            before = text[:last_close]
            after = text[last_close:]
            before = re.sub(r',\s*$', '', before)
            text = before + after
            # Проверяем, что получилось хоть что-то осмысленное
            try:
                json.loads(text)
                return text
            except json.JSONDecodeError:
                repaired = self._truncate_incomplete_tail(text)
                if repaired:
                    return repaired
                # Если первый символ '[' — пытаемся вернуть пустой массив
                if text.startswith('['):
                    return '[]'
                return '{}'

        return None

    def _truncate_incomplete_tail(self, text: str) -> str | None:
        """Обрезает повреждённый хвост JSON и пытается закрыть структуру."""
        import re

        text = text.rstrip()
        if not text:
            return None

        # Убираем незавершённое ключевое или строковое поле в конце
        text = re.sub(r',\s*"[^"]*$', '', text)
        text = re.sub(r'"[^"]*$', '"', text)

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

    def _parse_json_response(self, result: str) -> object | None:
        if not result:
            return None

        try:
            return json.loads(result)
        except json.JSONDecodeError as e1:
            cleaned = self._extract_json_snippet(result)
            if cleaned != result:
                try:
                    return json.loads(cleaned)
                except json.JSONDecodeError as e2:
                    print(f"[-] Ошибка парсинга очищенного JSON: {e2}")
                    print(f"    Очищенный ответ: {cleaned[:200]}")

            prefix = self._extract_complete_json_prefix(cleaned if cleaned else result)
            if prefix and prefix != result:
                try:
                    return json.loads(prefix)
                except json.JSONDecodeError as e3:
                    print(f"[-] Ошибка парсинга JSON из исправленного префикса: {e3}")
                    print(f"    Исправленный префикс: {prefix[:200]}")

            print(f"[-] Ошибка парсинга JSON из ответа LLM: {e1}")
            print(f"    Ответ начинается с: {result[:200]}")
            return None

        return None

    def analyze_draft_with_fallback(self, draft_text):
        print("[+] Разбор текста через LLMProvider...")
        result = self.llm.generate_text(self.system_instruction, draft_text)
        if not result:
            print("[-] Первичный провайдер вернул ошибку.")
            return None

        shots = self._parse_json_response(result)
        if shots is not None:
            return shots

        print("[~] Ответ не был валидным JSON. Пробую запросить модель еще раз с уточнением...")
        retry_instruction = (
            "The previous response was not valid JSON. "
            "Please respond again with ONLY a valid JSON array of shot objects, "
            "and do not include any explanations, markdown, or extra text."
        )
        corrected_prompt = f"{draft_text}\n\n{retry_instruction}"
        retry_result = self.llm.generate_text(self.system_instruction, corrected_prompt)
        if not retry_result:
            print("[-] Повторный запрос к LLM не дал результата.")
            return None

        shots = self._parse_json_response(retry_result)
        if shots is not None:
            return shots

        print("[-] Повторный ответ модели также не удалось распарсить")
        return None

    def unload_model(self):
        """Выгружает модель из VRAM через ModelUnloader."""
        from lm_studio_client import LMStudioClient
        lm_studio = LMStudioClient(
            base_url=self.config.get("lm_studio_api_url", "http://localhost:1234")
        )
        unloader = ModelUnloader(lm_studio)
        result = unloader.free_vram()
        return result["success"]
