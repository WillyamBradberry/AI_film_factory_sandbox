# AI Film Factory Sandbox

[![English|112](https://img.shields.io/badge/Language-English-blue)](README.md) [![Русский](https://img.shields.io/badge/Язык-Русский-red)](README.ru.md)

---

## Project Description

AI Film Factory Sandbox is an AI-powered tool for automatically generating comics and script materials. The project enables creating visual elements for stories using neural networks and specialized algorithms.

## Project Structure (after refactoring 06.2026)

```
AI_Film_Factory_Sandbox/
├── drafts/              # Script drafts
├── database/            # Characters and locations database
│   ├── characters/      #   character descriptions, sheets, attachments
│   └── locations/       #   location images
├── shots/               # Generated shots (output)
├── storyboards/         # Storyboards in Obsidian Canvas format
├── prompts/             # Prompt rules and templates for generation
│   ├── model_guides/    #   model-specific rules (FLUX, RealVisXL)
│   ├── styles/          #   style registries
│   └── templates/       #   scene templates
├── pipeline/            # Main application code
│   ├── server.py        # Main server to launch pipeline
│   ├── comfy_client.py  # Client for ComfyUI
│   ├── lm_studio_client.py # Client for LM Studio
│   ├── director_agent.py# Director agent for script analysis
│   ├── prompt_builder.py# Final prompt assembler
│   ├── character_registry.py # Character registry
│   ├── reference_manager.py  # Reference manager
│   └── ...              # Other components
├── tests/               # All tests
├── templates/           # Workflow templates
├── config/              # Configuration files
├── skills/              # Skills and system prompts
│   ├── agents/          #   agent system prompts (director, writer)
│   ├── models/          #   model-specific skills
│   └── shared/          #   shared rules
├── docs/                # Documentation
├── scripts/             # Utility scripts
├── static/              # Static files
└── PROJECT_MATRIX.md    # Description of project structure and key modules
```

## Key Features

- **Automatic script analysis** - Uses LLM to analyze text and create storyboard
- **Image generation** - Creating shots using neural network models (ComfyUI)
- **Character management** - Character card system with descriptions and visual examples
- **Image styling** - Applying style rules for consistent visual style
- **VRAM management** - Automatic GPU memory management for neural networks

## How to Use

1. Prepare a script draft in Markdown format (see `drafts/`)
2. Define characters and their descriptions in `database/characters/`
3. Start the server: `python pipeline/server.py`
4. Call the pipeline with your desired draft
5. Results will be saved to corresponding folders

## System Requirements

- Python 3.8+
- ComfyUI (for image generation)
- LM Studio (for working with LLMs)
- CUDA-compatible GPU (recommended for better performance)

## Architecture

The project consists of several interacting components:

1. **DirectorAgent** - Analyzes script and creates generation plan
2. **ReferenceManager** - Manages references to characters and their descriptions  
3. **ComfyUIClient** - Handles image generation through ComfyUI
4. **LMStudioClient** - Works with LLM neural networks via LM Studio API
5. **PromptBuilder** - Builds prompts for generation based on rules

## Related Files

- `PROJECT_MATRIX.md` - Description of project structure and key modules
- `config/config.json` - Application configuration 
- `config/project_config.json` - Project settings

## License

This project is experimental and has no license.