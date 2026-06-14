---
version: 1.0
description: User guide for AI Film Factory pipeline.
---

# AI Film Factory — Usage Guide

## Quick Start

### 1. Run the full pipeline

```bash
cd AI_Film_Factory_Sandbox
python -m pipeline.server
```

This reads `config/config.json` for the draft filename and runs all 4 stages.

### 2. Run with a specific draft

Edit `config/config.json`:
```json
{
  "draft_filename": "my_script.md"
}
```

Place your draft in `drafts/my_script.md` and run the pipeline.

---

## QA: Common Tasks

### How do I add a new character?

1. Create a file in `database/characters/descriptions/CHARACTER_NAME-text-description.md`
2. Add YAML frontmatter:
   ```yaml
   ---
   type: "character"
   name: "CHARACTER_NAME"
   ---
   ```
3. Write the visual description below the frontmatter
4. Add a reference image to `database/characters/character-sheet/CHARACTER_NAME.jpeg`

### How do I change the visual style?

Edit `config/config.json`:
```json
{
  "target_style": "Terminator 1"
}
```

Available styles are defined in `prompts/styles_registry.json`.
Style templates are in `prompts/model_guides/`.

### How do I add a new style?

1. Add style definition to `prompts/styles_registry.json`
2. Add style template to `prompts/model_guides/Your_Style.md`

### How do I run only specific stages?

```python
from pipeline.server_utils import load_config
from pipeline.stages.stage_analysis import run_stage_analysis

config = load_config("config")
stage1 = run_stage_analysis(draft_content, config, base_dir)
```

Each stage returns a dict with its results. You can chain them manually.

### How do I load a custom ComfyUI workflow?

```python
from pipeline.comfy_client import ComfyUIClient

# Load from file
wf = ComfyUIClient.load_workflow_from_file("templates/FLUX2 KLEIN 9B STORYBOARD.json")

# Inject values
wf = ComfyUIClient.inject_prompt(wf, "A cinematic shot of...")
wf = ComfyUIClient.inject_model(wf, "flux-2-klein-9b-fp8.safetensors")
wf = ComfyUIClient.inject_seed(wf, 12345)
wf = ComfyUIClient.inject_references(wf, ["/path/to/ref1.png"])
```

### How do I run tests?

```bash
cd AI_Film_Factory_Sandbox
python -m tests.test_workflow_loader
python -m tests.test_stage_analysis
```

---

## Directory Structure

```
AI_Film_Factory_Sandbox/
├── pipeline/           # Core Python modules
│   ├── server.py       # Main orchestrator
│   ├── stages/         # Pipeline stages
│   ├── comfy_client.py # ComfyUI integration
│   ├── prompt_builder.py
│   ├── director_agent.py
│   └── ...
├── skills/             # Agent and model rules (.md)
├── database/           # Character descriptions & sheets
├── drafts/             # Script drafts
├── prompts/            # Style rules & scene templates
├── templates/          # ComfyUI workflow JSONs
├── config/             # Configuration
├── tests/              # Test suite
├── shots/              # Generated output (gitignored)
└── storyboards/        # Canvas files