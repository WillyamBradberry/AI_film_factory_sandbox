import json
import requests
import re

class DirectorAgent:
    def __init__(self, config):
        self.config = config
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
        if self.config.get("gemini_api_key"):
            print("[+] Шаг 1: Пробуем разбор через Gemini API...")
            # result = self._call_gemini(draft_text)
            result = None  # Закомментировано для тестирования фоллбэка
            if result:
                return result
            print("[-] Gemini API вернул ошибку. Переключаемся на резервный план...")

        print("[+] Шаг 2: Запуск локального фолбэка через LM Studio...")
        return self._call_lm_studio(draft_text)

    
    def _call_gemini(self, prompt):
        model_name = str(self.config.get("gemini_model", "gemini-2.5-flash")).strip()
        api_key = str(self.config.get("gemini_api_key")).strip()
        
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{
                "parts": [{"text": f"{self.system_instruction}\n\nUser Request: {prompt}"}]
            }],
            "generationConfig": {
                "responseMimeType": "application/json"
            }
        }
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=45)
            res_json = response.json()
            
            if 'candidates' not in res_json:
                print(f"[-] Ошибка Gemini API. Ответ сервера: {json.dumps(res_json, ensure_ascii=False)}")
                return None
                
            text_response = res_json['candidates'][0]['content']['parts'][0]['text']
            return json.loads(text_response)
        except Exception as e:
            print(f"[-] Эксепшн при вызове Gemini API: {e}")
            return None

    def _call_lm_studio(self, prompt):
        base_url = str(self.config.get("lm_studio_api_url", "http://127.0.0.1:1234/v1")).strip()
        
        if not base_url.endswith("/chat/completions"):
            if base_url.endswith(":1234"):
                url = base_url + "/v1/chat/completions"
            elif base_url.endswith("/v1"):
                url = base_url + "/chat/completions"
            else:
                url = base_url + "/v1/chat/completions"
        else:
            url = base_url

        headers = {"Content-Type": "application/json"}
        payload = {
            "messages": [
                {"role": "system", "content": self.system_instruction},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3
        }
        
        print(f"[~] Локальный запрос отправлен на эндпоинт: {url}")
        print("[~] Модель использует глубокое рассуждение (Reasoning). Ожидание может занять пару минут, не отключайте...")
        
        try:
            # Внимание: timeout=None позволяет Python ждать ответа сколько угодно
            response = requests.post(url, headers=headers, json=payload, timeout=None)
            res_json = response.json()
            
            if 'choices' not in res_json:
                print(f"[-] Неверный формат ответа LM Studio: {json.dumps(res_json, ensure_ascii=False)}")
                return None
                
            content = res_json['choices'][0]['message']['content']
    
            return json.loads(content)
        except Exception as e:
            print(f"[-] Ошибка при вызове LM Studio: {e}")
            return None
        
    def unload_model(self):
        """
        Двухэтапная принудительная выгрузка модели из LM Studio:
        1. Получаем список загруженных моделей через GET /api/v1/models
        2. Выгружаем найденный instance_id через POST /api/v1/models/unload
        """
        # Базовый URL (обычно http://127.0.0.1:1234/v1)
        base_url = str(self.config.get("lm_studio_api_url", "http://127.0.0.1:1234/v1")).strip()
        
        # Пересобираем URL строго под корень API LM Studio
        # Нам нужен формат: http://127.0.0.1:1234/api/v1
        if "/chat/completions" in base_url:
            clean_base = base_url.replace("/chat/completions", "")
        else:
            clean_base = base_url.rstrip("/")
            
        if "/v1" in clean_base and not "/api/v1" in clean_base:
            api_url = clean_base.replace("/v1", "/api/v1")
        else:
            api_url = clean_base + "/api/v1"

        print("[~] Запрос списка активных моделей в LM Studio...")
        try:
            # Этап 1: Получаем список моделей
            # Эндпоинт: GET http://localhost:1234/api/v1/models
            models_response = requests.get(f"{api_url}/models", timeout=5)
            
            if models_response.status_code != 200:
                print(f"[!] Не удалось получить список моделей. Сервер ответил: {models_response.status_code}")
                return False
                
            models_data = models_response.json()
            
            # LM Studio возвращает модели в ключе 'models' (новый API)
            # или в 'data' (старый совместимый API)
            instances_to_unload = []
            models_list = models_data.get("models") or models_data.get("data") or []
            
            for model in models_list:
                model_key = model.get("key") or model.get("id") or model.get("instance_id") or "unknown"
                loaded = model.get("loaded_instances") or []
                if loaded:
                    # Только непустой список loaded_instances означает реальную загрузку
                    for instance in loaded:
                        inst_id = instance.get("id") or instance.get("instance_id") or model_key
                        if inst_id:
                            instances_to_unload.append(inst_id)
                else:
                    # Fallback для старого API: instance_id на верхнем уровне модели
                    inst_id = model.get("instance_id") or model.get("id")
                    if inst_id:
                        instances_to_unload.append(inst_id)
            
            if not instances_to_unload:
                print("[~] В VRAM не найдено активных моделей. Выгрузка не требуется.")
                return True
                
            # Этап 2: Выгружаем каждую найденную модель
            # Эндпоинт: POST http://localhost:1234/api/v1/models/unload
            unload_url = f"{api_url}/models/unload"
            headers = {"Content-Type": "application/json"}
            
            for instance_id in instances_to_unload:
                print(f"[~] Выгружаем модель с instance_id: {instance_id}...")
                payload = {"instance_id": instance_id}
                
                unload_response = requests.post(unload_url, headers=headers, json=payload, timeout=10)
                
                if unload_response.status_code == 200:
                    print(f"[+] Модель {instance_id} успешно выгружена из VRAM!")
                else:
                    print(f"[-] Ошибка выгрузки {instance_id}. Ответ: {unload_response.text}")
                    
            return True

        except Exception as e:
            print(f"[!] Ошибка при взаимодействии с API управления моделями: {e}")
            print("[!] Если VRAM не освободился, нажмите 'Eject' в интерфейсе LM Studio вручную.")
            return False