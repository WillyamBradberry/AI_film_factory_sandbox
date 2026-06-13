#!/usr/bin/env python3
"""Диагностический скрипт для поиска корректного метода выгрузки модели из LM Studio.

Пробует разные endpoint'ы и показывает, какие реально работают.
"""

import requests
import json
import time
import subprocess
import sys

BASE_URL = "http://127.0.0.1:1234"
API_URL = f"{BASE_URL}/v1"


def get_models() -> list[str]:
    """Возвращает список загруженных моделей."""
    try:
        resp = requests.get(f"{API_URL}/models", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            models = [m.get("id", "?") for m in data.get("data", [])]
            return models
        print(f"  GET /v1/models -> HTTP {resp.status_code}")
        return []
    except Exception as e:
        print(f"  GET /v1/models -> Exception: {e}")
        return []


def try_endpoint(method: str, url: str, payload=None, description: str = "") -> tuple[bool, int, str]:
    """Пробует endpoint и возвращает (успех, статус, тело_ответа)."""
    try:
        if method == "POST":
            resp = requests.post(url, json=payload or {}, headers={"Content-Type": "application/json"}, timeout=15)
        elif method == "DELETE":
            resp = requests.delete(url, timeout=15)
        elif method == "GET":
            resp = requests.get(url, timeout=15)
        else:
            return False, 0, f"Unknown method {method}"
        
        body = resp.text[:300]
        return resp.status_code == 200, resp.status_code, body
    except Exception as e:
        return False, 0, str(e)


def try_lms_cli() -> bool:
    """Пробует выгрузить через lms CLI."""
    try:
        result = subprocess.run(
            ["lms", "unload", "--all"],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0:
            print(f"  [lms unload --all] stdout: {result.stdout[:300]}")
            print(f"  [lms unload --all] stderr: {result.stderr[:300]}")
            return True
        else:
            print(f"  [lms unload --all] FAILED (code {result.returncode})")
            print(f"    stdout: {result.stdout[:200]}")
            print(f"    stderr: {result.stderr[:200]}")
            return False
    except FileNotFoundError:
        print("  [lms unload --all] lms CLI not found")
        return False
    except subprocess.TimeoutExpired:
        print("  [lms unload --all] Timed out")
        return False
    except Exception as e:
        print(f"  [lms unload --all] Exception: {e}")
        return False


def try_lms_server_stop() -> bool:
    """Пробует перезапустить сервер через lms CLI (выгружает все модели)."""
    try:
        result = subprocess.run(
            ["lms", "server", "stop"],
            capture_output=True, text=True, timeout=30
        )
        print(f"  [lms server stop] code={result.returncode}")
        print(f"    stdout: {result.stdout[:200]}")
        print(f"    stderr: {result.stderr[:200]}")
        if result.returncode == 0:
            print("  [lms server stop] OK, waiting 3s then start...")
            time.sleep(3)
            subprocess.run(["lms", "server", "start"], capture_output=True, timeout=30)
            print("  [lms server start] done, waiting 5s...")
            time.sleep(5)
            return True
        return False
    except Exception as e:
        print(f"  [lms server stop/start] Exception: {e}")
        return False


def main():
    print("=" * 70)
    print("DIAGNOSTIC: LM Studio Model Unload Test")
    print("=" * 70)

    # 1. Модели ДО выгрузки
    print("\n[1] Модели ДО выгрузки:")
    models_before = get_models()
    for m in models_before:
        print(f"    - {m}")
    if not models_before:
        print("    (пусто — нечего выгружать)")
        print("\n[!] Похоже модели уже не загружены. Загрузите модель в LM Studio и запустите скрипт снова.")
        return

    # 2. Пробуем разные методы
    print("\n[2] Пробуем методы выгрузки...")

    methods = [
        # (method, url, payload, description)
        ("POST", f"{API_URL}/models/unload", {"model": models_before[0]}, "POST /v1/models/unload with model"),
        ("POST", f"{API_URL}/models/unload", {"instance_id": models_before[0]}, "POST /v1/models/unload with instance_id"),
        ("POST", f"{API_URL}/models/unload", {"id": models_before[0]}, "POST /v1/models/unload with id"),
        ("POST", f"{API_URL}/models/unload", {"model": models_before[0], "action": "unload"}, "POST /v1/models/unload with model+action"),
        ("POST", f"{API_URL}/models/unload", {}, "POST /v1/models/unload empty"),
        ("DELETE", f"{API_URL}/models/{models_before[0]}", None, f"DELETE /v1/models/{models_before[0]}"),
        ("DELETE", f"{API_URL}/models/unload/{models_before[0]}", None, f"DELETE /v1/models/unload/{models_before[0]}"),
        ("POST", f"{API_URL}/model/unload", {"model": models_before[0]}, "POST /v1/model/unload (без s)"),
        ("POST", f"{API_URL}/models/unload", {"model": models_before[0], "keep_loaded": False}, "POST /v1/models/unload with keep_loaded=false"),
    ]

    for method, url, payload, desc in methods:
        ok, status, body = try_endpoint(method, url, payload, desc)
        status_str = f"HTTP {status}" if status else "EXCEPTION"
        print(f"\n  [{status_str}] {desc}")
        if body:
            print(f"    Response: {body[:200]}")

    # 3. Проверяем изменилось ли
    print("\n[3] Проверка после HTTP методов:")
    models_after_http = get_models()
    still_loaded = [m for m in models_before if m in models_after_http]
    unloaded = [m for m in models_before if m not in models_after_http]
    print(f"    Выгружено: {unloaded if unloaded else 'НИЧЕГО'}")
    print(f"    Осталось: {still_loaded if still_loaded else 'ничего'}")
    if not still_loaded:
        print("\n[+] HTTP методы сработали! Модели выгружены.")
        return

    # 4. Если не сработало — пробуем lms CLI
    print("\n[4] HTTP не сработал. Пробуем lms CLI...")
    print("\n  [4a] lms unload --all")
    try_lms_cli()
    time.sleep(3)

    models_after_lms = get_models()
    still_loaded2 = [m for m in models_before if m in models_after_lms]
    unloaded2 = [m for m in models_before if m not in models_after_lms]
    print(f"\n  После lms unload --all:")
    print(f"    Выгружено: {unloaded2 if unloaded2 else 'НИЧЕГО'}")
    print(f"    Осталось: {still_loaded2 if still_loaded2 else 'ничего'}")
    if not still_loaded2:
        print("\n[+] lms CLI сработал! Модели выгружены.")
        return

    # 5. Последний вариант: перезапуск сервера
    print("\n[5] CLI не сработал. Пробуем перезапуск сервера (lms server stop/start)...")
    print("    Это выгрузит все модели из VRAM.")
    try_lms_server_stop()
    time.sleep(3)

    models_after_restart = get_models()
    still_loaded3 = [m for m in models_before if m in models_after_restart]
    unloaded3 = [m for m in models_before if m not in models_after_restart]
    print(f"\n  После перезапуска сервера:")
    print(f"    Выгружено: {unloaded3 if unloaded3 else 'НИЧЕГО'}")
    print(f"    Осталось: {still_loaded3 if still_loaded3 else 'ничего'}")

    if not still_loaded3:
        print("\n[+] Перезапуск сервера сработал!")
    else:
        print("\n[-] НИ ОДИН метод не выгрузил модели. Возможно LM Studio не поддерживает выгрузку через API.")

    print("\n" + "=" * 70)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()