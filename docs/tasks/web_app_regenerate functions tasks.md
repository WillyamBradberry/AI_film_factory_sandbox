
## 📋 Таск 1: VRAM Pre-flight (вынести в модуль)

**Файл:** `pipeline/vram_manager.py` (новый)

**Что сделать:**

- Скопировать логику pre-flight из `server.py` (освобождение VRAM перед LM Studio)
    
- Создать `preflight_vram()` и `postflight_cleanup()`
    
- Импортировать `model_unloader`
    

**Acceptance:**

- `from pipeline.vram_manager import preflight_vram` работает без ошибок
    
- `preflight_vram(config)` вызывает `model_unloader.unload_all()` и `gc.collect()`
    

---

## 📋 Таск 2: API Endpoint — Batch Run

**Файл:** `web_app/api/batch.py` (новый)

**Что сделать:**

- `POST /api/shots/{episode}/run-all`
    
- Загружает все shots эпизода через `load_all_shots`
    
- Фильтрует: только `status=complete` (или все, если force=true)
    
- Ставит в очередь одну задачу `"run_all"` с массивом shot_id
    

**Acceptance:**

- `POST /api/shots/ideas_test/run-all` → 200 OK, `{task_id, status: "queued", total: 12}`
    
- Не блокирует HTTP (сразу возвращает ответ, работа идёт в фоне)
    

---

## 📋 Таск 3: Batch Worker в Queue

**Файл:** `web_app/core/queue.py`

**Что сделать:**

- В `_process_task` добавить `elif action == "run_all":`
    
- Последовательно обрабатывать каждый shot из `task["params"]["shots"]`
    
- Перед каждым shot: `preflight_vram()`
    
- Для каждого: `rebuild_prompt()` (если нужно) → `regenerate_image()`
    
- После каждого: `events.broadcast()` с прогрессом
    

**Acceptance:**

- При `run_all` обрабатывает shots один за другим
    
- WebSocket шлёт `{"type": "shot_progress", "shot_id": "1", "percent": 50}` после каждого shot
    
- В конце шлёт `{"type": "batch_complete", "succeeded": 12, "failed": 0}`
    

---

## 📋 Таск 4: WebSocket Events для Batch

**Файлы:** `web_app/core/events.py` + `web_app/static/js/ws.js`

**Что сделать:**

- Добавить типы событий: `batch_start`, `shot_progress`, `shot_error`, `batch_complete`
    
- `ws.js` — обработчики этих событий (console.log + вызов callback)
    

**Acceptance:**

- `ws.js` получает `batch_start` → вызывает `onBatchStart(episode, total)`
    
- `ws.js` получает `shot_progress` → вызывает `onShotProgress(shot_id, percent)`
    
- `ws.js` получает `batch_complete` → вызывает `onBatchComplete(succeeded, failed)`
    

---

## 📋 Таск 5: Кнопка "Run All" в Grid View

**Файл:** `web_app/static/js/grid.js`

**Что сделать:**

- Добавить кнопку `▶ Run All` в filter bar (рядом с фильтрами)
    
- При клике: `POST /api/shots/{episode}/run-all`
    
- Показать подтверждение: "Запустить обработку 12 кадров?"
    
- После подтверждения — показать прогресс-бар (скрытый div)
    

**Acceptance:**

- Кнопка видна в Grid View
    
- Клик → запрос уходит, возвращает `{task_id, total: 12}`
    
- Показывается прогресс-бар с `0/12`
    

---

## 📋 Таск 6: Batch Progress UI

**Файл:** `web_app/static/js/grid.js` (или новый `batch_progress.js`)

**Что сделать:**

- Прогресс-бар: `div` с фиолетовой заливкой, процент от `current/total`
    
- Список shots: `div` с именами shots, статусом (⏳/✅/❌)
    
- Обновление по WebSocket событиям
    

**Acceptance:**

- При `batch_start` → показывает `Processing 12 shots...`
    
- При `shot_progress` → обновляет прогресс-бар и помечает shot ✅
    
- При `shot_error` → помечает shot ❌, показывает ошибку
    
- При `batch_complete` → скрывает прогресс-бар, показывает `Done: 12/12`
    

---

## 📋 Таск 7: Автозапуск ComfyUI в Batch

**Файл:** `web_app/core/queue.py` (или `pipeline/vram_manager.py`)

**Что сделать:**

- Перед первым shot в batch проверить `http://127.0.0.1:8188`
    
- Если недоступен — запустить `config.comfyui_launcher_path`
    
- Ждать 30 секунд, повторить проверку
    
- Если не запустился — `batch_error` и остановка
    

**Acceptance:**

- Если ComfyUI не запущен — batch пытается запустить автоматически
    
- После запуска — продолжает обработку
    
- Если запуск не удался — `batch_error` с сообщением "ComfyUI not found"