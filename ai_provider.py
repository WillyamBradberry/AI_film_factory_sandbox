import base64
import json
import os
import requests
from PIL import Image
from io import BytesIO


class LLMProvider:
    """Универсальный LLM-провайдер для Gemini и LM Studio.

    Поддерживает:
    - Генерацию текста (Gemini или LM Studio)
    - Анализ изображений / Vision (Gemini или LM Studio)
    - Reasoning в LM Studio (Qwen)

    Провайдер для каждого типа задачи выбирается из конфига:
        config["providers"]["text_generation"]  — "gemini" | "lm_studio"
        config["providers"]["vision_analysis"]  — "gemini" | "lm_studio"
        config["providers"]["use_reasoning"]    — bool
    """

    def __init__(self, config: dict):
        """
        Args:
            config: Словарь конфигурации с ключами:
                - gemini_api_key, gemini_model, gemini_vision_model
                - lm_studio_api_url, lm_studio_model
                - providers: { text_generation, vision_analysis, use_reasoning }
        """
        self.config = config

    # ── Утилиты ─────────────────────────────────────────────────────

    @staticmethod
    def _encode_image(image_path: str, max_size: int = 1024) -> tuple[str, str]:
        """Кодирует изображение в base64. Возвращает (base64_string, mime_type)."""
        img = Image.open(image_path)
        w, h = img.size
        if max(w, h) > max_size:
            ratio = max_size / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

        ext = os.path.splitext(image_path)[1].lower()
        fmt = "PNG" if ext == ".png" else "JPEG"
        mime = "image/png" if ext == ".png" else "image/jpeg"

        buf = BytesIO()
        img.save(buf, format=fmt, quality=85)
        return base64.b64encode(buf.getvalue()).decode("utf-8"), mime

    @staticmethod
    def _clean_markdown_block(text: str) -> str:
        """Убирает markdown-код-блоки из ответа LLM."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            text = "\n".join(lines).strip()
        return text

    @staticmethod
    def _strip_thinking_content(text: str) -> str:
        """Вырезает thinking/reasoning контент из ответа модели.

        Qwen3 модели иногда выводят thinking-process прямо в content:
        - "Here's a thinking process:..." до начала JSON
        - "<think>...</think>" теги
        - "**Analyze User Input:**..." перед JSON
        """
        if not text:
            return text

        # Убираем <think>...</think> блоки
        import re
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)

        # Ищем начало JSON массива [ или объекта {
        for marker in ['[', '{']:
            idx = text.find(marker)
            if idx != -1:
                candidate = text[idx:].strip()
                if candidate:
                    return candidate

        return text

    def _get_lm_studio_chat_url(self) -> str:
        """Собирает правильный URL для /v1/chat/completions LM Studio."""
        base = str(self.config.get("lm_studio_api_url", "http://127.0.0.1:1234/v1")).rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    # ── Gemini: текст ───────────────────────────────────────────────

    def _call_gemini_text(self, system_instruction: str, prompt: str) -> str | None:
        """Отправляет текстовый запрос в Gemini API."""
        model = str(self.config.get("gemini_model", "gemini-2.5-flash")).strip()
        api_key = str(self.config.get("gemini_api_key", "")).strip()
        if not api_key:
            print("[-] Gemini API key не указан в config.json")
            return None

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{
                "parts": [{"text": f"{system_instruction}\n\nUser Request: {prompt}"}]
            }],
            "generationConfig": {
                "response_mime_type": "application/json",
                "maxOutputTokens": 8064,
                "temperature": 0.7
            }
        }

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=120)
            res_json = response.json()
            if "candidates" not in res_json:
                print(f"[-] Ошибка Gemini API: {json.dumps(res_json, ensure_ascii=False)}")
                return None
            text = res_json["candidates"][0]["content"]["parts"][0]["text"]
            return text
        except Exception as e:
            print(f"[-] Исключение Gemini API: {e}")
            return None

    # ── Gemini: Vision ──────────────────────────────────────────────

    def _call_gemini_vision(self, image_path: str, system_instruction: str) -> str | None:
        """Отправляет изображение в Gemini Vision API."""
        model = str(self.config.get("gemini_vision_model") or self.config.get("gemini_model", "gemini-2.5-flash")).strip()
        api_key = str(self.config.get("gemini_api_key", "")).strip()
        if not api_key:
            print("[-] Gemini API key не указан в config.json")
            return None

        b64_image, mime = self._encode_image(image_path)

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{
                "parts": [
                    {"text": system_instruction},
                    {"inline_data": {"mime_type": mime, "data": b64_image}}
                ]
            }]
        }

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=60)
            res_json = response.json()
            if "candidates" not in res_json:
                print(f"[-] Ошибка Gemini Vision API: {json.dumps(res_json, ensure_ascii=False)}")
                return None
            text = res_json["candidates"][0]["content"]["parts"][0]["text"]
            return self._clean_markdown_block(text)
        except Exception as e:
            print(f"[-] Исключение Gemini Vision API: {e}")
            return None

    # ── LM Studio: текст ────────────────────────────────────────────

    def _call_lm_studio_text(self, system_instruction: str, prompt: str) -> str | None:
        """Отправляет текстовый запрос в LM Studio (с поддержкой reasoning).

        Если первый запрос с reasoning не помещается в контекст (finish_reason='length',
        content пуст), автоматически делает повторный запрос БЕЗ reasoning.
        """
        url = self._get_lm_studio_chat_url()
        model = str(self.config.get("lm_studio_model", "qwen3.6-35b-a3b")).strip()
        use_reasoning = self.config.get('providers', {}).get('use_reasoning', True)

        def _do_request(enable_reasoning: bool) -> tuple[str | None, str | None]:
            """Отправляет запрос. Возвращает (content, finish_reason)."""
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.7,
                # "max_tokens": 20480
            }
            if not enable_reasoning:
                payload["reasoning"] = False

            headers = {"Content-Type": "application/json"}
            print(f"[~] Запрос к LM Studio (модель: {model}, reasoning: {enable_reasoning})...")
            if enable_reasoning:
                print("[~] Модель использует глубокое рассуждение (Reasoning). Ожидание может занять пару минут...")

            try:
                response = requests.post(url, headers=headers, json=payload, timeout=None)
                res_json = response.json()

                if "choices" not in res_json:
                    print(f"[-] Неверный формат ответа LM Studio: {json.dumps(res_json, ensure_ascii=False)}")
                    return None, None

                finish_reason = str(res_json["choices"][0].get("finish_reason", "")).strip()
                msg = res_json["choices"][0]["message"]
                content = msg.get("content", "").strip()

                return content if content else None, finish_reason
            except Exception as e:
                print(f"[-] Ошибка при вызове LM Studio: {e}")
                return None, None

        # --- Первая попытка (с reasoning, если включён) ---
        content, finish_reason = _do_request(use_reasoning)

        if content:
            # Вырезаем thinking-контент если модель вывела его в content
            cleaned = self._strip_thinking_content(content)
            if cleaned:
                return cleaned
            return content

        # Если ответ пуст из-за нехватки токенов — пробуем без reasoning
        if use_reasoning and finish_reason == "length":
            print("[!] Reasoning съел все токены, ответ не сгенерирован. "
                  "Пробую повторный запрос БЕЗ reasoning...")
            content, finish_reason2 = _do_request(enable_reasoning=False)

            if content:
                print("[+] Повторный запрос без reasoning успешен.")
                cleaned = self._strip_thinking_content(content)
                return cleaned if cleaned else content

            if finish_reason2 == "length":
                print("[-] Даже без reasoning ответ не помещается в контекст модели. "
                      "Сократите входные данные или используйте модель с большим контекстом.")
            else:
                print(f"[-] Повторный запрос без reasoning не дал результата (finish_reason: {finish_reason2}).")
            return None

        # Другие причины пустого ответа
        if finish_reason == "length":
            print("[-] Модель не успела сгенерировать ответ (достигнут лимит токенов). "
                  "Попробуйте отключить reasoning в config.json или сократить входные данные.")
        elif finish_reason == "stop":
            print("[-] Модель вернула пустой ответ при finish_reason='stop'. "
                  "Возможно, модель не справилась с задачей.")
        else:
            print(f"[-] Модель вернула пустой ответ (finish_reason: {finish_reason})")
        return None

    # ── LM Studio: Vision ───────────────────────────────────────────

    def _call_lm_studio_vision(self, image_path: str, system_instruction: str) -> str | None:
        """Отправляет изображение в Vision-модель LM Studio (например, Qwen)."""
        url = self._get_lm_studio_chat_url()
        model = str(self.config.get("lm_studio_model", "qwen3.6-35b-a3b")).strip()

        # Проверка: доступен ли LM Studio
        try:
            health = requests.get(f"{self.config.get('lm_studio_api_url', 'http://127.0.0.1:1234/v1').rstrip('/v1')}/v1/models", timeout=5)
            if health.status_code != 200:
                print("[-] LM Studio не запущен или недоступен.")
                return None
            available = [m.get("id", "") for m in health.json().get("data", [])]
            if model not in available:
                print(f"[-] Модель {model} не найдена среди загруженных в LM Studio: {available}")
                return None
        except Exception as e:
            print(f"[-] LM Studio недоступен: {e}")
            return None

        # Кодируем изображение
        if not os.path.exists(image_path):
            print(f"[-] Файл изображения не найден: {image_path}")
            return None

        b64_image, mime = self._encode_image(image_path)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Analyze this image and provide the optimized prompt:"},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_image}"}}
                    ]
                }
            ],
            "temperature": 0.7,
            # "max_tokens": 20480
        }

        headers = {"Content-Type": "application/json"}
        print(f"[~] Отправка Vision-запроса в LM Studio (модель: {model})...")

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=600)
            if response.status_code != 200:
                print(f"[-] Ошибка Vision API LM Studio: {response.status_code} - {response.text}")
                return None

            msg = response.json()["choices"][0]["message"]
            content = msg.get("content", "").strip()
            if not content:
                # Для Vision не используем reasoning_content как ответ
                print("[-] Vision-модель вернула пустой content.")
                return None
            return self._clean_markdown_block(content)
        except Exception as e:
            print(f"[-] Ошибка Vision-запроса LM Studio: {e}")
            return None

    # ── Публичные методы ────────────────────────────────────────────

    def generate_text(self, system_instruction: str, prompt: str) -> str | None:
        """Генерирует текст, используя провайдер из config['providers']['text_generation'].

        Поддерживаемые режимы:
          - "gemini": только Gemini
          - "lm_studio": только LM Studio
          - "gemini_fallback": сначала Gemini, при ошибке — LM Studio
        """
        provider = self.config.get("providers", {}).get("text_generation", "gemini")
        use_fallback = provider == "gemini_fallback"

        if provider == "gemini" or use_fallback:
            print("[+] Используется Gemini API (текст)...")
            result = self._call_gemini_text(system_instruction, prompt)
            if result:
                return result
            if not use_fallback:
                print("[-] Gemini не ответил. Отключите Gemini в config.json или переключитесь на gemini_fallback.")
                return None
            print("[~] Gemini не ответил (ошибка/недоступен). Переключаюсь на LM Studio...")

        if provider == "lm_studio" or use_fallback:
            print("[+] Используется LM Studio (текст, reasoning)...")
            result = self._call_lm_studio_text(system_instruction, prompt)
            if result:
                return result

        if use_fallback:
            print("[-] Оба провайдера (Gemini и LM Studio) не дали результата.")

        return None

    def analyze_image(self, image_path: str, system_instruction: str) -> str | None:
        """Анализирует изображение, используя провайдер из config['providers']['vision_analysis']."""
        provider = self.config.get("providers", {}).get("vision_analysis", "lm_studio")

        if provider == "gemini":
            print("[+] Используется Gemini Vision API...")
            return self._call_gemini_vision(image_path, system_instruction)
        elif provider == "lm_studio":
            print("[+] Используется LM Studio Vision...")
            return self._call_lm_studio_vision(image_path, system_instruction)
        else:
            print(f"[-] Неизвестный провайдер '{provider}' для vision_analysis. Используется LM Studio.")
            return self._call_lm_studio_vision(image_path, system_instruction)