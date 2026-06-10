import os
import json
import re
import base64
import requests
from PIL import Image
from lm_studio_client import LMStudioClient


class ReferenceManager:
    def __init__(self, config_path="project_config.json"):
        with open(config_path, "r", encoding="utf-8") as f:
            self.config = json.load(f)
        self.vault_root = self.config["vault_root"]
        self.lm_studio = LMStudioClient()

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

    def get_prompt_from_card(self, entity_key: str) -> str | None:
        """Извлекает оптимизированный Flux2-промпт из .md карточки персонажа.

        Ищет файл по шаблону: {vault_root}/AI_Film_Factory_Sandbox/02_Database/Characters/{Pretty-name}.md
        где Pretty-name = capitalize каждого сегмента entity_key через дефис.

        Возвращает текст из блока ```text ... ``` (после заголовка Flux2 Lineart Промпт),
        или None если файл/блок не найден.
        """
        # Строим имя файла: "hell-dog-white-death" -> "Hell-dog-white-death.md"
        pretty_name = "-".join([word.capitalize() for word in entity_key.split("-")])
        card_filename = f"{pretty_name}.md"

        card_path = os.path.join(
            self.vault_root,
            "AI_Film_Factory_Sandbox",
            "02_Database",
            "Characters",
            card_filename
        )

        if not os.path.exists(card_path):
            print(f"[!] Карточка для сущности {entity_key} не найдена: {card_path}")
            return None

        try:
            with open(card_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[-] Ошибка чтения карточки {card_path}: {e}")
            return None

        # Ищем блок ```text ... ``` после заголовка Flux2 Lineart Промпт
        # Шаблон: ### ✏️ Оптимизированный Flux2 Lineart Промпт\n\`\`\`text\n(.*?)\n\`\`\`
        pattern = r"### ✏️ Оптимизированный Flux2 Lineart Промпт\s*\n```text\n(.*?)\n```"
        match = re.search(pattern, content, re.DOTALL)
        if not match:
            print(f"[!] Не найден блок промпта в карточке {card_filename}")
            return None

        prompt_text = match.group(1).strip()
        if prompt_text:
            print(f"[+] Injecting optimized prompt for {entity_key}")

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

        # 2. Формируем системный промпт в зависимости от типа сущности
        if entity_data["type"] == "monster":
            system_instruction = (
                "You are a lead VFX Art Director and horror anatomy expert. "
                "Analyze the provided reference image of a mutated monster dog. "
                "Your task is to translate and adapt this entity description for the Flux2 image generation model.\n\n"
                "Flux2 requires a detailed, descriptive, natural language sentence structure instead of chaotic tags. "
                "Describe its aggressive body anatomy, unique mutations (fur color, jaw deformations, exposed tissue, oozing wounds, glowing or empty eyes), "
                "and ensure the prompt conveys absolute brutal horror (body horror, aggressive stance, snarling, vicious posture).\n\n"
                "Crucially, embed these style constraints directly into the description: 'black and white comic book lineart style, clean ink contours, stark high contrast sketch'.\n\n"
                "Output ONLY the final optimized English prompt inside a markdown code block or as a plain single paragraph. No introductory text, no conversational chitchat."
            )
        else:
            system_instruction = (
                "You are a cinematic concept artist. Analyze the character reference image. "
                "Describe the character's face, features, expression, clothing, and tactical gear in meticulous detail for Flux2 consistency.\n\n"
                "Crucially, embed these style constraints directly into the description: 'black and white comic book lineart style, clean ink contours, stark high contrast sketch'.\n\n"
                "Output ONLY the final optimized English prompt. No conversational chitchat."
            )

        if not os.path.exists(abs_main_path):
            print(f"[-] Файл изображения не найден: {abs_main_path}")
            return None

        # Определяем правильный формат в зависимости от расширения
        ext = os.path.splitext(abs_main_path)[1].lower()
        mime_type = "image/png" if ext == ".png" else "image/jpeg"

        base64_image = self.encode_image_base64(abs_main_path)

        # Строим иверенную структуру сообщений
        messages = [
            {
                "role": "system",
                "content": system_instruction
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"Entity Key: {entity_key}{sdxl_context}\nExtract and rewrite the prompt based on this image asset:"
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{base64_image}"
                        }
                    }
                ]
            }
        ]

        url = "http://localhost:1234/v1/chat/completions"

        # Предварительная проверка: доступен ли LM Studio
        if not self.lm_studio.is_available():
            print("[-] LM Studio не запущен или недоступен на localhost:1234. Запустите LM Studio и загрузите vision-модель.")
            return None

        # Берём модель из конфига (по умолчанию qwen3.6-35b-a3b) и проверяем, загружена ли она
        selected_model = self.config.get("vision_model", "qwen3.6-35b-a3b")
        available = self.lm_studio.get_available_models()
        print(f"[~] Доступные модели в LM Studio: {available}")
        if selected_model not in available:
            print(f"[-] Модель {selected_model} не найдена среди загруженных в LM Studio.")
            print(f"    Загрузите {selected_model} и повторите попытку.")
            return None

        print(f"[+] Выбрана модель для Vision: {selected_model}")

        payload = {
            "model": selected_model,
            "messages": messages,
            "temperature": 0.55,
            "max_tokens": 2000
        }

        try:
            print(f"[~] Отправка запроса к Vision API (модель: {payload['model']})...")
            response = requests.post(url, json=payload, timeout=600)
            if response.status_code == 200:
                msg = response.json()['choices'][0]['message']
                content = msg.get('content', '').strip()
                # Некоторые модели кладут ответ в reasoning_content, а content оставляют пустым
                if not content:
                    content = msg.get('reasoning_content', '').strip()
                flux_prompt = content
                # LLM нередко оборачивает ответ в markdown-код-блоки — убираем их
                if flux_prompt.startswith("```"):
                    lines = flux_prompt.splitlines()
                    # Убираем первую строку (``` или ```lang) и последнюю (```)
                    if lines[-1].strip() == "```":
                        lines = lines[1:-1]
                    else:
                        lines = lines[1:]
                    flux_prompt = "\n".join(lines).strip()
                print(f"[+] Успешно сгенерирован эталонный промпт для {entity_key}!")
                return flux_prompt
            else:
                print(f"[-] Ошибка Vision API: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            print(f"[-] Критическая ошибка сети при работе с Vision: {e}")
            return None