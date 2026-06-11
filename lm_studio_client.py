import requests
import json
import subprocess
import time
import os


class LMStudioClient:
    """Централизованный клиент для LM Studio API.
    
    Обеспечивает:
    - Проверку доступности сервера
    - Получение списка загруженных моделей
    - Автовыбор подходящей модели по ключевым словам
    - Выгрузку моделей из VRAM
    - Автозапуск LM Studio если сервер не запущен
    """

    def __init__(self, base_url="http://localhost:1234", launch_path=None):
        self.base_url = base_url.rstrip("/")
        self._api_url = self._normalize_api_url(base_url)
        self.launch_path = launch_path

    @staticmethod
    def _normalize_api_url(base_url: str) -> str:
        base_url = base_url.rstrip("/")
        if "/chat/completions" in base_url:
            base_url = base_url.replace("/chat/completions", "")
        if "/v1" in base_url and "/api/v1" not in base_url:
            return base_url.replace("/v1", "/api/v1")
        if not base_url.endswith("/api/v1"):
            return f"{base_url}/api/v1"
        return base_url

    # ── Health / Models ──────────────────────────────────────────

    def is_available(self, timeout: int = 5) -> bool:
        """Проверяет, доступен ли LM Studio."""
        try:
            resp = requests.get(f"{self._api_url}/models", timeout=timeout)
            return resp.status_code == 200
        except requests.ConnectionError:
            return False

    def get_available_models(self, timeout: int = 5) -> list[str]:
        """Возвращает список ID загруженных моделей (OpenAI-compatible /v1/models)."""
        try:
            resp = requests.get(f"{self._api_url}/models", timeout=timeout)
            if resp.status_code != 200:
                return []
            data = resp.json()
            return [m.get("id", "?") for m in data.get("data", [])]
        except Exception:
            return []

    def select_model(self, preferred_keywords: list[str] | None = None,
                     timeout: int = 5) -> str | None:
        """Возвращает ID подходящей модели или None.

        preferred_keywords — список подстрок для поиска (в порядке приоритета).
        Если ни одна не найдена, возвращает первую доступную.
        """
        if preferred_keywords is None:
            preferred_keywords = [
                "qwen3.6-35b-a3b", "qwen2.5-vl", "qwen-vl",
                "qwen3", "qwen2.5", "qwen", "internvl", "llava",
            ]
        available = self.get_available_models(timeout)
        if not available:
            return None

        for keyword in preferred_keywords:
            for model_id in available:
                if keyword.lower() in model_id.lower():
                    return model_id
        # Fallback — первая модель
        return available[0]

    # ── Unload ───────────────────────────────────────────────────

    def get_loaded_instances(self, timeout: int = 5) -> list[dict]:
        """Возвращает список загруженных инстансов (из расширенного API LM Studio).

        Каждый элемент содержит как минимум поле 'id'.
        """
        try:
            resp = requests.get(f"{self._api_url}/models", timeout=timeout)
            if resp.status_code != 200:
                return []
            models_data = resp.json()
        except Exception:
            return []

        instances: list[dict] = []
        models_list = models_data.get("models") or models_data.get("data") or []

        for model in models_list:
            model_key = model.get("key") or model.get("id") or model.get("instance_id") or "unknown"
            loaded = model.get("loaded_instances") or []
            if loaded:
                for inst in loaded:
                    inst_id = inst.get("id") or inst.get("instance_id") or model_key
                    instances.append({"id": inst_id, "model_key": model_key})
            else:
                inst_id = model.get("instance_id") or model.get("id")
                if inst_id:
                    instances.append({"id": inst_id, "model_key": model_key})

        return instances

    def _request_unload(self, unload_url: str, instance_id: str, headers: dict):
        """Отправляет команду выгрузки, пробуя разные форматы payload."""
        payloads = [
            {"instance_id": instance_id},
            {"id": instance_id},
        ]
        for payload in payloads:
            try:
                resp = requests.post(unload_url, headers=headers, json=payload, timeout=10)
                if resp.status_code == 200:
                    return resp, payload
                if resp.status_code in (400, 404):
                    continue
                return resp, payload
            except Exception:
                continue

        # Fallback: URL-based endpoint
        alternative_url = f"{unload_url}/{instance_id}"
        try:
            resp = requests.post(alternative_url, headers=headers, timeout=10)
            return resp, {"url": alternative_url}
        except Exception:
            return None, None

    def unload_all_models(self, timeout: int = 10) -> dict:
        """Выгружает все загруженные модели из VRAM.

        Возвращает dict с результатами:
        {
            "unloaded": [instance_id, ...],
            "failed": [(instance_id, error_msg), ...],
            "nothing_to_unload": bool
        }
        """
        instances = self.get_loaded_instances(timeout)
        result = {"unloaded": [], "failed": [], "nothing_to_unload": not instances}

        if not instances:
            return result

        unload_url = f"{self._api_url}/models/unload"
        headers = {"Content-Type": "application/json"}

        for inst in instances:
            inst_id = inst["id"]
            resp, payload = self._request_unload(unload_url, inst_id, headers)

            if resp is None:
                result["failed"].append((inst_id, "Не удалось выполнить выгрузку ни через один endpoint"))
                continue

            if resp.status_code == 200:
                result["unloaded"].append(inst_id)
            else:
                result["failed"].append((inst_id, f"HTTP {resp.status_code}: {resp.text}"))

        return result

    # ── Auto-start ───────────────────────────────────────────────

    def start_lm_studio(self, timeout: int = 30) -> bool:
        """Запускает LM Studio если путь задан и сервер недоступен."""
        if not self.launch_path:
            return False

        if self.is_available(timeout=3):
            return True

        path = os.path.expandvars(str(self.launch_path))
        if not os.path.isfile(path):
            print(f"[-] [LM Studio] Файл не найден: {path}")
            return False

        try:
            print(f"[LM Studio] Запускаю LM Studio: {path}")
            subprocess.Popen(
                [path],
                cwd=os.path.dirname(path),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
        except Exception as e:
            print(f"[-] [LM Studio] Ошибка при запуске: {e}")
            return False

        # Ждём пока сервер станет доступен
        start = time.time()
        while time.time() - start < timeout:
            if self.is_available(timeout=3):
                print("[LM Studio] Сервер доступен после автозапуска.")
                return True
            time.sleep(2)

        print(f"[-] [LM Studio] Сервер не стал доступен за {timeout} сек.")
        return False

    def ensure_available(self, timeout: int = 30) -> bool:
        """Проверяет доступность LM Studio; если недоступен — запускает.

        Returns:
            True если сервер доступен, False если не удалось запустить.
        """
        if self.is_available(timeout=5):
            return True

        if self.launch_path:
            print("[LM Studio] Сервер недоступен — пытаюсь автозапустить...")
            return self.start_lm_studio(timeout=timeout)

        print("[-] [LM Studio] Сервер недоступен и путь для автозапуска не задан.")
        return False