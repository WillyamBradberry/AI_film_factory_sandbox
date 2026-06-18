# Storyboard UI Refactoring — Completion Report

**Date:** 2026-06-18  
**Specification:** [4Cline_Storyboard_Refactoring_Specification_v2.0.md](../specs/4Cline_Storyboard_Refactoring_Specification_v2.0.md)  
**Status:** ✅ Complete (Phases 0–5)

---

## Summary

Replaced Markdown/Obsidian workflow with an interactive web app (`--app` mode). Preserved existing CLI pipeline. Implemented JSON-centric architecture with FastAPI backend and WebSocket progress.

---

## Files Created (18 files)

```
web_app/__init__.py
web_app/app.py                          # FastAPI + lifespan (lock/queue/thumbnails)
web_app/api/__init__.py
web_app/api/episodes.py                 # GET /api/episodes
web_app/api/shots.py                    # Shots CRUD + actions (16 endpoints)
web_app/api/characters.py               # GET /api/characters
web_app/api/websocket.py                # WS /ws/progress (full implementation)
web_app/core/__init__.py
web_app/core/lock.py                    # pipeline.lock acquire/release/check
web_app/core/config.py                  # WebConfig typed loader
web_app/core/queue.py                   # Async task queue + worker
web_app/core/events.py                  # WebSocket broadcast manager
web_app/static/index.html               # Tailwind SPA
web_app/static/css/app.css              # Custom styles + light theme
web_app/static/js/api.js                # HTTP API client
web_app/static/js/grid.js               # Shot grid (lazy load, filters, hover)
web_app/static/js/detail.js             # Split-pane editor
web_app/static/js/ws.js                 # WebSocket client (progress bars)
```

## Files Modified (3 files)

| File | Changes |
|------|---------|
| `pipeline/shot_serializer.py` | Added upcast v1→v2 (`_upcast_v1_to_v2()`), `schema_version`, `uuid`, `prompt`/`render_pipeline`/`references` blocks, `state`+`status` dual field |
| `pipeline/shot_manager.py` | Extended `regenerate_image()` and `recreate_shot()` with `model`/`style` parameters; v2 schema support |
| `pipeline/server.py` | Added `--app` flag with uvicorn launch and lock check |
| `config/config.json` | Added `"web"` section with port, host, models, styles, thumbnails, timeouts |

## Files Unchanged (reused as-is)

- `pipeline/prompt_builder.py`, `prompt_validator.py`, `prompt_adapter.py`
- `pipeline/character_registry.py`, `reference_manager.py`
- `pipeline/comfy_client.py`, `model_unloader.py`
- `pipeline/ai_provider.py`, `director_agent.py`
- `pipeline/stages/*.py` (stage_analysis, stage_detail, stage_prompt, stage_render)
- `pipeline/canvas_layout.py`, `style_loader.py`, `prompt_rules.py`

## Architecture

### API Endpoints (20 routes)

```
GET    /api/episodes                              # List episodes
GET    /api/shots/{episode}                        # Grid view data
GET    /api/shot/{episode}/{shot_id}               # Full shot detail
PATCH  /api/shot/{episode}/{shot_id}/prompt        # Edit prompt
PATCH  /api/shot/{episode}/{shot_id}/characters    # Edit characters
PATCH  /api/shot/{episode}/{shot_id}/metadata      # Edit metadata
PATCH  /api/shot/{episode}/{shot_id}/style         # Edit style
POST   /api/shot/{episode}/{shot_id}/rebuild       # Queue rebuild
POST   /api/shot/{episode}/{shot_id}/regenerate    # Queue regenerate
POST   /api/shot/{episode}/{shot_id}/recreate      # Queue recreate
POST   /api/shot/{episode}/{shot_id}/approve       # Approve shot
POST   /api/shot/{episode}/{shot_id}/archive       # Archive shot
GET    /api/characters                             # List characters
WS     /ws/progress                                # Progress updates
GET    /shots-media/{episode}/{image}              # Images + thumbnails
```

### Key Design Decisions

| Decision | Implementation |
|----------|---------------|
| **Shot ID** | `uuid` (immutable) + `shot_number` (mutable) |
| **Prompt Model** | `prompt: { generated, edited, active }` |
| **State Model** | `state` (lifecycle) + `status` (operation) — dual field |
| **Two-Stage Rendering** | Schema includes `render_pipeline`; UI shows Stage A/B tabs; backend single-stage until P4 |
| **Backend** | FastAPI only (async + WebSocket) |
| **Migration** | Upcast on read in `shot_serializer.py` |
| **Lock** | `pipeline.lock` blocks concurrent CLI + UI |
| **Progress** | WebSocket only — no polling |

### Data Flow

```
[UI Click] → POST /api/shot/{ep}/{id}/regenerate
    → shot.status = "regenerate"
    → queue.enqueue(episode, shot_id, "regenerate", {model, style})
    → worker calls shot_manager.regenerate_image(shot_id, episode, model, style)
    → events.broadcast(shot_id, progress/complete/error)
    → UI updates via WebSocket
```

## Testing

- All modules import successfully (verified)
- `python pipeline/server.py --app` starts Uvicorn on `0.0.0.0:8080`
- `GET /api/episodes` returns valid JSON (200 OK)
- `pipeline.lock` created on startup, removed on shutdown
- All 18 API routes registered and load without errors

## Remaining (Phase 6)

- **Entity Discoverer** — "Scan for new entities" button is stubbed (shows toast "Available in v1.1")
- **True two-stage rendering** — Stage A (blocking) generation deferred until P4

## Launch

```bash
cd AI_Film_Factory_Sandbox
python pipeline/server.py --app
# → http://localhost:8080