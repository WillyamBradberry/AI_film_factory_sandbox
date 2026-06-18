# Cline Technical Specification: Storyboard UI Refactoring
**JSON-Centric Architecture, FastAPI, WebSocket Progress**

**Version:** 2.0-final  
**Date:** 2026-06-18  
**Scope:** Replace Markdown/Obsidian workflow with interactive web app (`--app` mode). Preserve existing CLI pipeline.

---

## 0. Executive Decisions (Non-Negotiable)

| Decision | Value | Rationale |
|----------|-------|-----------|
| **Shot ID** | `uuid` (immutable) + `shot_number` (mutable, user-reorderable) | UUID never changes; numbers may shift |
| **Prompt Model** | `prompt: { generated, edited, active }` where `active` ∈ `["generated", "edited"]` | Must know which prompt was used to create the image |
| **State Model** | `state` (lifecycle) + `status` (operation) — **dual field** | `state`: draft/ready/generated/approved/archived; `status`: complete/rebuild/regenerate/recreate |
| **Two-Stage Rendering** | JSON schema **includes** `render_pipeline` now (P0), but logic is single-stage (Flux2 → `stage_b_final`) until P4 | Prevents schema rewrite later; UI tabs work from day one |
| **Backend** | **FastAPI only** — no Flask | Native async + WebSocket required for 600s ComfyUI ops |
| **Migration** | **Upcast on read** in `shot_serializer.py` | v1 JSON auto-upgraded to v2 in memory; write back as v2 |
| **Web Location** | `web_app/` at project root | Isolated from `pipeline/`; clean separation |
| **CLI/UI Safety** | `pipeline.lock` file blocks concurrent CLI + UI | Prevents GPU/ComfyUI conflicts |
| **Progress** | **WebSocket only** (`/ws/progress`) — no polling | Proxies ComfyUI WS progress to frontend |
| **Entity Discoverer** | UI button exists (Phase 1), logic stubbed → Phase 6/v1.1 | Not MVP; shows toast "Available in v1.1" |

---

## 1. Data Architecture

### 1.1 JSON Schema v2.0 (Canonical Shot)

File: `storyboard/shots/{episode}/shot_{shot_id}.json`

```json
{
  "schema_version": "2.0",
  "uuid": "8b4e2c14-76df-4abc-99aa-e06914bb3d12",
  "shot_id": "001",
  "shot_number": 1,
  "scene_id": "scene_001",
  "episode_id": "epizod_1",
  "title": "Abandoned Garage - Ambush",

  "state": "ready",
  "status": "complete",

  "location": "Ruined Garage",
  "main_characters": ["komandante"],
  "enemies": ["hell-dog-white-death"],

  "cinematic_description": "Komandante aims rifle at charging hell-dog from behind cover.",
  "camera": "Above the waist shot",
  "lighting": "harsh daylight",

  "prompt": {
    "generated": "[Scene Action]: Komandante stands up from behind cover...\n[Character Definitions]: ...",
    "edited": "",
    "active": "generated"
  },

  "style": {
    "profile_id": "comic_black_white",
    "override_tags": ""
  },

  "render_pipeline": {
    "current_model": "flux2",
    "stage_a_blocking": {
      "image_file": "",
      "style_profile": "line_art_blocking",
      "status": "pending"
    },
    "stage_b_final": {
      "image_file": "shot_001_final.png",
      "style_profile": "comic_black_white",
      "status": "complete",
      "controlnet_weight": 0.75,
      "ip_adapter_enabled": false
    }
  },

  "references": {
    "character_refs": ["Komandante_face.png"],
    "location_refs": ["Garage_interior.png"],
    "composition_refs": []
  },

  "generated_image": "shot_001_final.png",
  "reference_images": ["Komandante.png"]
}
```

**Rules:**
- `schema_version` must be present on write.
- `generated_image` (legacy v1) kept for backward compatibility; canonical source is `render_pipeline.stage_b_final.image_file`.
- `prompt.active` determines which string is used for generation. If `edited` is empty, fallback to `generated` regardless of `active`.

### 1.2 State + Status Model

**`state` — Lifecycle (passive):**
```
draft → ready → generated → approved → archived
```
- `draft`: Created after Stage 1 analysis
- `ready`: Validated, all character links resolved
- `generated`: Image exists in `stage_b_final.image_file`
- `approved`: Editor clicked "Approve" in UI
- `archived`: Hidden from default grid view

**`status` — Operation (active):**
```
complete | rebuild | regenerate | recreate
```
- Triggered by UI buttons or CLI `--checkup`
- Cleared to `complete` after action finishes
- `rebuild` → regenerate prompt only (keep image)
- `regenerate` → regenerate image only (keep prompt)
- `recreate` → full rebuild (prompt + image)

### 1.3 Migration Strategy: Upcast v1 → v2

Modify `pipeline/shot_serializer.py`:

```python
def load_shot(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    # Detect v1 (no schema_version)
    if data.get("schema_version") != "2.0":
        data = _upcast_v1_to_v2(data)

    return data

def _upcast_v1_to_v2(v1: dict) -> dict:
    v2 = dict(v1)
    v2["schema_version"] = "2.0"
    v2["uuid"] = v1.get("uuid", str(uuid.uuid4()))
    v2["shot_number"] = v1.get("shot_number", int(v1.get("shot_id", "0")))
    v2["scene_id"] = v1.get("scene_id", "scene_001")
    v2["episode_id"] = v1.get("episode_id", _infer_episode_from_path())
    v2["state"] = "generated" if v1.get("generated_image") else "ready"
    v2["status"] = v1.get("status", "complete")

    # Prompt migration
    v2["prompt"] = {
        "generated": v1.get("final_prompt", ""),
        "edited": "",
        "active": "generated"
    }

    # Style migration
    v2["style"] = {
        "profile_id": v1.get("style_profile", "comic_black_white"),
        "override_tags": ""
    }

    # Render pipeline migration
    v2["render_pipeline"] = {
        "current_model": v1.get("model", "flux2"),
        "stage_a_blocking": {
            "image_file": "",
            "style_profile": "line_art_blocking",
            "status": "pending"
        },
        "stage_b_final": {
            "image_file": v1.get("generated_image", ""),
            "style_profile": v1.get("style_profile", "comic_black_white"),
            "status": "complete" if v1.get("generated_image") else "pending",
            "controlnet_weight": 0.75,
            "ip_adapter_enabled": false
        }
    }

    v2["references"] = {
        "character_refs": v1.get("reference_images", []),
        "location_refs": [],
        "composition_refs": []
    }

    return v2

def save_shot(path: Path, data: dict) -> None:
    data["schema_version"] = "2.0"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
```

**Acceptance:**
- All existing v1 shots load without error.
- First write via UI/CLI converts file to v2 permanently.
- `uuid` generated once, then frozen.

---

## 2. Backend Architecture

### 2.1 Tech Stack
- **FastAPI** (async, WebSocket native)
- **Uvicorn** (ASGI server)
- **Jinja2** (if needed for templates, but prefer static HTML)
- **python-multipart** (for future file uploads)
- **aiofiles** (async file ops)

### 2.2 New Project Structure

```
AI_Film_Factory_Sandbox/
├── web_app/                    # NEW — completely isolated
│   ├── app.py                  # FastAPI factory + lifespan
│   ├── api/                    # Route modules
│   │   ├── shots.py            # Shot CRUD + actions
│   │   ├── episodes.py         # Episode listing
│   │   ├── characters.py       # Character registry endpoint
│   │   └── websocket.py        # /ws/progress handler
│   ├── core/                   # Shared logic
│   │   ├── config.py           # Web-specific settings loader
│   │   ├── queue.py            # In-memory task queue + worker
│   │   ├── lock.py             # pipeline.lock management
│   │   └── events.py           # Event bus for WS broadcasting
│   ├── static/
│   │   ├── css/
│   │   ├── js/
│   │   └── images/
│   └── templates/
│       └── index.html          # Single-page app (or serve from static/)
│
├── pipeline/                   # EXISTING — untouched except:
│   ├── server.py               # ADD: --app flag
│   ├── shot_serializer.py     # MODIFY: upcast v1→v2
│   └── shot_manager.py         # MODIFY: accept model/style params
│
├── storyboard/shots/           # EXISTING — data source
├── config/config.json          # MODIFY: add "web" section
└── pipeline.lock               # RUNTIME — created by web app
```

### 2.3 FastAPI Application (`web_app/app.py`)

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from web_app.core.lock import acquire_lock, release_lock
from web_app.core.queue import start_worker, stop_worker
from web_app.api import shots, episodes, characters, websocket

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    acquire_lock()
    await start_worker()
    yield
    # Shutdown
    await stop_worker()
    release_lock()

app = FastAPI(title="AI Film Factory Storyboard", lifespan=lifespan)

# Mount static first (catches /, /static/*)
app.mount("/static", StaticFiles(directory="web_app/static"), name="static")

# API routes
app.include_router(episodes.router, prefix="/api")
app.include_router(shots.router, prefix="/api")
app.include_router(characters.router, prefix="/api")
app.include_router(websocket.router, prefix="/ws")

# Fallback: serve index.html for all non-API routes (SPA mode)
@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    from fastapi.responses import FileResponse
    return FileResponse("web_app/static/index.html")
```

### 2.4 API Endpoints

**Episodes:**
```
GET /api/episodes
→ [{ "episode_id": "epizod_1", "title": "Episode 1", "shot_count": 42 }]
```

**Shots (Grid):**
```
GET /api/shots/{episode}
→ [
  {
    "uuid": "...",
    "shot_id": "001",
    "shot_number": 1,
    "title": "...",
    "state": "generated",
    "status": "complete",
    "thumbnail_url": "/static/shots/epizod_1/shot_001_thumb.jpg",
    "characters": ["komandante"],
    "location": "Ruined Garage",
    "style": "comic_black_white"
  }
]
```

**Shot Detail:**
```
GET /api/shot/{episode}/{shot_id}
→ Full v2.0 JSON
```

**Partial Updates (PATCH):**
```
PATCH /api/shot/{episode}/{shot_id}/prompt
Body: { "edited": "new prompt text", "active": "edited" }
→ Returns updated shot JSON

PATCH /api/shot/{episode}/{shot_id}/characters
Body: { "main_characters": ["komandante", "doctor"], "enemies": ["hell-dog"] }
→ Validates against character_registry, returns updated shot

PATCH /api/shot/{episode}/{shot_id}/metadata
Body: { "shot_number": 5, "title": "New Title", "camera": "Close-up" }
→ Reordering allowed; updates JSON immediately

PATCH /api/shot/{episode}/{shot_id}/style
Body: { "profile_id": "noir", "override_tags": "extra dark" }
→ Updates style block; does NOT trigger regeneration
```

**Actions (POST — async, return task_id):**
```
POST /api/shot/{episode}/{shot_id}/rebuild
→ { "task_id": "task_abc", "status": "queued" }

POST /api/shot/{episode}/{shot_id}/regenerate
Body: { "model": "flux2", "style": "comic_black_white", "force": false }
→ { "task_id": "task_xyz", "status": "queued" }

POST /api/shot/{episode}/{shot_id}/recreate
Body: { "model": "flux2", "style": "comic_black_white" }
→ { "task_id": "task_def", "status": "queued" }
```

**Action Rules:**
- All actions set `shot.status` to corresponding value before queueing.
- Worker processes one shot at a time per episode (configurable).
- After rebuild: `status` → `regenerate` (image needs regen with new prompt).
- After regenerate/recreate: `status` → `complete`.
- If `shot.status` is already non-`complete` and `force=false`, reject with 409 Conflict.

### 2.5 WebSocket Progress (`/ws/progress`)

**Protocol:** Vanilla WebSocket (no Socket.IO needed).

**Client → Server:** (optional heartbeat)
```json
{ "type": "subscribe", "episode": "epizod_1", "shot_id": "001" }
```

**Server → Client:**
```json
{ "type": "progress", "shot_id": "001", "stage": "stage_b_final", "percent": 45, "message": "Sampling..." }
{ "type": "complete", "shot_id": "001", "stage": "stage_b_final", "image_url": "/static/shots/epizod_1/shot_001_final.png?ts=123456" }
{ "type": "error", "shot_id": "001", "message": "ComfyUI timeout after 600s" }
{ "type": "status_change", "shot_id": "001", "status": "complete" }
```

**Implementation:**
- `web_app/core/events.py` — simple in-memory dict of connected websockets.
- Worker calls `events.broadcast(shot_id, payload)` after each ComfyUI WS message.
- Frontend subscribes to episode-level channel; receives all shot updates for that episode.

### 2.6 Async Task Queue (`web_app/core/queue.py`)

```python
import asyncio
from collections import deque
from typing import Callable

task_queue: deque[dict] = deque()
worker_task: asyncio.Task | None = None
lock = asyncio.Lock()

async def start_worker():
    global worker_task
    worker_task = asyncio.create_task(_worker_loop())

async def stop_worker():
    if worker_task:
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass

async def _worker_loop():
    while True:
        if task_queue:
            task = task_queue.popleft()
            await _process_task(task)
        else:
            await asyncio.sleep(0.5)

async def _process_task(task: dict):
    shot = task["shot"]
    action = task["action"]  # rebuild | regenerate | recreate
    params = task.get("params", {})

    # Lock shot during processing
    async with lock:
        # Call existing pipeline functions
        if action == "rebuild":
            result = await asyncio.to_thread(shot_manager.rebuild_prompt, shot)
        elif action == "regenerate":
            result = await asyncio.to_thread(
                shot_manager.regenerate_image, shot, 
                model=params.get("model"), 
                style=params.get("style")
            )
        elif action == "recreate":
            result = await asyncio.to_thread(
                shot_manager.recreate_shot, shot,
                model=params.get("model"),
                style=params.get("style")
            )

        # Save JSON
        shot_serializer.save_shot(task["path"], shot)

        # Broadcast completion
        await events.broadcast(shot["shot_id"], {
            "type": "complete" if result else "error",
            "shot_id": shot["shot_id"],
            "image_url": f"/static/shots/{task['episode']}/{shot['render_pipeline']['stage_b_final']['image_file']}"
        })
```

**VRAM Management:**
- Between tasks, call `model_unloader.unload()` if next task uses different model.
- If queue empty for >60s, call `model_unloader.unload_all()`.

### 2.7 Lock File (`web_app/core/lock.py`)

```python
import os
from pathlib import Path

LOCK_FILE = Path("pipeline.lock")

def acquire_lock():
    if LOCK_FILE.exists():
        pid = LOCK_FILE.read_text().strip()
        if _process_alive(pid):
            raise RuntimeError(f"Web app already running (PID {pid}). Stop it to use CLI.")
    LOCK_FILE.write_text(str(os.getpid()))

def release_lock():
    if LOCK_FILE.exists() and LOCK_FILE.read_text().strip() == str(os.getpid()):
        LOCK_FILE.unlink()

def _process_alive(pid: str) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False
```

**CLI Integration (`pipeline/server.py`):**
```python
def _check_lock():
    lock = Path("pipeline.lock")
    if lock.exists():
        print("[Error] Web app is running. Use the UI or stop the server to use CLI commands.")
        sys.exit(1)

# Call _check_lock() at the top of main() before any CLI action
```

### 2.8 Integration with Existing Pipeline

**Modified Files (minimal touch):**

1. **`pipeline/server.py`** — Add `--app` flag:
```python
if args.app:
    import uvicorn
    from web_app.app import app
    # Open browser in --app mode
    uvicorn.run(app, host="0.0.0.0", port=config["web"]["port"])
else:
    # existing CLI logic
```

2. **`pipeline/shot_serializer.py`** — Add `upcast_v1_to_v2()` and `schema_version` handling.

3. **`pipeline/shot_manager.py`** — Extend signatures:
```python
def rebuild_prompt(shot: dict) -> bool:
    # Existing logic, but writes to shot["prompt"]["generated"] 
    # and sets active="generated"
    ...

def regenerate_image(shot: dict, model: str = None, style: str = None) -> bool:
    # Use model/style if provided, else fall back to shot["render_pipeline"]["current_model"]
    # Call comfy_client with 600s timeout + retry
    # On success: update stage_b_final.image_file, status="complete"
    ...

def recreate_shot(shot: dict, model: str = None, style: str = None) -> bool:
    return rebuild_prompt(shot) and regenerate_image(shot, model, style)
```

**Unchanged:** `prompt_builder.py`, `prompt_validator.py`, `prompt_adapter.py`, `character_registry.py`, `comfy_client.py`, `canvas_layout.py` — all reused as-is.

---

## 3. Frontend Architecture

### 3.1 Tech Stack
- **Single HTML file** (`web_app/static/index.html`) — no build step
- **Tailwind CSS** via CDN (`https://cdn.tailwindcss.com`)
- **Vanilla JS** (ES6 modules, no frameworks)
- **Font:** Inter or system-ui
- **Icons:** Heroicons (SVG inline) or Lucide via CDN

**Launch:** `python pipeline/server.py --app` → opens `chrome.exe --app=http://localhost:8080` in 1280x720 window.

### 3.2 Grid View

**Layout:** CSS Grid, responsive.
- Default: 4 columns @ 1280px
- Gap: 16px
- Card aspect-ratio: 16:9 (thumbnail) + 48px info bar

**Card Component:**
```html
<div class="shot-card group relative rounded-lg overflow-hidden bg-gray-800 hover:ring-2 hover:ring-blue-500 cursor-pointer" data-uuid="...">
  <img src="/static/shots/epizod_1/shot_001_thumb.jpg" class="w-full h-auto object-cover" loading="lazy">

  <!-- Status badge -->
  <div class="absolute top-2 right-2 px-2 py-1 text-xs rounded bg-green-600 text-white" data-status="complete">✓</div>
  <div class="absolute top-2 right-2 px-2 py-1 text-xs rounded bg-yellow-600 text-white hidden" data-status="rebuild">🔧</div>

  <!-- Info bar -->
  <div class="p-2">
    <div class="text-sm font-bold text-white">Shot 12</div>
    <div class="text-xs text-gray-400 truncate">Warehouse Entrance</div>
  </div>

  <!-- Hover overlay -->
  <div class="absolute inset-0 bg-black/80 opacity-0 group-hover:opacity-100 transition-opacity p-4 flex flex-col justify-center">
    <div class="text-xs text-gray-300 mb-1">Characters:</div>
    <div class="flex flex-wrap gap-1 mb-2">
      <span class="px-2 py-0.5 rounded bg-blue-900 text-blue-200 text-xs">#Komandante</span>
    </div>
    <div class="text-xs text-gray-300">Location: Ruined Garage</div>
    <div class="text-xs text-gray-300">Style: Comic BW</div>
    <div class="text-xs text-gray-300">Model: Flux2</div>
  </div>
</div>
```

**Features:**
- Lazy loading thumbnails (`loading="lazy"` + IntersectionObserver for high-res)
- Drag-and-drop reordering (updates `shot_number` via PATCH, not UUID)
- Filter by: state, character, location
- Sort by: shot_number, title, status
- "Scan for new entities" button (stub → toast notification)

### 3.3 Detail View (Split-Pane)

**Layout:**
```
+--------------------------------------+
|  [← Back]  Shot 12 — Warehouse       |
+--------------------------------------+
|                                      |
|              IMAGE                   |  |  Prompt Editor
|         (toggle A/B)                 |  |  -----------
|                                      |  |  [textarea]
|   [Stage A: Blocking] [Stage B: Final]|  |  [Copy] [Save]
|                                      |  |
|                                      |  |  Characters
|                                      |  |  -----------
|                                      |  |  [#John] [×]
|                                      |  |  [+ Add ▼]
|                                      |  |
|                                      |  |  Model & Style
|                                      |  |  -----------
|                                      |  |  (o) Flux2  ( ) SDXL
|                                      |  |  [Style ▼]
|                                      |  |
|                                      |  |  Actions
|                                      |  |  -----------
|                                      |  |  [Rebuild] [Regenerate] [Recreate]
|                                      |  |  [Approve] [Archive]
+--------------------------------------+  +---------------+
```

**Image Toggle:**
- If `stage_a_blocking.image_file` exists → show "Stage A" tab
- If `stage_b_final.image_file` exists → show "Stage B" tab (default)
- If only one exists → auto-select, hide tabs
- Click image → zoom modal (lightbox)

### 3.4 Prompt Editor

```html
<div class="prompt-editor">
  <div class="flex gap-2 mb-2">
    <button class="tab active" data-tab="generated">Generated</button>
    <button class="tab" data-tab="edited">Edited</button>
    <button class="tab" data-tab="active">Active: <span id="active-label">generated</span></button>
  </div>
  <textarea id="prompt-textarea" class="w-full h-64 bg-gray-900 text-gray-200 font-mono text-sm p-3 rounded border border-gray-700 focus:border-blue-500" data-field="generated"></textarea>
  <div class="flex gap-2 mt-2">
    <button id="btn-copy" class="px-3 py-1 bg-gray-700 rounded text-sm">Copy</button>
    <button id="btn-save-prompt" class="px-3 py-1 bg-blue-600 rounded text-sm">Save</button>
    <button id="btn-set-active" class="px-3 py-1 bg-green-600 rounded text-sm">Set as Active</button>
  </div>
</div>
```

**Behavior:**
- Switching tabs loads `prompt.generated` or `prompt.edited` into textarea.
- "Save" calls `PATCH /api/shot/{ep}/{id}/prompt` with current field.
- "Set as Active" updates `prompt.active` to current tab.
- Validation feedback: if `prompt_validator` returns warnings, show yellow banner.

### 3.5 Character Management

```html
<div class="character-tags flex flex-wrap gap-2">
  <span class="tag flex items-center gap-1 px-2 py-1 rounded bg-blue-900 text-blue-200 text-sm">
    Komandante
    <button class="remove-char text-blue-400 hover:text-white">×</button>
  </span>
</div>
<select id="char-dropdown" class="mt-2 bg-gray-800 text-white rounded px-2 py-1 text-sm">
  <option value="">+ Add character...</option>
</select>
```

**Flow:**
1. Load characters from `GET /api/characters` → populate dropdown
2. Click "×" → PATCH `/characters` with updated list
3. Select from dropdown → PATCH with appended list
4. Validate: `character_registry.resolve()` ensures canonical IDs + aliases

### 3.6 Model & Style Selection

**Model:**
```html
<div class="radio-group flex gap-4">
  <label class="flex items-center gap-2 cursor-pointer">
    <input type="radio" name="model" value="flux2" checked class="accent-blue-500">
    <span class="text-sm text-gray-300">Flux2</span>
  </label>
  <label class="flex items-center gap-2 cursor-pointer">
    <input type="radio" name="model" value="sdxl" class="accent-blue-500">
    <span class="text-sm text-gray-300">SDXL</span>
  </label>
</div>
```
- Values loaded from `config.json["web"]["available_models"]`
- Default from `config.json["web"]["default_model"]`

**Style:**
```html
<select id="style-select" class="w-full bg-gray-800 text-white rounded px-2 py-1 text-sm">
  <option value="comic_black_white">Comic Black & White</option>
  <option value="storyboard_bw">Storyboard BW</option>
  <option value="cinematic_noir">Cinematic Noir</option>
  <option value="line_art">Line Art</option>
  <option value="photorealistic">Photorealistic</option>
  <option value="anime">Anime</option>
</select>
```
- Values loaded from `prompts/styles/` directory scan
- User-defined styles: any `.json` in `prompts/styles/` appears in dropdown

### 3.7 Action Buttons

| Button | Color | Action | Immediate Effect |
|--------|-------|--------|------------------|
| **Rebuild** | Yellow | POST `/rebuild` | Status badge → 🔧, queue task |
| **Regenerate** | Blue | POST `/regenerate` | Status badge → 🎨, queue task |
| **Recreate** | Red | POST `/recreate` | Status badge → 🔄, queue task |
| **Approve** | Green | PATCH `state=approved` | Badge → ✅, card border green |
| **Archive** | Gray | PATCH `state=archived` | Card hidden from default grid |

**Progress:**
- When task queued → button disabled, spinner appears
- WebSocket updates progress bar on card + detail view
- On complete → image refreshes with `?ts={timestamp}` cache-buster, button enabled

### 3.8 WebSocket Client

```javascript
// ws.js
class ProgressSocket {
  constructor() {
    this.ws = new WebSocket(`ws://${location.host}/ws/progress`);
    this.ws.onmessage = (e) => this.handle(JSON.parse(e.data));
  }

  handle(msg) {
    if (msg.type === 'progress') {
      updateProgressBar(msg.shot_id, msg.percent);
    } else if (msg.type === 'complete') {
      refreshImage(msg.shot_id, msg.image_url);
      updateStatusBadge(msg.shot_id, 'complete');
      enableButtons(msg.shot_id);
    } else if (msg.type === 'error') {
      showToast(msg.message, 'error');
      enableButtons(msg.shot_id);
    }
  }
}
```

---

## 4. Implementation Roadmap (Phases for Cline)

### Phase 0: Foundation (JSON Schema + API Skeleton)
**Goal:** Backend can serve v2 shots; frontend shows static HTML.

**Tasks:**
1. Create `web_app/` directory structure.
2. Implement `shot_serializer.py` upcast (v1→v2) + `schema_version`.
3. Create `config.json["web"]` section with defaults.
4. Build `web_app/app.py` (FastAPI) + static file serving + SPA fallback.
5. Implement `web_app/core/lock.py` (pipeline.lock).
6. Add `--app` flag to `pipeline/server.py` with uvicorn launch.
7. Create `web_app/static/index.html` with Tailwind CDN — placeholder "Grid loading...".
8. Implement `GET /api/episodes` and `GET /api/shots/{episode}` (read-only, no images yet).

**Acceptance:**
- `python pipeline/server.py --app` starts server on port 8080.
- `pipeline.lock` created; CLI `--checkup` blocked with clear message.
- `GET /api/shots/epizod_1` returns all shots with v2 schema.
- Existing v1 shots load without error (upcast works).

---

### Phase 1: Grid View + Thumbnails
**Goal:** Visual storyboard grid with real data.

**Tasks:**
1. Generate/serve thumbnails: if `shot_001.jpg` exists but no `_thumb.jpg`, create 320x180 thumbnail on first request (or pre-generate).
2. Implement `web_app/static/js/grid.js`:
   - Fetch `/api/shots/{episode}`
   - Render responsive CSS grid
   - Lazy loading images
   - Hover overlay with characters/location/style/model
   - Status badges (complete ✅, rebuild 🔧, regenerate 🎨, recreate 🔄)
3. Add episode selector dropdown (top bar).
4. Add filter bar: by state, character, location.
5. Add "Scan for new entities" button (stub → `alert("Available in v1.1")`).
6. Keyboard shortcut: `Esc` closes any modal.

**Acceptance:**
- All shots from episode visible as cards.
- Hover shows correct metadata from JSON.
- Status badges reflect `shot.status`.
- Thumbnails load lazily; grid scrolls smoothly with 50+ shots.

---

### Phase 2: Detail View + Editing
**Goal:** Click shot → edit prompt, characters, metadata.

**Tasks:**
1. Implement `GET /api/shot/{episode}/{shot_id}` (full JSON).
2. Build detail view layout (split-pane, 60/40).
3. Image display: load from `render_pipeline.stage_b_final.image_file`.
4. Prompt editor:
   - Tabs: Generated / Edited / Active indicator
   - Textarea with save button
   - PATCH `/prompt` endpoint
5. Character tags:
   - GET `/api/characters` (list from `database/characters/`)
   - Display as removable tags
   - Dropdown to add (with alias resolution)
   - PATCH `/characters` endpoint
6. Metadata editor:
   - Editable: `shot_number`, `title`, `camera`, `lighting`, `location`
   - PATCH `/metadata` endpoint
7. Style selector:
   - Scan `prompts/styles/` for `.json` files
   - PATCH `/style` endpoint
8. State buttons: "Approve" (→ approved), "Archive" (→ archived).

**Acceptance:**
- Clicking card opens detail view with correct data.
- Editing prompt saves to JSON; `active` flag works.
- Adding/removing characters updates JSON and registry validates.
- Changing `shot_number` reorders grid on next load.
- "Approve" / "Archive" change `state` persistently.

---

### Phase 3: Async Actions + WebSocket
**Goal:** Rebuild/Regenerate/Recreate work from UI with live progress.

**Tasks:**
1. Implement `web_app/core/queue.py` — in-memory queue + worker loop.
2. Implement `web_app/core/events.py` — WebSocket broadcast manager.
3. Implement `POST /api/shot/{ep}/{id}/rebuild`:
   - Validate `shot.status` (reject if busy and `force=false`)
   - Queue task; set `status=rebuild`
   - Worker calls `shot_manager.rebuild_prompt()`
   - After rebuild: set `status=regenerate` (image stale)
4. Implement `POST .../regenerate`:
   - Accept `model`, `style` in body
   - Queue task; set `status=regenerate`
   - Worker calls `shot_manager.regenerate_image()` with params
   - On success: update `stage_b_final.image_file`, `status=complete`
   - On error: `status=complete` (or keep failed? → keep `status` with error note)
5. Implement `POST .../recreate` — combines both.
6. Implement `POST .../approve` — sets `state=approved`.
7. WebSocket `/ws/progress`:
   - Frontend connects on page load
   - Subscribes to current episode
   - Receives progress/completion/error events
   - Updates UI: progress bar on card, image refresh, button states
8. Model unloader integration:
   - If next task uses different model → call `model_unloader.unload()` between tasks
   - If queue idle >60s → `model_unloader.unload_all()`
9. Error handling:
   - ComfyUI offline → WS sends error, toast notification
   - Validation failure → PATCH returns 400 with error list
   - Concurrent edit → last-write-wins (documented behavior)

**Acceptance:**
- Click "Regenerate" → button disables, spinner shows.
- WebSocket streams progress 0→100%.
- On completion: new image appears without page reload.
- Status returns to `complete`.
- Switching model (Flux2→SDXL) triggers VRAM cleanup.
- If ComfyUI offline → clear error message + retry button.

---

### Phase 4: Two-Stage Rendering (Schema Ready, Logic Deferred)
**Goal:** JSON schema supports Stage A/B; UI shows tabs; backend still single-stage.

**Tasks:**
1. Ensure `render_pipeline` block is present in all v2 shots (done in P0).
2. In detail view: add "Stage A / Stage B" tabs above image.
3. If `stage_a_blocking.image_file` is empty → tab disabled or shows placeholder.
4. If `stage_b_final.image_file` is empty → show "Generate Final" button.
5. Backend worker (P3) currently writes to `stage_b_final` directly — **keep this behavior**.
6. `stage_a_blocking` remains empty/pending until future ComfyUI workflow update.
7. Document in code: `# TODO(P4): Implement Stage A blocking generation + ControlNet stage B`

**Acceptance:**
- UI tabs visible but Stage A disabled/empty.
- Stage B shows actual generated image.
- No schema changes needed later when true two-stage arrives.

---

### Phase 5: Polish + Configuration
**Goal:** Production-ready UX.

**Tasks:**
1. Configurable viewport: `config.json["web"]["default_resolution"]"` → CSS custom properties.
2. Dark/light theme toggle (persist in localStorage).
3. Keyboard shortcuts:
   - `G` → Grid view
   - `Enter` → Open selected shot
   - `E` → Focus prompt editor
   - `R` → Regenerate
   - `Ctrl+S` → Save prompt
   - `Esc` → Back/Close
4. Toast notifications (success/error) instead of alerts.
5. Drag-and-drop reordering in grid (updates `shot_number` via PATCH batch).
6. Bulk actions: select multiple shots → regenerate all (queue sequentially).
7. Image zoom (lightbox) on click.
8. Update `PROJECT_MATRIX.md` with new structure.
9. Update `README.md` with `--app` instructions.

**Acceptance:**
- All shortcuts work.
- Theme persists across sessions.
- Reordering saves new shot numbers.
- Bulk regenerate queues correctly with VRAM cleanup between models.

---

### Phase 6: Entity Discoverer (v1.1)
**Goal:** "Scan for new entities" button becomes functional.

**Tasks:**
1. Scan `drafts/` for unregistered characters/locations.
2. Generate descriptions via `ai_provider.py` (Gemini/LM Studio).
3. Generate reference images via ComfyUI.
4. Save to `database/characters/` and `database/locations/`.
5. Update UI with new entities available.

**Note:** This is **not** part of current MVP. Button is stubbed in Phase 1.

---

## 5. Configuration (`config/config.json` additions)

```json
{
  "web": {
    "port": 8080,
    "host": "0.0.0.0",
    "default_resolution": "1280x720",
    "theme": "dark",
    "default_model": "flux2",
    "default_style": "comic_black_white",
    "available_models": ["flux2", "sdxl"],
    "thumbnail_size": [320, 180],
    "max_concurrent_tasks": 1,
    "idle_unload_seconds": 60,
    "comfy_timeout": 600,
    "ws_heartbeat_interval": 30
  }
}
```

---

## 6. Edge Cases & Error Handling

| Scenario | Behavior |
|----------|----------|
| **Shot not found** | API returns 404; UI shows "Shot not found" with back button |
| **ComfyUI offline** | WS sends `{"type":"error","message":"ComfyUI unreachable"}`; UI shows retry button |
| **Invalid prompt** | `prompt_validator` returns warnings; PATCH returns 400 with `{"errors": [...]}`; UI shows yellow banner |
| **Concurrent edits** | Last-write-wins; no complex locking. Documented limitation for local sandbox |
| **Large images** | Thumbnails served; full image loaded on demand; lazy loading + IntersectionObserver |
| **VRAM exhausted** | `model_unloader` clears GPU; if still fails, queue pauses with error toast |
| **Browser refresh during generation** | WS reconnects; if task still running, re-subscribes and receives progress |
| **CLI tries to run while UI active** | `pipeline.lock` blocks; clear error message to terminal |
| **v1 shot without uuid** | Upcast generates UUID, saves on first write |
| **Missing character in registry** | PATCH `/characters` returns 400 with `{"unknown_characters": ["foo"]}` |

---

## 7. Testing Checklist (Per Phase)

### Phase 0
- [ ] `python pipeline/server.py --app` starts without errors
- [ ] `pipeline.lock` created and removed on shutdown
- [ ] CLI `--checkup` blocked when web app running
- [ ] `GET /api/shots/epizod_1` returns valid JSON for all existing shots
- [ ] v1 shots transparently upcast to v2 (verify `schema_version`, `uuid`, `prompt` structure)

### Phase 1
- [ ] Grid displays all shots with thumbnails
- [ ] Hover overlay shows correct characters, location, style, model
- [ ] Status badges match `shot.status` values
- [ ] Episode selector switches between episodes
- [ ] Filters (state, character) work correctly
- [ ] "Scan for new entities" shows stub toast

### Phase 2
- [ ] Clicking shot opens detail view with full data
- [ ] Prompt editor switches between Generated/Edited/Active
- [ ] Saving prompt updates JSON on disk
- [ ] Character add/remove updates JSON and validates against registry
- [ ] Changing `shot_number` persists and reflects in grid order
- [ ] Approve/Archive buttons change `state`

### Phase 3
- [ ] Rebuild queues task, updates prompt, sets status chain correctly
- [ ] Regenerate with model/style selection works
- [ ] Recreate does full rebuild
- [ ] WebSocket streams progress during generation
- [ ] Image refreshes automatically after completion
- [ ] Error handling: ComfyUI offline → clear message + retry
- [ ] VRAM cleanup between different model tasks
- [ ] Concurrent task rejection (409 Conflict) if shot busy

### Phase 4
- [ ] Stage A/B tabs visible in detail view
- [ ] Stage B shows current image; Stage A disabled/empty
- [ ] No schema migration needed when true two-stage implemented later

### Phase 5
- [ ] Keyboard shortcuts work (G, Enter, E, R, Ctrl+S, Esc)
- [ ] Theme toggle persists
- [ ] Drag-and-drop reordering saves shot numbers
- [ ] Bulk actions queue correctly

---

## 8. Files to Create / Modify Summary

### Create (New)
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

### Modify (Existing)
```
pipeline/server.py          # Add --app flag
pipeline/shot_serializer.py # Add upcast + schema_version
pipeline/shot_manager.py    # Extend signatures for model/style params
config/config.json          # Add "web" section
```

### Unchanged (Reuse as-is)
```
pipeline/prompt_builder.py
pipeline/prompt_validator.py
pipeline/prompt_adapter.py
pipeline/character_registry.py
pipeline/comfy_client.py
pipeline/model_unloader.py
pipeline/ai_provider.py
pipeline/director_agent.py
pipeline/stage_*.py
```

---

**End of Specification**
