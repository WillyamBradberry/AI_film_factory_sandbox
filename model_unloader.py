from lm_studio_client import LMStudioClient


class ModelUnloader:
    """Утилита для выгрузки моделей из VRAM LM Studio.

    Инкапсулирует полный цикл: проверка доступности сервера,
    получение загруженных инстансов, выгрузка и логирование результата.

    Использование:
        unloader = ModelUnloader(lm_studio_client)
        result = unloader.free_vram()
    """

    def __init__(self, lm_studio_client: LMStudioClient):
        """
        Args:
            lm_studio_client: Инициализированный экземпляр LMStudioClient.
        """
        self.client = lm_studio_client

    def free_vram(self, timeout: int = 10) -> dict:
        """Выгружает все загруженные модели из VRAM с логированием.

        Args:
            timeout: Таймаут для HTTP-запросов (сек).

        Returns:
            dict с ключами:
                "success"          — bool, True если хотя бы что-то выгружено
                "unloaded"         — list[str] ID успешно выгруженных моделей
                "failed"           — list[(str, str)] пары (instance_id, ошибка)
                "nothing_to_unload" — bool, True если VRAM уже была свободна
                "server_down"      — bool, True если LM Studio недоступен
        """
        result: dict = {
            "success": False,
            "unloaded": [],
            "failed": [],
            "nothing_to_unload": False,
            "server_down": False,
        }

        # 1. Проверка доступности сервера
        if not self.client.is_available():
            print("[-] LM Studio не запущен или недоступен.")
            result["server_down"] = True
            return result

        # 2. Получение загруженных инстансов
        instances = self.client.get_loaded_instances(timeout)
        if not instances:
            print("[~] Модели не были загружены — VRAM уже свободна.")
            result["nothing_to_unload"] = True
            return result

        print(f"[~] Найдено моделей в VRAM: {[i['id'] for i in instances]}")
        print("[~] Выгрузка моделей из VRAM...")

        # 3. Выгрузка
        unload_result = self.client.unload_all_models(timeout)
        result["unloaded"] = unload_result.get("unloaded", [])
        result["failed"] = unload_result.get("failed", [])
        result["nothing_to_unload"] = unload_result.get("nothing_to_unload", False)

        # 4. Логирование результатов
        for inst_id in result["unloaded"]:
            print(f"[+] Выгружено из VRAM: {inst_id}")

        for inst_id, error in result["failed"]:
            print(f"[-] Ошибка выгрузки {inst_id}: {error}")

        if result["unloaded"]:
            result["success"] = True
            print(f"[+] Успешно выгружено моделей: {len(result['unloaded'])}")
        elif not result["nothing_to_unload"]:
            print("[!] Не удалось выгрузить ни одной модели.")
        else:
            print("[~] Выгружать было нечего.")

        return result