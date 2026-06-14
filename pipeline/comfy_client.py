import os
import sys
import time
import json
import subprocess
import urllib.request
import urllib.parse
import websocket
from typing import Optional


class ComfyUIClient:
    def __init__(self, server_address="127.0.0.1:8188", comfyui_path=None, auto_start=True, startup_timeout=60, launcher_path=None):
        self.server_address, self.scheme = self._normalize_server_address(server_address)
        self.client_id = "film_factory_pipeline"
        self.comfyui_path = comfyui_path
        self.launcher_path = launcher_path
        self.auto_start = auto_start
        self.startup_timeout = startup_timeout
        self._process = None

        # PromptBuilder для сборки финальных промптов (ленивая инициализация)
        self._prompt_builder = None
        self._base_dir = None

    def _ensure_prompt_builder(self, base_dir: str, config: Optional[dict] = None):
        """Ленивая инициализация PromptBuilder."""
        if self._prompt_builder is None and base_dir:
            try:
                from pipeline.prompt_builder import PromptBuilder
                self._base_dir = base_dir
                self._prompt_builder = PromptBuilder(base_dir, config)
                print("[+] PromptBuilder инициализирован")
            except ImportError as e:
                print(f"[-] Не удалось импортировать PromptBuilder: {e}")
                self._prompt_builder = None

    def build_prompt_from_shot(
        self,
        shot_data: dict,
        base_dir: str,
        config: Optional[dict] = None,
        style_key: Optional[str] = None,
        scene_type: Optional[str] = None,
    ) -> str:
        """Собирает финальный промпт из данных кадра через PromptBuilder.

        Args:
            shot_data: Данные кадра из DirectorAgent.
            base_dir: Базовая директория проекта.
            config: Конфигурация проекта.
            style_key: Ключ стиля (опционально).
            scene_type: Тип сцены (опционально).

        Returns:
            Готовый промпт для ComfyUI.
        """
        self._ensure_prompt_builder(base_dir, config)
        if self._prompt_builder:
            return self._prompt_builder.build_prompt(shot_data, style_key, scene_type)

        # Fallback: если PromptBuilder недоступен, используем старый метод
        return self._fallback_prompt_from_shot(shot_data)

    def get_negative_prompt(
        self,
        base_dir: str,
        config: Optional[dict] = None,
        style_key: Optional[str] = None,
    ) -> str:
        """Получает негативный промпт через PromptBuilder."""
        self._ensure_prompt_builder(base_dir, config)
        if self._prompt_builder:
            return self._prompt_builder.build_negative_prompt(style_key)
        return "photo, photorealistic, realism, 3d render, low quality, deformed mutated hands, blurry, color, colorful"

    def get_reference_images(
        self,
        characters: list[str],
        base_dir: str,
        config: Optional[dict] = None,
        max_images: int = 7,
    ) -> list[str]:
        """Получает референсные изображения персонажей.

        Args:
            characters: Список имён персонажей.
            base_dir: Базовая директория проекта.
            config: Конфигурация проекта.
            max_images: Максимальное количество изображений.

        Returns:
            Список путей к изображениям.
        """
        self._ensure_prompt_builder(base_dir, config)
        if self._prompt_builder:
            return self._prompt_builder.get_reference_images(characters, max_images)
        return []

    @staticmethod
    def _fallback_prompt_from_shot(shot_data: dict) -> str:
        """Fallback метод сборки промпта (если PromptBuilder недоступен)."""
        parts = []
        cinematic = shot_data.get("cinematic_description", "")
        if cinematic:
            parts.append(cinematic)
        rp = shot_data.get("reusable_prompt", "")
        if rp:
            parts.append(rp)
        return ". ".join(filter(None, parts))

    @staticmethod
    def _normalize_server_address(server_address: str) -> tuple[str, str]:
        server_address = str(server_address or "").strip().rstrip("/")
        if server_address.startswith("http://") or server_address.startswith("https://"):
            parsed = urllib.parse.urlparse(server_address)
            return parsed.netloc, parsed.scheme
        return server_address, "http"

    def _build_http_url(self, path: str) -> str:
        return f"{self.scheme}://{self.server_address}{path}"

    def _build_ws_url(self, path: str) -> str:
        ws_scheme = "wss" if self.scheme == "https" else "ws"
        return f"{ws_scheme}://{self.server_address}{path}"

    def _resolve_comfyui_command(self) -> list[str] | None:
        """Определяет команду для запуска ComfyUI.

        Приоритет:
        1. launcher_path (например run_nvidia_gpu.bat)
        2. comfyui_path (директория или файл)
        """
        # Приоритет 1: явно заданный launcher_path
        if self.launcher_path:
            launcher = os.path.expandvars(str(self.launcher_path))
            if os.path.isfile(launcher):
                return [launcher]
            print(f"[ComfyUI] launcher_path не найден: {launcher}")

        if not self.comfyui_path:
            return None

        path = os.path.expandvars(str(self.comfyui_path))
        if os.path.isdir(path):
            candidates = [
                os.path.join(path, "run_nvidia_gpu.bat"),
                os.path.join(path, "comfyui.exe"),
                os.path.join(path, "comfyui.bat"),
                os.path.join(path, "main.py"),
                os.path.join(path, "webui.py"),
                os.path.join(path, "launch.py"),
            ]
            for cand in candidates:
                if os.path.isfile(cand):
                    if cand.lower().endswith(".py"):
                        return [sys.executable, cand, "--api"]
                    return [cand, "--api"]
            return None

        if os.path.isfile(path):
            if path.lower().endswith(".py"):
                return [sys.executable, path, "--api"]
            return [path, "--api"]

        return None

    def _resolve_cwd(self) -> str | None:
        """Определяет рабочую директорию для запуска ComfyUI."""
        # Если задан launcher_path — cwd = его директория
        if self.launcher_path:
            launcher = os.path.expandvars(str(self.launcher_path))
            if os.path.isfile(launcher):
                return os.path.dirname(launcher)

        if not self.comfyui_path:
            return None
        path = os.path.expandvars(str(self.comfyui_path))
        if os.path.isfile(path):
            return os.path.dirname(path)
        if os.path.isdir(path):
            return path
        return None

    def start_comfyui(self, timeout: int | float = None) -> bool:
        if timeout is None:
            timeout = self.startup_timeout

        if self.is_available(timeout=10):
            print("[ComfyUI] Сервер уже запущен.")
            return True

        command = self._resolve_comfyui_command()
        if not command:
            print("[-] Нельзя запустить ComfyUI: путь не задан или не найден исполняемый файл.")
            return False

        cwd = self._resolve_cwd()

        try:
            print(f"[ComfyUI] Запускаю ComfyUI: {command}")
            self._process = subprocess.Popen(
                command,
                cwd=cwd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
        except Exception as e:
            print(f"[-] Ошибка при старте ComfyUI: {e}")
            return False

        print(f"[ComfyUI] Ожидаю запуск ComfyUI (таймаут {timeout} сек)...")
        start = time.time()
        while time.time() - start < timeout:
            if self.is_available(timeout=10):
                print("[ComfyUI] ComfyUI доступен после автозапуска.")
                return True
            time.sleep(2)

        print("[-] ComfyUI не стал доступен за отведенное время.")
        return False

    def build_flux2_workflow(self, prompt_text, negative_prompt, model_name, width=1024, height=768, seed=42, steps=6, cfg=1.0):
        """Строит граф для FLUX.2-Klein-9B-FP8.

        Основан на файле FLUX2 KLEIN 9B STORYBOARD.json.
        Промпт подаётся напрямую в CLIPTextEncode (нода 14).
        """
        workflow = {
            # UNETLoader — загрузка FLUX.2 модели
            "12": {
                "inputs": {
                    "unet_name": model_name,
                    "weight_dtype": "default"
                },
                "class_type": "UNETLoader",
                "_meta": {"title": "Load Diffusion Model"}
            },
            # CLIPLoader — загрузка Qwen2 CLIP
            "16": {
                "inputs": {
                    "clip_name": "qwen_3_8b_fp8mixed.safetensors",
                    "type": "flux2",
                    "device": "default"
                },
                "class_type": "CLIPLoader",
                "_meta": {"title": "Load CLIP"}
            },
            # VAELoader
            "13": {
                "inputs": {
                    "vae_name": "flux2-vae.safetensors"
                },
                "class_type": "VAELoader",
                "_meta": {"title": "Load VAE"}
            },
            # CLIPTextEncode — Negative Prompt
            "8": {
                "inputs": {
                    "text": negative_prompt,
                    "clip": ["16", 0]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {"title": "Negative Prompt"}
            },
            # CLIPTextEncode — Positive Prompt
            "14": {
                "inputs": {
                    "text": prompt_text,
                    "clip": ["16", 0]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {"title": "Positive Prompt"}
            },
            # EmptyFlux2LatentImage
            "7": {
                "inputs": {
                    "width": width,
                    "height": height,
                    "batch_size": 1
                },
                "class_type": "EmptyFlux2LatentImage",
                "_meta": {"title": "Empty Latent Image"}
            },
            # Flux2Scheduler — вычисляет sigmas
            "3": {
                "inputs": {
                    "steps": steps,
                    "width": width,
                    "height": height
                },
                "class_type": "Flux2Scheduler",
                "_meta": {"title": "Scheduler"}
            },
            # KSamplerSelect
            "15": {
                "inputs": {
                    "sampler_name": "euler"
                },
                "class_type": "KSamplerSelect",
                "_meta": {"title": "Sampler Select"}
            },
            # CFGGuider
            "4": {
                "inputs": {
                    "model": ["12", 0],
                    "positive": ["14", 0],
                    "negative": ["8", 0],
                    "cfg": cfg
                },
                "class_type": "CFGGuider",
                "_meta": {"title": "CFG Guider"}
            },
            # RandomNoise
            "25": {
                "inputs": {
                    "noise_seed": seed
                },
                "class_type": "RandomNoise",
                "_meta": {"title": "Random Noise"}
            },
            # SamplerCustomAdvanced
            "5": {
                "inputs": {
                    "noise": ["25", 0],
                    "guider": ["4", 0],
                    "sampler": ["15", 0],
                    "sigmas": ["3", 0],
                    "latent_image": ["7", 0]
                },
                "class_type": "SamplerCustomAdvanced",
                "_meta": {"title": "Sampler"}
            },
            # VAEDecode
            "6": {
                "inputs": {
                    "samples": ["5", 0],
                    "vae": ["13", 0]
                },
                "class_type": "VAEDecode",
                "_meta": {"title": "VAE Decode"}
            },
            # SaveImage (output node)
            "17": {
                "inputs": {
                    "filename_prefix": "ComfyUI",
                    "images": ["6", 0]
                },
                "class_type": "SaveImage",
                "_meta": {"title": "Save Image"}
            }
        }
        return workflow

    def generate_image(self, prompt, shot_id, output_path, model_name="flux-2-klein-9b-fp8.safetensors", style_block=None):
        """Отправляет FLUX2 граф в ComfyUI, ждет завершения по WebSocket и сохраняет файл.

        Args:
            prompt: Текст промпта для кадра
            shot_id: ID кадра
            output_path: Путь для сохранения PNG
            model_name: Имя модели UNET
            style_block: Блок визуального стиля из stylesheet.md (или None для дефолтного)
        """

        # FLUX2 не требует негативного промпта — используем пустую строку
        negative = ""

        # Стиль берётся ТОЛЬКО из stylesheet.md (загружается в server.py)
        if style_block:
            full_positive = f"({prompt})\n\n{style_block}"
        else:
            # Fallback: просто промпт без стиля
            full_positive = prompt

        import random
        seed = random.randint(1, 1000000000)

        wf = self.build_flux2_workflow(full_positive, negative, model_name, seed=seed)

        ws_url = self._build_ws_url(f"/ws?clientId={self.client_id}")

        try:
            ws = websocket.WebSocket()
            ws.connect(ws_url)

            # Отправляем задачу в очередь
            p = {"prompt": wf, "client_id": self.client_id}
            data = json.dumps(p).encode('utf-8')
            req = urllib.request.Request(self._build_http_url("/prompt"), data=data, headers={'Content-Type': 'application/json'})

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

            # Слушаем WebSocket, пока задача не выполнена
            while True:
                out = ws.recv()
                if isinstance(out, str):
                    message = json.loads(out)
                    if message['type'] == 'executing':
                        data = message['data']
                        if data['node'] is None and data['prompt_id'] == prompt_id:
                            break  # Генерация завершена!
                else:
                    continue
            ws.close()

            # Забираем готовую картинку из истории
            with urllib.request.urlopen(self._build_http_url(f"/history/{prompt_id}")) as response:
                history = json.loads(response.read().decode('utf-8'))

            node_output = history[prompt_id]['outputs']['17']
            if 'images' in node_output:
                image_info = node_output['images'][0]
                filename = image_info['filename']
                subfolder = image_info['subfolder']
                folder_type = image_info['type']

                img_url = self._build_http_url(f"/view?filename={filename}&subfolder={subfolder}&type={folder_type}")

                with urllib.request.urlopen(img_url) as img_response:
                    with open(output_path, "wb") as f:
                        f.write(img_response.read())
                print(f"[+] [Графика] Кадр {shot_id} успешно сохранен: {output_path}")
                return True

        except Exception as e:
            print(f"[-] Критическая ошибка в клиенте ComfyUI: {e}")
            return False

    def free_memory(self, unload_models: bool = True, free_memory: bool = True) -> bool:
        """Освобождает VRAM в ComfyUI (выгружает модели из памяти)."""
        try:
            url = self._build_http_url("/free")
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

    def is_available(self, timeout: int = 5) -> bool:
        """Проверяет доступность сервера ComfyUI."""
        try:
            url = self._build_http_url("/models")
            with urllib.request.urlopen(url, timeout=timeout) as response:
                return response.status == 200
        except Exception:
            return False

    def get_loaded_models(self, timeout: int = 5) -> list[dict]:
        """Возвращает список загруженных моделей."""
        try:
            url = self._build_http_url("/models")
            with urllib.request.urlopen(url, timeout=timeout) as response:
                if response.status != 200:
                    return []
                data = json.loads(response.read().decode("utf-8"))
                models = data.get("models") or data.get("data") or data.get("loaded_models")
                if isinstance(models, list):
                    return models
        except Exception:
            pass
        return []

    def is_any_model_loaded(self, timeout: int = 5) -> bool:
        """Проверяет, загружена ли хотя бы одна модель в ComfyUI."""
        return bool(self.get_loaded_models(timeout))

    def ensure_gpu_free(self, timeout: int = 30) -> bool:
        """Проверяет ComfyUI и выгружает модели, если они загружены.

        Если сервер недоступен — пытается автозапустить (если auto_start=True).
        
        Args:
            timeout: Таймаут для проверки доступности ComfyUI (по умолчанию 30 сек).
        """
        if not self.is_available(timeout):
            if self.auto_start and (self.comfyui_path or self.launcher_path):
                print("[ComfyUI] Сервер не найден — пытаюсь автозапустить ComfyUI...")
                if not self.start_comfyui():
                    print("[-] Не удалось запустить ComfyUI.")
                    return False
            else:
                print("[-] ComfyUI недоступен для проверки VRAM.")
                return False

        # Ждём, пока ComfyUI полностью загрузится (модели могут ещё загружаться)
        print("[ComfyUI] Проверяю статус VRAM...")
        loaded = self.get_loaded_models(timeout)
        if not loaded:
            print("[ComfyUI] VRAM свободна, модели не загружены.")
            return True

        print(f"[ComfyUI] Найдено загруженных моделей: {loaded}. Очищаю VRAM...")
        return self.free_memory()
