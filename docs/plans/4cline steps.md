
Я изучил спецификацию v2.0 и текущее состояние проекта. Вот полный план рефакторинга с разбивкой на фазы и конкретные задачи.

---

## Общий план работ: Storyboard UI Refactoring (6 фаз)

### Фаза 0 — Foundation (JSON Schema + API Skeleton)
**Цель:** Backend может отдавать v2 shots; фронтенд показывает статический HTML.

| # | Задача | Описание |
|---|--------|----------|
| 0.1 | Создать структуру `web_app/` | Директории: `api/`, `core/`, `static/css/`, `static/js/`, `templates/` |
| 0.2 | Реализовать upcast v1→v2 в `shot_serializer.py` | Добавить `_upcast_v1_to_v2()`, `schema_version`, `uuid`, `prompt`, `render_pipeline`, `references`, `state`+`status` dual field |
| 0.3 | Добавить секцию `"web"` в `config/config.json` | port, host, default_model, available_models, thumbnail_size, max_concurrent_tasks, idle_unload_seconds, comfy_timeout и т.д. |
| 0.4 | Создать `web_app/core/lock.py` | pipeline.lock: acquire/release/check, интеграция с CLI |
| 0.5 | Создать `web_app/core/config.py` | Загрузчик web-специфичных настроек из config.json |
| 0.6 | Создать `web_app/app.py` | FastAPI фабрика + lifespan (acquire_lock, start_worker, stop_worker, release_lock) |
| 0.7 | Создать `web_app/api/episodes.py` | `GET /api/episodes` — список эпизодов |
| 0.8 | Создать `web_app/api/shots.py` | `GET /api/shots/{episode}` — список шотов, `GET /api/shot/{episode}/{shot_id}` — детально |
| 0.9 | Создать `web_app/api/characters.py` | `GET /api/characters` — список персонажей из `database/characters/` |
| 0.10 | Создать `web_app/static/index.html` | Tailwind CDN + placeholder "Grid loading..." |
| 0.11 | Добавить `--app` флаг в `pipeline/server.py` | Импорт uvicorn + `web_app.app.app`, запуск сервера, проверка lock |

**Acceptance:** `python pipeline/server.py --app` стартует на :8080; `GET /api/shots/epizod_1` возвращает v2 JSON; v1 шоты апкастятся без ошибок; CLI блокируется при запущенном web.

---

### Фаза 1 — Grid View + Thumbnails
**Цель:** Визуальная storyboard сетка с реальными данными.

| # | Задача | Описание |
|---|--------|----------|
| 1.1 | Создать `web_app/static/js/api.js` | HTTP клиент для всех API эндпоинтов |
| 1.2 | Создать `web_app/static/js/grid.js` | Fetch `/api/shots/{episode}`, рендер грида, ленивая загрузка, hover overlay, бейджи статусов |
| 1.3 | Реализовать генерацию thumbnails | 320x180 на лету или через задачу; статический роутинг `/static/shots/{episode}/shot_{id}_thumb.jpg` |
| 1.4 | Добавить селектор эпизодов | Top bar с выпадающим списком эпизодов |
| 1.5 | Добавить фильтры | По state, character, location |
| 1.6 | Добавить кнопку "Scan for new entities" (stub) | Toast "Available in v1.1" |

---

### Фаза 2 — Detail View + Editing
**Цель:** Клик по шоту → редактирование промпта, персонажей, метаданных.

| # | Задача | Описание |
|---|--------|----------|
| 2.1 | Создать `web_app/static/js/detail.js` | Split-pane layout (60/40), загрузка полного JSON шота |
| 2.2 | Реализовать отображение изображения | Из `render_pipeline.stage_b_final.image_file` |
| 2.3 | Реализовать редактор промпта | Табы Generated / Edited / Active, textarea, Save → PATCH `/prompt` |
| 2.4 | Реализовать управление персонажами | Теги с крестиком, dropdown добавления, PATCH `/characters` |
| 2.5 | Реализовать редактор метаданных | shot_number, title, camera, lighting, location → PATCH `/metadata` |
| 2.6 | Реализовать селектор стиля | Из `prompts/styles/*.json`, PATCH `/style` |
| 2.7 | Реализовать кнопки Approve/Archive | PATCH `state=approved/archived` |
| 2.8 | Добавить PATCH эндпоинты в `web_app/api/shots.py` | `/prompt`, `/characters`, `/metadata`, `/style` |

---

### Фаза 3 — Async Actions + WebSocket
**Цель:** Rebuild/Regenerate/Recreate работают из UI с live progress.

| # | Задача | Описание |
|---|--------|----------|
| 3.1 | Создать `web_app/core/queue.py` | In-memory очередь + worker loop (+ asyncio lock) |
| 3.2 | Создать `web_app/core/events.py` | WebSocket broadcast manager (in-memory dict connected sockets) |
| 3.3 | Создать `web_app/api/websocket.py` | `/ws/progress` — subscribe на эпизод, receive progress/complete/error |
| 3.4 | Реализовать `POST /api/shot/{ep}/{id}/rebuild` | Валидация статуса, очередь, вызов `shot_manager.rebuild_prompt()` |
| 3.5 | Реализовать `POST .../regenerate` | Принимает model/style, очередь, вызов `shot_manager.regenerate_image()` с параметрами |
| 3.6 | Реализовать `POST .../recreate` | rebuild + regenerate |
| 3.7 | Создать `web_app/static/js/ws.js` | WebSocket клиент: reconnect, subscribe, progress bar, image refresh, button states |
| 3.8 | Модифицировать `shot_manager.py` | `rebuild_prompt()`, `regenerate_image()`, `recreate_shot()` — принимать model/style params, писать в v2 schema |
| 3.9 | Интеграция model_unloader | Очистка VRAM между задачами с разными моделями |
| 3.10 | Error handling | ComfyUI offline → WS error + toast; validation → 400 errors; concurrent edit → last-write-wins |

---

### Фаза 4 — Two-Stage Rendering (Schema Ready, UI Ready)
**Цель:** JSON поддерживает Stage A/B; UI показывает табы; backend пока single-stage.

| # | Задача | Описание |
|---|--------|----------|
| 4.1 | Добавить табы Stage A / Stage B в detail view | Если `stage_a_blocking.image_file` пуст → disabled |
| 4.2 | Если `stage_b_final.image_file` пуст → кнопка "Generate Final" | — |
| 4.3 | Backend worker пишет в `stage_b_final` (как и раньше) | `stage_a_blocking` остаётся pending |

---

### Фаза 5 — Polish + Configuration
**Цель:** Production-ready UX.

| # | Задача | Описание |
|---|--------|----------|
| 5.1 | Создать `web_app/static/css/app.css` | Кастомные стили поверх Tailwind |
| 5.2 | Темная/светлая тема | localStorage + toggle |
| 5.3 | Keyboard shortcuts | G, Enter, E, R, Ctrl+S, Esc |
| 5.4 | Toast-уведомления | Вместо alert |
| 5.5 | Drag-and-drop reordering | В гриде → PATCH batch shot_number |
| 5.6 | Bulk actions | Выбор нескольких шотов → regenerate queue |
| 5.7 | Image zoom (lightbox) | По клику на изображение |
| 5.8 | Обновить PROJECT_MATRIX.md | Новая структура |
| 5.9 | Обновить README.md | Инструкция `--app` |

---

### Фаза 6 — Entity Discoverer (v1.1 — отложено)
**Цель:** Кнопка "Scan for new entities" становится функциональной.
*Не входит в MVP. Заглушка сделана в Фазе 1.*

---

## Файлы для создания (18 новых)
```
web_app/app.py
web_app/api/episodes.py
web_app/api/shots.py
web_app/api/characters.py
web_app/api/websocket.py
web_app/core/config.py
web_app/core/queue.py
web_app/core/lock.py
web_app/core/events.py
web_app/static/index.html
web_app/static/css/app.css
web_app/static/js/app.js
web_app/static/js/grid.js
web_app/static/js/detail.js
web_app/static/js/ws.js
web_app/static/js/api.js
```

## Файлы для модификации (3 существующих)
```
pipeline/server.py           # + --app flag
pipeline/shot_serializer.py   # + upcast v1→v2 + schema_version
pipeline/shot_manager.py      # + model/style params в сигнатуры
config/config.json            # + "web" секция
```

---

Я готов начать выполнение. Уточните, с какой фазы начинаем (рекомендую последовательно с Фазы 0), и переключите режим на **ACT MODE**, чтобы я приступил к реализации.