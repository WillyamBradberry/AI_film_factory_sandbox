"""Тест нового ModelUnloader (использует lms CLI вместо HTTP POST)."""

import sys

# Prefer `APP_DIR` from `conftest.py`. If not present (direct run), compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

from pipeline.lm_studio_client import LMStudioClient
from pipeline.model_unloader import ModelUnloader
import time

BASE_URL = "http://127.0.0.1:1234"
API_URL = f"{BASE_URL}/v1"

def get_models() -> list[str]:
    import requests
    try:
        resp = requests.get(f"{API_URL}/models", timeout=5)
        if resp.status_code == 200:
            return [m.get("id", "?") for m in resp.json().get("data", [])]
    except:
        pass
    return []

# Создаём клиент и unloader
lm = LMStudioClient(base_url=BASE_URL)
unloader = ModelUnloader(lm)

print("=" * 70)
print("TEST: ModelUnloader.free_vram() using lms CLI")
print("=" * 70)

print("\n[1] Модели ДО:")
before = get_models()
for m in before:
    print(f"    - {m}")

if not before:
    print("    (нет загруженных моделей — тест завершён)")
    exit(0)

print(f"\n[2] Вызываю ModelUnloader(lm_studio).free_vram()...")
result = unloader.free_vram(timeout=10)

print(f"\n[3] Результат:")
print(f"    success:          {result.get('success')}")
print(f"    unloaded:         {result.get('unloaded')}")
print(f"    failed:           {result.get('failed')}")
print(f"    nothing_to_unload: {result.get('nothing_to_unload')}")
print(f"    server_down:      {result.get('server_down')}")
print(f"    method:           {result.get('method')}")

time.sleep(2)

print(f"\n[4] Модели ПОСЛЕ:")
after = get_models()
for m in after:
    print(f"    - {m}")

if after:
    print(f"\n[-] НЕ ВЫГРУЖЕНО: {after}")
else:
    print(f"\n[+] Все модели выгружены успешно!")

print("\n" + "=" * 70)