import os
import json
import re
import base64
from PIL import Image
from pipeline.ai_provider import LLMProvider
from pipeline.prompt_rules import PromptRulesRegistry


class ReferenceManager:
    def __init__(self, config_path=None):
        if config_path is None:
            config_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "config", "project_config.json"))
        with open(config_path, "r", encoding="utf-8") as f:
            project_config = json.load(f)

        self.vault_root = project_config["vault_root"]
        self.config = self._merge_app_config(project_config)
        self.prompt_rules = PromptRulesRegistry(self.config, self.vault_root)
        self.llm = LLMProvider(self.config)

    def _merge_app_config(self, project_config: dict) -> dict:
        app_config_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "config", "config.json"))
        if os.path.exists(app_config_path):
            try:
                with open(app_config_path, "r", encoding="utf-8") as f:
                    app_config = json.load(f)
                merged = {**project_config, **app_config}
                return merged
            except Exception:
                pass
        return project_config

    def get_absolute_path(self, relative_path):
        """Конвертирует обсидиановский путь в абсолютный на диске"""
        return os.path.normpath(os.path.join(self.vault_root, relative_path))

    def extract_png_prompt(self, relative_path):
        """Вытаскивает оригинальный SDXL промпт из метаданных изображения (PNG/JPEG)"""
        abs_path = self.get_absolute_path(relative_path)
        valid_ext = ('.png', '.jpg', '.jpeg', '.webp')
        if not os.path.exists(abs_path) or not abs_path.lower().endswith(valid_ext):
            return None
        try:
            with Image.open(abs_path) as img:
                info = img.info
                # Ищем стандартные ключи генераторов (WebUI/ComfyUI)
                if 'parameters' in info:
                    return info['parameters']
                if 'prompt' in info:
                    return info['prompt']
        except Exception as e:
            print(f"[-] Не удалось прочитать метаданные из {relative_path}: {e}")
        return None

    def encode_image_base64(self, abs_path, max_size=1024):
        """Кодирует изображение в base64, предварительно уменьшая до max_size px (чтобы не перегружать Vision API)"""
        img = Image.open(abs_path)
        w, h = img.size
        if max(w, h) > max_size:
            ratio = max_size / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
            print(f"[~] Изображение уменьшено: {w}x{h} -> {img.size[0]}x{img.size[1]}")
        import io
        buf = io.BytesIO()
        fmt = "PNG" if abs_path.lower().endswith('.png') else "JPEG"
        img.save(buf, format=fmt, quality=85)
        return base64.b64encode(buf.getvalue()).decode('utf-8')

    @staticmethod
    def _clean_markdown_block(text: str) -> str:
        result = text.strip()
        if result.startswith("```"):
            lines = result.splitlines()
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            result = "\n".join(lines).strip()
        return result

    def _find_card_path(self, entity_key: str) -> str | None:
        cards_dir = os.path.join(
            self.vault_root,
            "AI_Film_Factory_Sandbox",
            "database",
            "characters"
        )
        if not os.path.isdir(cards_dir):
            return None

        pretty_name = "-".join([word.capitalize() for word in entity_key.split("-")])
        direct_path = os.path.join(cards_dir, f"{pretty_name}.md")
        if os.path.exists(direct_path):
            return direct_path

        normalized = entity_key.lower().replace("_", "-").replace(" ", "-")
        for filename in os.listdir(cards_dir):
            if not filename.lower().endswith(".md"):
                continue
            name = os.path.splitext(filename)[0].lower()
            if name == normalized or name.replace("_", "-") == normalized or normalized in name or name in normalized:
                return os.path.join(cards_dir, filename)

        return None

    @staticmethod
    def _extract_prompt_from_markdown(content: str, headings: list[str] | None = None) -> str | None:
        if headings is None:
            headings = [
                r"###\s*✏️\s*Оптимизированный Flux2 Lineart Промпт",
                r"###\s*✏️\s*Optimized Flux2 Lineart Prompt",
                r"###\s*✏️\s*Reusable Prompt",
                r"###\s*✏️\s*Optimized Prompt",
                r"###\s*✏️\s*Flux2 Prompt",
                r"###\s*✏️\s*Prompt",
            ]

        for heading in headings:
            pattern = rf"{heading}\s*\n```(?:text)?\n(.*?)\n```"
            match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
            if match:
                return match.group(1).strip()

        # Fallback: первый подходящий блок кода без строгого заголовка
        fallback = re.search(r"```(?:text)?\n(.*?)\n```", content, re.DOTALL | re.IGNORECASE)
        if fallback:
            return fallback.group(1).strip()

        return None

    def get_prompt_from_card(self, entity_key: str) -> str | None:
        """Извлекает оптимизированный промпт из .md карточки персонажа.

        Ищет файл по шаблону: {vault_root}/AI_Film_Factory_Sandbox/database/characters/{Pretty-name}.md
        где Pretty-name = capitalize каждого сегмента entity_key через дефис.

        Поддерживает несколько вариантов заголовков:
            - ✏️ Оптимизированный Flux2 Lineart Промпт
            - ✏️ Reusable Prompt
            - ✏️ Optimized Flux2 Lineart Prompt
            - ✏️ Optimized Prompt
            - ✏️ Flux2 Prompt

        Если указанный заголовок не найден, возвращает первый код-блок `text` в файле.
        """
        card_path = self._find_card_path(entity_key)
        if not card_path:
            print(f"[!] Карточка для сущности {entity_key} не найдена.")
            return None

        try:
            with open(card_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[-] Ошибка чтения карточки {card_path}: {e}")
            return None

        prompt_text = self._extract_prompt_from_markdown(content)
        if not prompt_text:
            print(f"[!] Не найден промпт в карточке {os.path.basename(card_path)}")
            return None

        print(f"[+] Injecting optimized prompt for {entity_key} from {os.path.basename(card_path)}")
        return prompt_text

    def adapt_reference_via_vision(self, entity_key):
        """
        Берет сущность, вытягивает из нее картинку + метаданные,
        и отправляет в Qwen Vision для создания идеального Flux2-промпта.
        Использует проверенную структуру запроса из batch_metadata.py.
        """
        entity_key = entity_key.lower().strip()
        if entity_key not in self.config["entities"]:
            print(f"[-] Сущность {entity_key} не найдена в конфиге.")
            return None

        entity_data = self.config["entities"][entity_key]
        main_ref = entity_data["main_reference"]
        abs_main_path = self.get_absolute_path(main_ref)

        print(f"[~] [Vision] Анализ сущности [{entity_key}]...")

        # 1. Извлекаем родные метаданные SDXL (если они есть)
        sdxl_prompt = self.extract_png_prompt(main_ref)
        sdxl_context = f"\nOriginal reference prompt (SDXL tags used previously):\n{sdxl_prompt}" if sdxl_prompt else ""

        if not os.path.exists(abs_main_path):
            print(f"[-] Файл изображения не найден: {abs_main_path}")
            return None

        rule_set = self.prompt_rules.get_rule_set(self.config.get("default_prompt_rule_set"))
        if not rule_set:
            print("[-] Набор правил промптов не загружен. Проверьте config.json или project_config.json.")
            return None

        system_instruction = rule_set.build_vision_system_instruction(
            entity_type=entity_data.get("type", "character"),
            entity_key=entity_key,
            extra_context=sdxl_context
        )

        print(f"[~] [Vision] Отправка запроса для сущности [{entity_key}] через провайдера {self.config.get('providers', {}).get('vision_analysis', 'lm_studio')}...")
        response_text = self.llm.analyze_image(abs_main_path, system_instruction)
        if not response_text:
            print("[-] Не удалось получить от Vision-провайдера ответ на оптимизированный промпт.")
            return None

        flux_prompt = self._clean_markdown_block(response_text)
        if flux_prompt:
            print(f"[+] Успешно сгенерирован эталонный промпт для {entity_key}!")
            return flux_prompt

        print("[-] Vision-провайдер вернул пустой ответ.")
        return None