import requests
import json

print("[+] запуск теста.")


def normalize_api_url(base_url: str) -> str:
    base_url = base_url.rstrip("/")
    if "/chat/completions" in base_url:
        base_url = base_url.replace("/chat/completions", "")
    if "/v1" in base_url and "/api/v1" not in base_url:
        return base_url.replace("/v1", "/api/v1")
    if not base_url.endswith("/api/v1"):
        return f"{base_url}/api/v1"
    return base_url


def request_unload(unload_url: str, instance_id: str, headers: dict):
    payloads = [
        {"instance_id": instance_id},
        {"id": instance_id},
    ]

    for payload in payloads:
        response = requests.post(unload_url, headers=headers, json=payload, timeout=10)
        if response.status_code == 200:
            return response, payload
        if response.status_code in (400, 404):
            continue
        return response, payload

    alternative_url = f"{unload_url}/{instance_id}"
    try:
        response = requests.post(alternative_url, headers=headers, timeout=10)
        return response, {"url": alternative_url}
    except Exception:
        return None, None


def test_lm_studio_unload():
    api_url = normalize_api_url("http://127.0.0.1:1234/api/v1")

    print("[1] Запрос списка запущенных в VRAM моделей...")
    try:
        # Получаем данные о текущих загруженных инференсах
        response = requests.get(f"{api_url}/models", timeout=5)
        
        if response.status_code != 200:
            print(f"[-] Ошибка: Сервер вернул код {response.status_code}")
            print(f"Ответ сервера: {response.text}")
            return
            
        models_data = response.json()
        print(f"[+] Ответ сервера получен успешно.")
        
        # LM Studio возвращает модели в массиве 'models', загруженные инстансы — в 'loaded_instances'
        instances_to_unload = []
        models_list = models_data.get("models") or models_data.get("data") or []
        print(f" Найдено моделей в API: {len(models_list)}")
        for model in models_list:
            model_key = model.get("key") or model.get("id") or model.get("instance_id") or "unknown"
            loaded = model.get("loaded_instances") or []
            # Только если loaded_instances не пуст — модель реально загружена
            if loaded:
                for instance in loaded:
                    inst_id = instance.get("id") or instance.get("instance_id") or model_key
                    print(f" -> Найдена загруженная модель: {inst_id} (модель: {model_key})")
                    instances_to_unload.append(inst_id)
            else:
                # Fallback: если поле loaded_instances отсутствует, берём instance_id на верхнем уровне
                inst_id = model.get("instance_id") or model.get("id")
                if inst_id:
                    print(f" -> Найдена модель (fallback): {inst_id} (ктивные: {len(loaded)} инстансов)")
                    instances_to_unload.append(inst_id)

        if not instances_to_unload:
            print("[-] В ответе API нет загруженных инстансов.")
            
        if not instances_to_unload:
            print("[!] В VRAM не найдено активных моделей для выгрузки.")
            return

        # Этап 2: Выгрузка найденных моделей
        unload_url = f"{api_url}/models/unload"
        headers = {"Content-Type": "application/json"}


        print(f"\n[1] unload_url: {unload_url}...")
        
        for instance_id in instances_to_unload:
            print(f"\n[2] Отправка команды на выгрузку для: {instance_id}...")
            
            unload_res, payload = request_unload(unload_url, instance_id, headers)
            
            if unload_res is None:
                print(f"[-] Не удалось выполнить выгрузку для {instance_id} через ни один доступный endpoint.")
                continue

            if unload_res.status_code == 200:
                print(f"[УСПЕХ] Выгружено: {instance_id}. Payload: {json.dumps(payload, ensure_ascii=False)}")
                print(f"[+] Проверьте интерфейс LM Studio — модель должна исчезнуть из VRAM!")
            else:
                print(f"[-] Ошибка выгрузки. Код: {unload_res.status_code}")
                print(f"Ответ сервера: {unload_res.text}")
                print(f"Попытка payload: {json.dumps(payload, ensure_ascii=False)}")

    except Exception as e:
        print(f"[-] Критическая ошибка при работе с API: {e}")

if __name__ == "__main__":
    test_lm_studio_unload()