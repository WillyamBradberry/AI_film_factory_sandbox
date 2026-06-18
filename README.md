# AI Film Factory Sandbox

[![English|112](https://img.shields.io/badge/Language-English-blue)](README.md) [![Русский](https://img.shields.io/badge/Язык-Русский-red)](README.ru.md)

---

## Project Description

AI Film Factory Sandbox is an AI-powered tool for automatically generating comics and script materials. The project enables creating visual elements for stories using neural networks and specialized algorithms.

## Quick Start

### Web UI (Recommended)

```bash
# Start the interactive storyboard editor
python pipeline/server.py --app
# → Open http://localhost:8080 in your browser
```

Features:
- Visual storyboard grid with thumbnail previews
- Click any shot to edit prompt, characters, metadata
- Rebuild/Regenerate/Recreate shots with live WebSocket progress
- Approve/Archive workflow
- Dark/light theme toggle

### CLI Pipeline

1. Prepare a script draft in Markdown format (see `drafts/`)
2. Define characters and their descriptions in `database/characters/`
3. Run the full pipeline:
   ```bash
   python pipeline/server.py --stage all
   ```
4. Results are saved to `storyboard/shots/{episode}/`

## CLI Commands

### Full Pipeline

```bash
# Run all 4 stages (default)
python pipeline/server.py --stage all

# Run stages 1-3 only (pause for editor review)
python pipeline/server.py --stage 1-3

# Resume rendering after review
python pipeline/server.py --stage 4

# Skip review, render immediately
python pipeline/server.py --stage 4 --no-pause

# Run a specific stage
python pipeline/server.py --stage 1    # Analysis only
python pipeline/server.py --stage 2    # Detail only
python pipeline/server.py --stage 3    # Prompt only
python pipeline/server.py --stage 4    # Render only
```

### Web UI

```bash
# Start the web interface
python pipeline/server.py --app
# → Opens on http://localhost:8080

# Note: pipeline.lock prevents concurrent CLI + UI usage
```

### Shortcuts

```bash
# Render only (alias for --stage 4 --no-pause)
python pipeline/server.py --comfy

# Use a specific draft file (overrides config)
python pipeline/server.py --stage all --draft my_scenario.md

# Use a specific episode folder (for resume/checkup)
python pipeline/server.py --stage 4 --episode epizod_1
python pipeline/server.py --checkup --episode epizod_1
```

### Shot Management

```bash
# Health check: verify analysis consistency with shots on disk
python pipeline/server.py --checkhealth
python pipeline/server.py --checkhealth --episode epizod_1

# Checkup: scan shots by status, auto-rebuild/regenerate as needed
python pipeline/server.py --checkup
python pipeline/server.py --checkup --episode epizod_1
```

### Episode Bootstrap

```bash
# Create .json shot files from analysis
python scripts/init_episode_shots.py
python scripts/init_episode_shots.py --draft ideas_test
python scripts/init_episode_shots.py --status rebuild  # Mark all as needing rebuild
```

## Shot Status Model

Each shot has a dual `state` + `status` model in its `.json` file:

### State (Lifecycle)

```
draft → ready → generated → approved → archived
```

### Status (Operation)

| Status | Meaning | Auto-action in --checkup |
|--------|---------|--------------------------|
| `complete` | Shot is fully done (prompt + image) | Skipped |
| `rebuild` | Needs prompt regeneration only | `rebuild_prompt()` → status becomes `regenerate` |
| `regenerate` | Needs image regeneration only | `regenerate_image()` → status becomes `complete` |
| `recreate` | Needs full rebuild (prompt + image) | `recreate_shot()` → status becomes `complete` |

## Project Structure

```
AI_Film_Factory_Sandbox/
├── web_app/                     # Web UI (FastAPI + SPA)
│   ├── app.py                   #   FastAPI factory
│   ├── api/                     #   REST + WebSocket endpoints
│   │   ├── shots.py             #     Shot CRUD (16 endpoints)
│   │   └── ...
│   ├── core/                    #   Lock, queue, events, config
│   └── static/                  #   HTML, CSS, JS (Tailwind SPA)
│
├── pipeline/                    # Core code
│   ├── server.py                #   CLI orchestrator (+ --app flag)
│   ├── shot_serializer.py       #   JSON read/write, v1→v2 upcast
│   ├── shot_manager.py          #   rebuild/regenerate/recreate/checkup
│   ├── prompt_builder.py        #   7-block prompt assembler
│   ├── prompt_validator.py      #   Validation layer
│   ├── prompt_adapter.py        #   Controlled vocabulary
│   ├── comfy_client.py          #   ComfyUI client + retry
│   ├── stages/                  #   Pipeline stages 1-4
│   └── ...
│
├── drafts/                      # Script drafts (.md)
├── database/                    # Character/location database
├── storyboard/                  # Shot output
│   └── shots/                   #   .json (canonical v2) + .md
├── storyboards/                 # Obsidian .canvas files
├── prompts/                     # Prompt rules & templates
├── scripts/                     # Utility scripts
├── tests/                       # Tests (9 tests)
├── skills/                      # Agent/model system prompts
├── config/                      # Configuration (config.json)
├── docs/                        # Documentation
└── PROJECT_MATRIX.md            # Full project reference
```

## Web UI Features

- **Grid View** — Responsive CSS grid with lazy-loaded thumbnails, hover overlays (characters, location, style, model), status badges, filter by state
- **Detail View** — Split-pane layout: image (60%) + editor (40%), Stage A/B tabs, zoom/lightbox
- **Prompt Editor** — Generated/Edited/Active tabs, save/copy/set-active
- **Character Management** — Tags with remove, dropdown add from registry
- **Metadata Editor** — Shot number, title, camera, lighting, location
- **Model & Style Selector** — Flux2/SDXL, style profiles, override tags
- **Actions** — Rebuild, Regenerate, Recreate (queued async with progress), Approve, Archive
- **Live Progress** — WebSocket streams 0-100% progress bars on cards and detail view
- **Theme Toggle** — Dark/light mode persisted in localStorage

## API Endpoints (20 routes)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/episodes` | List episodes |
| `GET` | `/api/shots/{episode}` | Grid view data |
| `GET` | `/api/shot/{ep}/{id}` | Full shot detail |
| `PATCH` | `.../prompt` | Edit prompt |
| `PATCH` | `.../characters` | Edit characters |
| `PATCH` | `.../metadata` | Edit metadata |
| `PATCH` | `.../style` | Edit style |
| `POST` | `.../rebuild` | Queue rebuild |
| `POST` | `.../regenerate` | Queue regenerate |
| `POST` | `.../recreate` | Queue recreate |
| `POST` | `.../approve` | Approve shot |
| `POST` | `.../archive` | Archive shot |
| `GET` | `/api/characters` | List characters |
| `WS` | `/ws/progress` | Progress WebSocket |
| `GET` | `/shots-media/{ep}/{img}` | Images + thumbnails |

## Key Features

- **Web UI** — Interactive storyboard editor with live progress via WebSockets
- **Shot Status lifecycle** — `complete` → `rebuild`/`regenerate`/`recreate` → auto-recovery via `--checkup`
- **v2 JSON Schema** — Dual state+status model, prompt block (generated/edited/active), render pipeline
- **Automatic script analysis** — LLM-powered scenario breakdown into shots
- **7-block prompt architecture** — Scene, Characters, Composition, Camera, Location, Style, Lighting
- **Validation layer** — Character coverage, no mixed languages, controlled vocabulary
- **Image generation** — ComfyUI with WebSocket timeout + retry (3 attempts, exponential backoff)
- **Migration** — v1→v2 automatic upcast on read, permanent conversion on first write
- **Safety** — `pipeline.lock` prevents concurrent CLI + UI access
- **VRAM management** — Automatic GPU memory cleanup between shots
- **Markdown→JSON parser** (`md2json.py`) — Parse Obsidian-friendly Markdown into JSON for Stages 1 & 2
- **Prompt loader** (`load_prompt.py`) — Load system prompts from Markdown files with YAML frontmatter stripping
- **Unified transliteration** (`translit.py`) — Central latin names → Cyrillic mapping, NAME_ALIASES, used by character_registry + director_agent

## System Requirements

- Python 3.8+
- FastAPI + Uvicorn (for Web UI)
- ComfyUI (for image generation)
- LM Studio (for working with LLMs)
- CUDA-compatible GPU (recommended)

## Related Files

- `PROJECT_MATRIX.md` — Full project reference (modules, architecture, CLI, API)
- `config/config.json` — Pipeline configuration (+ `"web"` section)
- `docs/logs/report.md` — Storyboard UI refactoring completion report
- `ToDo.md` — Task tracker

## License

This project is experimental and has no license.