import json
import requests
from ai_provider import LLMProvider
from model_unloader import ModelUnloader


class DirectorAgent:
    def __init__(self, config):
        self.config = config
        self.llm = LLMProvider(config)
        self.unloader = ModelUnloader(None)  # будет инициализирован при вызове unload
        self.system_instruction = (
            "You are an expert AI Film Director and Storyboard Artist. Your job is to adapt a raw story/idea "
            "into a highly cinematic, beat-by-beat shot list for a comic/graphic novel or film storyboard.\n\n"
            "For each shot, you must generate:\n"
            "1. Shot ID (e.g., '001', '002').\n"
            "2. Cinematic Description (action, framing, camera angle, lighting, emotions).\n"
            "3. Reusable Midjourney/Flux prompt for a LINEART style. It must be in English, descriptive, "
            "starting with '(lineart style, comic book sketch)' and focus on anatomical correctness, specific gear, and character consistency.\n"
            "4. Main characters involved in the shot.\n"
            "5. Location name.\n\n"
            "CRITICAL: You must output ONLY a valid JSON array of objects. No prose, no conversation. "
            "Your output must start with [ and end with ]"
        )

    def analyze_draft_with_fallback(self, draft_text):
        print("[+] Разбор текста через LLMProvider...")
        result = self.llm.generate_text(self.system_instruction, draft_text)
        if not result:
            print("[-] Первичный провайдер вернул ошибку.")
            return None

        try:
            return json.loads(result)
        except json.JSONDecodeError as e:
            print(f"[-] Ошибка парсинга JSON из ответа LLM: {e}")
            print(f"    Ответ начинается с: {result[:200]}")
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
