# AI Film Factory Sandbox

[![English|112](https://img.shields.io/badge/Language-English-blue)](README.md) [![Русский](https://img.shields.io/badge/Язык-Русский-red)](README.ru.md)

---

## Project Description

AI Film Factory Sandbox is an AI-powered tool for automatically generating comics and script materials. The project enables creating visual elements for stories using neural networks and specialized algorithms.

## Quick Start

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

Each shot has a `status` field in its `.json` file. The status drives the `--checkup` auto-recovery workflow:

| Status | Meaning | Auto-action in --checkup |
|--------|---------|--------------------------|
| `complete` | Shot is fully done (prompt + image) | Skipped |
| `rebuild` | Needs prompt regeneration only | `rebuild_prompt()` → status becomes `regenerate` |
| `regenerate` | Needs image regeneration only | `regenerate_image()` → status becomes `complete` |
| `recreate` | Needs full rebuild (prompt + image) | `recreate_shot()` → status becomes `complete` |

## Project Structure

```
AI_Film_Factory_Sandbox/
├── drafts/                     # Script drafts (.md)
├── database/                   # Character/location database
├── storyboard/                 # Shot output
│   └── shots/                  #   .json (canonical) + .md (Obsidian cards)
├── storyboards/                # Obsidian .canvas files
├── prompts/                    # Prompt rules & templates
├── pipeline/                   # Core code
│   ├── server.py               #   CLI orchestrator
│   ├── shot_serializer.py      #   JSON read/write + ShotStatus
│   ├── shot_manager.py         #   rebuild/regenerate/recreate/checkup
│   ├── prompt_builder.py       #   7-block prompt assembler
│   ├── prompt_validator.py     #   Validation layer
│   ├── prompt_adapter.py       #   Controlled vocabulary
│   ├── comfy_client.py         #   ComfyUI client + retry
│   ├── stages/                 #   Pipeline stages 1-4
│   └── ...
├── scripts/                    # Utility scripts
│   └── init_episode_shots.py   #   Bootstrap .json from analysis
├── tests/                      # Tests (9 tests)
├── skills/                     # Agent/model system prompts
├── config/                     # Configuration
├── docs/                       # Documentation
└── PROJECT_MATRIX.md           # Full project reference
```

## Key Features

- **Shot Status lifecycle** — `complete` → `rebuild`/`regenerate`/`recreate` → auto-recovery via `--checkup`
- **Automatic script analysis** — LLM-powered scenario breakdown into shots
- **7-block prompt architecture** — Scene, Characters, Composition, Camera, Location, Style, Lighting
- **Validation layer** — Character coverage, no mixed languages, controlled vocabulary
- **Image generation** — ComfyUI with WebSocket timeout + retry (3 attempts, exponential backoff)
- **Shot status management** — rebuild/regenerate/recreate individual shots
- **Editor review** — Pause before render, approve in Obsidian, resume
- **VRAM management** — Automatic GPU memory cleanup between shots

## System Requirements

- Python 3.8+
- ComfyUI (for image generation)
- LM Studio (for working with LLMs)
- CUDA-compatible GPU (recommended)

## Related Files

- `PROJECT_MATRIX.md` — Full project reference (modules, architecture, CLI)
- `config/config.json` — Pipeline configuration
- `ToDo.md` — Task tracker

## License

This project is experimental and has no license.