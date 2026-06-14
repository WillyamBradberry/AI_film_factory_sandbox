---
version: 1.0
description: Architecture specification after refactoring.
---

# Refactoring Specification

## Overview

The codebase was restructured from a monolithic `app/` directory into a modular architecture with clear separation of concerns.

## Key Changes

### 1. Directory Structure

**Before:** `app/` contained everything (pipeline, skills, templates, tests, docs)

**After:** Flat structure at project root:
```
AI_Film_Factory_Sandbox/
├── pipeline/           # Python modules
├── pipeline/stages/    # Pipeline stages (new)
├── skills/             # Agent/model rules
├── database/           # Characters, descriptions
├── drafts/             # Scripts
├── prompts/            # Styles, templates
├── templates/          # ComfyUI workflows
├── config/             # Configuration
├── tests/              # Tests
├── docs/               # Documentation
└── scripts/            # Utilities
```

### 2. Pipeline Stages

The monolithic `server.py` was split into 4 independent stages:

| Stage | Module | Responsibility |
|-------|--------|---------------|
| 1 | `stage_analysis.py` | Read draft, analyze with DirectorAgent |
| 2 | `stage_detail.py` | Validate shots, save analysis .md |
| 3 | `stage_prompt.py` | Build final prompts via PromptBuilder |
| 4 | `stage_render.py` | Generate images via ComfyUI |

`server.py` is now an orchestrator that calls these 4 stages sequentially.

### 3. External Prompts

All system prompts for LLM agents were moved from hardcoded Python strings to external `.md` files:

- `skills/agents/director/system_prompt.md`
- `skills/agents/director/prompt_format.md`
- `skills/agents/director/json_format.md` (new)
- `skills/agents/director/storyboard_rules.md` (new)
- `skills/shared/no_reasoning.md`
- `skills/shared/output_rules.md`
- `skills/shared/json_rules.md`

### 4. ComfyUI Workflow Support

`comfy_client.py` now supports:
- Loading workflows from `.json` files (both UI and API format)
- Dynamic injection of prompts, models, seeds
- Dynamic addition of LoadImage nodes for character references

### 5. Shared Utilities

`server_utils.py` centralizes:
- `extract_title_from_draft()`
- `extract_episode_number()`
- `sanitize_filename()`
- `is_valid_shot()`
- `normalize_shots()`
- `save_full_analysis_md()`
- `draft_name_to_analysis_filename()`
- `next_try_suffix()`

## Contracts Between Stages

Each stage receives its required data as arguments and returns a dict:

```python
# Stage 1
result = run_stage_analysis(draft_content, config, base_dir)
# Returns: {shots_list, title, episode_num, episode_folder, canvas_name, draft_filename}

# Stage 2
result = run_stage_detail(shots_list, title, episode_folder, draft_filename, base_dir)
# Returns: {shots_list, analysis_path}

# Stage 3
result = run_stage_prompt(shots_list, config, base_dir)
# Returns: {shots_list} (enriched with final_prompt, reference_images)

# Stage 4
result = run_stage_render(shots_list, config, base_dir, episode_folder, canvas_name, draft_filename)
# Returns: {shots_list, canvas_path, analysis_rel_path, actual_filenames}