import os
import json
import urllib.request
import urllib.parse
import websocket


class ComfyUIClient:
    def __init__(self, server_address="127.0.0.1:8188"):
        self.server_address = server_address
        self.client_id = "film_factory_pipeline"

    def build_sdxl_workflow(self, prompt_text, negative_prompt, model_name, width=1024, height=768, seed=42):
        """
        Исправленная и максимально совместимая структура графа для SDXL.
        Использует классические ключи 'ckpt_name' / 'checkpoint_name' и 'text'.
        """
        workflow = {
            "3": {
                "inputs": {
                    "ckpt_name": model_name  # Стандартное имя для CheckpointLoaderSimple
                },
                "class_type": "CheckpointLoaderSimple",
                "_meta": {"title": "Load Checkpoint"}
            },
            "4": {
                "inputs": {
                    "text": prompt_text,
                    "clip": ["3", 1]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {"title": "Positive Prompt"}
            },
            "5": {
                "inputs": {
                    "text": negative_prompt,
                    "clip": ["3", 1]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {"title": "Negative Prompt"}
            },
            "6": {
                "inputs": {
                    "width": width,
                    "height": height,
                    "batch_size": 1
                },
                "class_type": "EmptyLatentImage",
                "_meta": {"title": "Empty Latent Image"}
            },
            "7": {
                "inputs": {
                    "seed": seed,
                    "steps": 25,
                    "cfg": 7.0,
                    "sampler_name": "euler",  # Самый стабильный и дефолтный сэмплер
                    "scheduler": "normal",    # Самый дефолтный шедулер
                    "denoise": 1.0,
                    "model": ["3", 0],
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "latent_image": ["6", 0]
                },
                "class_type": "KSampler",
                "_meta": {"title": "KSampler"}
            },
            "8": {
                "inputs": {
                    "samples": ["7", 0],
                    "vae": ["3", 2]
                },
                "class_type": "VAEDecode",
                "_meta": {"title": "VAE Decode"}
            },
            "9": {
                "inputs": {
                    "filename_prefix": "film_factory_shot",
                    "images": ["8", 0]
                },
                "class_type": "SaveImage",
                "_meta": {"title": "Save Image"}
            }
        }
        return workflow

    def generate_image(self, prompt, shot_id, output_path, model_name="realvisxlV50_v50Bakedvae.safetensors"):
        """Отправляет граф в ComfyUI, ждет завершения по WebSocket и сохраняет файл"""

        # Наш базовый негатив для удержания стиля комикса/лайнарта
        negative = "photo, photorealistic, realism, 3d render, low quality, deformed mutated hands, blurry, color, colorful"

        # Модифицируем промпт под жесткий комиксный стиль, добавляя мутантский шарм
        full_positive = f"({prompt}), black and white comic book lineart style, clean ink contours, graphic novel style, high contrast, stylized sketch"

        import random
        seed = random.randint(1, 1000000000)

        # Собираем исправленный воркфлоу
        wf = self.build_sdxl_workflow(full_positive, negative, model_name, seed=seed)

        ws_url = f"ws://{self.server_address}/ws?clientId={self.client_id}"

        try:
            ws = websocket.WebSocket()
            ws.connect(ws_url)

            # Отправляем задачу в очередь (Prompt)
            p = {"prompt": wf, "client_id": self.client_id}
            data = json.dumps(p).encode('utf-8')
            req = urllib.request.Request(f"http://{self.server_address}/prompt", data=data, headers={'Content-Type': 'application/json'})

            try:
                with urllib.request.urlopen(req) as response:
                    resp_json = json.loads(response.read().decode('utf-8'))
                    prompt_id = resp_json['prompt_id']
            except urllib.error.HTTPError as http_e:
                print(f"[-] Ошибка API ComfyUI: {http_e.code} {http_e.reason}")
                print(f"Ответ сервера: {http_e.read().decode('utf-8')}")
                ws.close()
                return False

            print(f"[ComfyUI] Кадр {shot_id} успешно отправлен в очередь. Ждем генерацию...")

            # Слушаем WebSocket, пока ComfyUI не скажет, что наша задача выполнена
            while True:
                out = ws.recv()
                if isinstance(out, str):
                    message = json.loads(out)
                    if message['type'] == 'executing':
                        data = message['data']
                        if data['node'] is None and data['prompt_id'] == prompt_id:
                            break  # Генерация всего графа полностью завершена!
                else:
                    continue
            ws.close()

            # Теперь забираем готовую картинку из папки истории (history) ComfyUI
            with urllib.request.urlopen(f"http://{self.server_address}/history/{prompt_id}") as response:
                history = json.loads(response.read().decode('utf-8'))

            node_output = history[prompt_id]['outputs']['9']
            if 'images' in node_output:
                image_info = node_output['images'][0]
                filename = image_info['filename']
                subfolder = image_info['subfolder']
                folder_type = image_info['type']

                # Скачиваем сгенерированный файл напрямую из ComfyUI
                img_url = f"http://{self.server_address}/view?filename={filename}&subfolder={subfolder}&type={folder_type}"

                with urllib.request.urlopen(img_url) as img_response:
                    with open(output_path, "wb") as f:
                        f.write(img_response.read())
                print(f"[+] [Графика] Кадр {shot_id} успешно сохранен: {output_path}")
                return True

        except Exception as e:
            print(f"[-] Критическая ошибка в клиенте ComfyUI: {e}")
            return False

    def free_memory(self, unload_models: bool = True, free_memory: bool = True) -> bool:
        """Освобождает VRAM в ComfyUI (выгружает модели из памяти).

        Вызов: POST /free с параметрами:
            unload_models=True — выгружает все модели (чекпоинты, LoRA и т.д.)
            free_memory=True   — очищает кеш памяти

        Это эквивалент нажатия кнопки 'Free' в интерфейсе ComfyUI.
        """
        try:
            url = f"http://{self.server_address}/free"
            payload = {"unload_models": unload_models, "free_memory": free_memory}
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as response:
                if response.status == 200:
                    print("[ComfyUI] Память успешно очищена (модели выгружены, кеш сброшен).")
                    return True
                else:
                    print(f"[-] ComfyUI /free вернул код: {response.status}")
                    return False
        except Exception as e:
            print(f"[-] Ошибка при очистке памяти ComfyUI: {e}")
            return False