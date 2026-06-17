# AI Film Factory Project Matrix

> Last updated: 2026-06-17 (P0–P6 refactoring complete)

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
├── storyboard/                 # NEW: storyboard output
│   └── shots/                  #   shot files (.json + .md cards)
│       ├── epizod_1/           #   per-episode folders
│       │   ├── shot_001.json   #   canonical shot state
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
│   ├── server.py               # Orchestrator (CLI entry point)
│   ├── server_utils.py         # Shared utilities
│   ├── stages/                 # Pipeline stages
│   │   ├── stage_analysis.py   #   Stage 1: scenario analysis
│   │   ├── stage_detail.py     #   Stage 2: shot validation
│   │   ├── stage_prompt.py     #   Stage 3: prompt assembly
│   │   ├── stage_render.py     #   Stage 4: ComfyUI rendering
│   │   └── stage_prompt_review.py  # Stage 3.5: editor review
│   │
│   ├── shot_serializer.py      # NEW: JSON read/write + ShotStatus enum
│   ├── shot_manager.py         # NEW: rebuild/regenerate/recreate/checkup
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
│   └── prompt_rules.py         # Prompt rule system
│
├── scripts/                    # Utility scripts
│   └── init_episode_shots.py   # NEW: bootstrap .json from analysis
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
├── config/                     # Configuration (config.json)
├── docs/                       # Documentation
└── static/                     # Static assets
```

## Shot Status Model

Each shot has a `status` field in its `.json` file:

| Status | Description | Action |
|--------|-------------|--------|
| `complete` | Shot is fully done (prompt + image) | Skip |
| `rebuild` | Regenerate prompt only (keep image) | `shot_manager.rebuild_prompt()` |
| `regenerate` | Regenerate image only (keep prompt) | `shot_manager.regenerate_image()` |
| `recreate` | Full recreate: prompt + image | `shot_manager.recreate_shot()` |

### Lifecycle

```
[analysis] → Stage 1-2 → [shots without prompts]
    ↓
Stage 3 (prompt) → [shots with final_prompt, status=complete]
    ↓
Stage 4 (render) → [shots with image, status=complete]
    ↓
Editor review → --checkup → rebuild/regenerate as needed
```

## JSON Shot Structure

Example `shot_001.json`:

```json
{
  "shot_id": "001",
  "status": "complete",
  "location": "Ruined Garage",
  "main_characters": ["Komandante"],
  "enemies": ["hell-dog-white-death"],
  "cinematic_description": "Komandante aims rifle at charging hell-dog from behind cover.",
  "camera": "Above the waist shot",
  "final_prompt": "[Scene Action]: Komandante stands up from behind cover...\n[Character Definitions]: Komandante: Muscular middle-aged man...\n[Composition]: Komandante in foreground, aiming right...\n[Camera]: Above the waist shot\n[Location]: Ruined Garage\n[Style]: Create the image as a black and white line art comic book panel.\n[Lighting]: harsh daylight",
  "generated_image": "shot_001_flux2_terminator_1.png",
  "reference_images": ["Komandante.png"]
}
```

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

| Module | Purpose |
|--------|---------|
| `server.py` | CLI orchestrator — parses args, runs stages 1-4, `--checkhealth`, `--checkup`, `--comfy` |
| `server_utils.py` | Shared utilities: config loading, title/extract helpers, filename sanitization |
| `shot_serializer.py` | JSON read/write, `ShotStatus` enum, migration `.md → .json`, `load_all_shots()` |
| `shot_manager.py` | `rebuild_prompt()`, `regenerate_image()`, `recreate_shot()`, `checkup()`, `healthcheck()` |
| `prompt_builder.py` | 7-block prompt assembly (Scene, Characters, Composition, Camera, Location, Style, Lighting) |
| `prompt_validator.py` | Validation: character coverage, no `character:` prefix, no mixed language, no conflicts |
| `prompt_adapter.py` | Controlled vocabulary (5 shot types), conflict resolution, monster suffix injection, character description filtering by visible body parts |
| `character_registry.py` | Character/monster registry — loads and resolves character descriptions |
| `reference_manager.py` | Character card references — resolves `[[entity_key]]` in prompts |
| `comfy_client.py` | ComfyUI WebSocket client with 600s timeout + retry (3 attempts, exponential backoff), VRAM management, model load/unload |
| `model_unloader.py` | VRAM management — automatic GPU memory cleanup between shots |
| `ai_provider.py` | LLM abstraction layer — unified interface for Gemini / LM Studio providers |
| `director_agent.py` | Director agent for scenario analysis (Stage 1) |
| `canvas_layout.py` | Obsidian Canvas `.canvas` grid generator (6-column layout) |
| `style_loader.py` | Style template loader — reads visual style templates from `prompts/styles/` |
| `prompt_rules.py` | Prompt rule system — loads model-specific rule sets (flux2, sdxl, etc.) |
| `stage_analysis.py` | Stage 1: LLM-driven scenario breakdown → shot list |
| `stage_detail.py` | Stage 2: shot validation, analysis `.md` save |
| `stage_prompt.py` | Stage 3: builds prompts via PromptBuilder, auto-validates |
| `stage_prompt_review.py` | Stage 3.5: editor review file generation with status icons (✅🔧🎨🔄) |
| `stage_render.py` | Stage 4: renders images via ComfyUI, saves `.md` cards + `.json` per shot |
| `lm_studio_client.py` | LM Studio API client — LLM completions + reasoning mode |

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

For canine monsters (`hell-dog`, `hellcat`, `barghest`, `hellhound`, etc.), the adapter appends the suffix:
```
quadrupedal, never humanoid, never anthropomorphic
```
This prevents the model from generating human-animal hybrids.

### Character Description Filtering

Character descriptions are filtered by visible body parts based on shot type:

| Shot Type | Visible Parts |
|-----------|---------------|
| `Close-up` | head, face, neck, shoulders, hair |
| `Medium close-up` | head, face, neck, shoulders, chest, upper torso |
| `Above the waist shot` | head, face, torso, arms, visible equipment |
| `Full body shot` | Full description (no filter) |
| `Wide shot` | Minimal silhouette (build, clothing, equipment only) |

### Character / Monster Filtering

- `filter_characters_for_shot()` — removes ghost characters not in screenplay
- `filter_monsters_for_shot()` — removes monsters not mentioned in screenplay
- `extract_enemies_from_characters()` — converts generic group terms (`"Мутанты"`, `"monsters"`) to specific enemy types (`hell-dog`, `hellcat`)
- `NON_CHARACTER_NAMES` — blacklist of generic enemy group names that LLM sometimes misplaces in `main_characters`

## Shot Status Lifecycle

```
[Initial] → Stage 1-2 → shots created (status defaults to complete)
    ↓
Editor sets status:  rebuild / regenerate / recreate
    ↓
--checkup scans all shots, auto-runs action per status:
    rebuild      → rebuild_prompt()  → status becomes regenerate
    regenerate   → regenerate_image() → status becomes complete
    recreate     → recreate_shot()    → status becomes complete
```
