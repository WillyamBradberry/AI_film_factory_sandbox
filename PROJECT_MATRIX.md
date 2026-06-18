# AI Film Factory Project Matrix

 > Last updated: 2026-06-18 (v2.1 — new pipeline modules added)

## Directory Structure

```
AI_Film_Factory_Sandbox/
├── README.md                   # Quick-start guide (English)
├── README.ru.md                # Quick-start guide (Russian)
├── PROJECT_MATRIX.md           # This file — project overview
├── ToDo.md                     # Task tracker
│
├── drafts/                     # Scenario drafts (.md)
├── database/                   # Character/location database
│   ├── characters/             #   character descriptions, sheets
│   └── locations/              #   location descriptions
│
├── web_app/                    # NEW: Web UI (FastAPI + SPA)
│   ├── app.py                  #   FastAPI factory + lifespan
│   ├── api/                    #   Route modules
│   │   ├── episodes.py         #     GET /api/episodes
│   │   ├── shots.py            #     Shot CRUD + actions (16 endpoints)
│   │   ├── characters.py       #     GET /api/characters
│   │   └── websocket.py        #     WS /ws/progress
│   ├── core/                   #   Shared logic
│   │   ├── config.py           #     WebConfig typed loader
│   │   ├── lock.py             #     pipeline.lock management
│   │   ├── queue.py            #     Async task queue + worker
│   │   └── events.py           #     WebSocket broadcast manager
│   ├── static/
│   │   ├── index.html          #     Tailwind SPA (grid + detail views)
│   │   ├── css/app.css         #     Custom styles + themes
│   │   └── js/
│   │       ├── api.js          #     HTTP API client
│   │       ├── grid.js         #     Shot grid (lazy load, filters)
│   │       ├── detail.js       #     Split-pane editor
│   │       └── ws.js           #     WebSocket client
│   └── templates/              #     (ready for future use)
│
├── storyboard/                 # Storyboard output
│   └── shots/                  #   shot files (.json — canonical state)
│       ├── epizod_1/           #   per-episode folders
│       │   ├── shot_001.json   #   canonical shot state (v2 schema)
│       │   ├── shot_001.md     #   Obsidian card (rendered)
│       │   └── prompts_review.md
│       └── full_analysis_*.md  #   analysis files
│
├── storyboards/                # Obsidian .canvas files
├── prompts/                    # Prompt rules & templates
│   ├── model_guides/           #   model-specific rules
│   ├── styles/                 #   visual style templates
│   └── templates/              #   scene templates (scene_templates.json)
│
├── pipeline/                   # CORE CODE
│   ├── server.py               # Orchestrator (CLI entry point, --app flag)
│   ├── server_utils.py         # Shared utilities
│   ├── stages/                 # Pipeline stages
│   │   ├── stage_analysis.py   #   Stage 1: scenario analysis
│   │   ├── stage_detail.py     #   Stage 2: shot validation
│   │   ├── stage_prompt.py     #   Stage 3: prompt assembly
│   │   ├── stage_render.py     #   Stage 4: ComfyUI rendering
│   │   └── stage_prompt_review.py  # Stage 3.5: editor review
│   │
│   ├── shot_serializer.py      # JSON read/write, upcast v1→v2
│   ├── shot_manager.py         # rebuild/regenerate/recreate/checkup
│   ├── prompt_builder.py       # 7-block prompt assembler
│   ├── prompt_validator.py     # Validation layer (errors + warnings)
│   ├── prompt_adapter.py       # Controlled vocabulary + conflict resolution
│   ├── character_registry.py   # Character/monster registry
│   ├── reference_manager.py    # Character card references
│   ├── comfy_client.py         # ComfyUI client + workflow + retry logic
│   ├── lm_studio_client.py     # LM Studio client
│   ├── model_unloader.py       # VRAM management
│   ├── ai_provider.py          # LLM abstraction (Gemini/LM Studio)
│   ├── director_agent.py       # Director agent (scenario analysis)
│   ├── canvas_layout.py        # Obsidian Canvas generator
│   ├── style_loader.py         # Style template loader
│   ├── prompt_rules.py         # Prompt rule system
│   ├── load_prompt.py          # Load system prompts from Markdown files (+ YAML frontmatter)
│   ├── md2json.py              # Markdown→JSON parser for Stage 1 (story analysis) + Stage 2 (shot detail)
│   └── translit.py             # Unified transliteration table: latin names → Cyrillic + NAME_ALIASES
│
├── scripts/                    # Utility scripts
│   └── init_episode_shots.py   # bootstrap .json from analysis
│
├── skills/                     # Agent/model skill prompts
│   ├── agents/                 #   director, writer system prompts
│   ├── models/                 #   Gemini, GPT skills
│   └── shared/                 #   shared rules
│
├── tests/                      # All tests
│   └── test_prompt_builder.py  #   9 tests for prompt architecture
│
├── templates/                  # Workflow templates
├── config/                     # Configuration (config.json + web section)
├── docs/                       # Documentation
│   └── logs/
│       └── report.md           #   Storyboard UI refactoring report
└── static/                     # Static assets
```

## v2 JSON Shot Schema

Example `shot_001.json` (v2.0):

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
    "generated": "[Scene Action]: ...",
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
    "location_refs": [],
    "composition_refs": []
  },

  "generated_image": "shot_001_final.png",
  "reference_images": ["Komandante.png"]
}
```

### State + Status Dual Model

- **`state`** — Lifecycle: `draft → ready → generated → approved → archived`
- **`status`** — Operation: `complete | rebuild | regenerate | recreate`

### Migration v1 → v2

Automatic upcast on read in `shot_serializer.py`. First write via UI/CLI converts file to v2 permanently.

## CLI Commands

### Full Pipeline

```bash
# Run all 4 stages (default)
python pipeline/server.py --stage all

# Run stages 1-3 only (pause for review)
python pipeline/server.py --stage 1-3

# Resume rendering from review
python pipeline/server.py --stage 4

# Skip review check, render immediately
python pipeline/server.py --stage 4 --no-pause

# Run specific stage
python pipeline/server.py --stage 1    # Analysis only
python pipeline/server.py --stage 3    # Prompt only
```

### Web UI

```bash
# Start web UI (FastAPI + Uvicorn)
python pipeline/server.py --app
# → http://localhost:8080
```

### Shortcuts

```bash
# Render only (skip analysis, no review pause)
python pipeline/server.py --comfy

# Specific draft
python pipeline/server.py --stage all --draft my_scenario
```

### Shot Management

```bash
# Health check: verify analysis vs shots on disk
python pipeline/server.py --checkhealth
python pipeline/server.py --checkhealth --episode epizod_1

# Checkup: scan all shots, auto-rebuild/regenerate by status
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

## Key Modules

### Core Pipeline

| Module | Purpose |
|--------|---------|
| `server.py` | CLI orchestrator — `--stage`, `--checkhealth`, `--checkup`, `--comfy`, `--app` |
| `server_utils.py` | Shared utilities: config loading, title/extract helpers, filename sanitization |
| `shot_serializer.py` | JSON read/write, v1→v2 upcast, `ShotStatus` enum |
| `shot_manager.py` | `rebuild_prompt()`, `regenerate_image(model, style)`, `recreate_shot()`, `checkup()`, `healthcheck()` |
| `prompt_builder.py` | 7-block prompt assembly (Scene, Characters, Composition, Camera, Location, Style, Lighting) |
| `prompt_validator.py` | Validation: character coverage, no `character:` prefix, no mixed language, no conflicts |
| `prompt_adapter.py` | Controlled vocabulary (5 shot types), conflict resolution, monster suffix injection |
| `character_registry.py` | Character/monster registry — loads and resolves character descriptions |
| `reference_manager.py` | Character card references — resolves `[[entity_key]]` in prompts |
| `comfy_client.py` | ComfyUI WebSocket client with 600s timeout + retry, VRAM management |
| `model_unloader.py` | VRAM management — automatic GPU memory cleanup |
| `ai_provider.py` | LLM abstraction — unified interface for Gemini / LM Studio |
| `director_agent.py` | Director agent for scenario analysis (Stage 1) |
| `style_loader.py` | Style template loader — reads visual style templates |
| `prompt_rules.py` | Prompt rule system — model-specific rule sets |
| `load_prompt.py` | Load system prompts from Markdown files (+ YAML frontmatter stripping) |
| `md2json.py` | Markdown→JSON parser for Stage 1 (story analysis) + Stage 2 (shot detailing) |
| `translit.py` | Unified transliteration table: latin names → Cyrillic, NAME_ALIASES, get_translit_variants |

### Web UI (web_app/)

| Module | Purpose |
|--------|---------|
| `app.py` | FastAPI factory, lifespan (lock/queue), static files, thumbnails |
| `api/episodes.py` | `GET /api/episodes` — list episodes with shot counts |
| `api/shots.py` | Shot CRUD: grid list, detail, prompt/characters/metadata/style PATCH, rebuild/regenerate/recreate POST, approve/archive |
| `api/characters.py` | `GET /api/characters` — list from database/characters/ |
| `api/websocket.py` | `WS /ws/progress` — subscribe to episode, receive progress/complete/error |
| `core/lock.py` | `pipeline.lock` — prevents concurrent CLI + UI access |
| `core/config.py` | `WebConfig` — typed access to `config.json["web"]` |
| `core/queue.py` | Async task queue — processes rebuild/regenerate/recreate, broadcasts progress |
| `core/events.py` | WebSocket event bus — subscribe/broadcast by episode |
| `static/index.html` | Tailwind SPA — grid view, detail view, filters, theme toggle |
| `static/js/api.js` | HTTP API client (all endpoints) |
| `static/js/grid.js` | Shot grid — responsive CSS grid, lazy loading, hover overlay, filters |
| `static/js/detail.js` | Split-pane editor — prompt, characters, metadata, style, actions |
| `static/js/ws.js` | WebSocket client — progress bars, auto-refresh, exponential backoff reconnect |

## Web UI API Endpoints (20 routes)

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
| `POST` | `.../regenerate` | Queue regenerate (with model/style) |
| `POST` | `.../recreate` | Queue recreate |
| `POST` | `.../approve` | Approve shot |
| `POST` | `.../archive` | Archive shot |
| `GET` | `/api/characters` | List characters |
| `WS` | `/ws/progress` | Progress WebSocket |
| `GET` | `/shots-media/{ep}/{img}` | Images + auto-generated thumbnails |

## Prompt Architecture (7-Block Structure)

```
[Scene Action]:        What happens in the scene
[Character Definitions]: Character: description (no "character:" prefix)
[Composition]:         Framing and placement
[Camera]:              Shot type from controlled vocabulary
[Location]:            Single line
[Style]:               From Style Profile only
[Lighting]:            Single scheme only
```

Validation ensures:
- Every character in `main_characters` has a description in `CharacterRegistry`
- No `character:` prefix in output
- No mixed Cyrillic/Latin in same concept
- No conflicting shot types / lighting / camera
- No artistic garbage outside allowed blocks

## Controlled Vocabulary (prompt_adapter.py)

### Shot Types (5 canonical types)

| Canonical | Aliases mapped |
|-----------|----------------|
| `Above the waist shot` | waist up, medium shot, american shot, cowboy shot, 3/4 shot, ms |
| `Close-up` | close up, CU, extreme close-up, portrait, face shot, head and shoulders |
| `Medium close-up` | MCU, shoulders up, chest up, bust shot |
| `Full body shot` | full-length, whole body, full figure, standing, feet to head |
| `Wide shot` | wide, long shot, establishing, panorama, extreme wide |

### Monster Suffix Rules

For canine monsters (`hell-dog`, `hellcat`, `barghest`, `hellhound`, etc.), the adapter appends:
```
quadrupedal, never humanoid, never anthropomorphic
```

### Character Description Filtering

| Shot Type | Visible Parts |
|-----------|---------------|
| `Close-up` | head, face, neck, shoulders, hair |
| `Medium close-up` | head, face, neck, shoulders, chest, upper torso |
| `Above the waist shot` | head, face, torso, arms, visible equipment |
| `Full body shot` | Full description (no filter) |
| `Wide shot` | Minimal silhouette (build, clothing, equipment only) |

## Shot Status Lifecycle

```
[Initial] → Stage 1-2 → shots created (status defaults to complete)
    ↓
Stage 3 (prompt) → [shots with final_prompt, status=complete]
    ↓
Stage 4 (render) → [shots with image, status=complete]
    ↓
Editor sets status via UI: rebuild / regenerate / recreate
    ↓
--checkup or UI queue → auto-runs action per status:
    rebuild      → rebuild_prompt()  → status becomes regenerate
    regenerate   → regenerate_image() → status becomes complete
    recreate     → recreate_shot()    → status becomes complete