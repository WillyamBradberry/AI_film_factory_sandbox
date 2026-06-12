# How This Code Works

## Overview
This is an AI-powered comic creation pipeline that automates the process of converting story drafts into visual storyboard elements. The system integrates with language models and image generation tools to create a complete comic workflow.

## System Architecture

### Core Components

1. **DirectorAgent** (`director_agent.py`)
   - Parses story drafts into structured shot data
   - Extracts cinematic descriptions, characters, actions, scenes
   - Generates shot-level breakdowns for visual representation
   - Outputs JSON-formatted shot data that can be processed by other components

2. **PromptBuilder** (`prompt_builder.py`) 
   - Constructs detailed prompts for image generation
   - Combines cinematic elements with character/monster descriptions
   - Integrates scene templates and location information
   - Builds comprehensive prompts suitable for AI image generators like ComfyUI

3. **CharacterRegistry** (`character_registry.py`)
   - Manages character and monster descriptions from markdown files
   - Supports Cyrillic and Latin name normalization with transliteration
   - Loads descriptions from the database folder structure
   - Provides interfaces to retrieve character/monster information by name

4. **ComfyUI Integration** (`comfy_client.py`, `server.py`)
   - Communicates with ComfyUI for image generation
   - Handles API requests to LM Studio backend 
   - Manages model loading/unloading for efficient resource usage
   - Processes generated images and saves them in appropriate locations

### Data Flow

1. **Input**: Story draft files (in `AI_Film_Factory_Sandbox/01_Drafts/`)
2. **Processing**:
   - DirectorAgent parses the draft into structured shot data
   - CharacterRegistry loads character/monster descriptions
   - PromptBuilder constructs detailed prompts for each shot
3. **Output**: Generated storyboard images and metadata in `AI_Film_Factory_Sandbox/04_Storyboards/`

## Key Interfaces and Interactions

### Main Entry Points

- `server.py`: HTTP API endpoint that serves as the main interface
  - Accepts draft text input 
  - Coordinates the entire pipeline workflow
  - Returns generated storyboard results

### Data Exchange Format

All components communicate using structured data:
- JSON for shot definitions from DirectorAgent
- Markdown files containing character descriptions
- Configuration files in `config.json` and `project_config.json`

### Integration Points

1. **LM Studio API Integration** (`lm_studio_client.py`)
   - Communicates with local language model service 
   - Handles text generation requests
   - Manages API endpoint configurations

2. **ComfyUI Image Generation** (`comfy_client.py`)
   - Sends constructed prompts to ComfyUI for image generation  
   - Receives generated images back from the pipeline
   - Processes image files and saves them appropriately

3. **Model Management** (`model_unloader.py`)
   - Handles loading/unloading of language models
   - Manages memory resources efficiently 
   - Prevents model conflicts during concurrent operations

## File Structure Organization

### Draft Processing Layer
- `AI_Film_Factory_Sandbox/01_Drafts/` - Story draft files
- `director_agent.py` - Draft analysis and shot generation  

### Data Management Layer  
- `AI_Film_Factory_Sandbox/02_Database/Characters/` - Character description markdown files
- `character_registry.py` - Character data management

### Prompt Construction Layer
- `prompt_builder.py` - Prompt generation logic 
- `AI_Film_Factory_Sandbox/05_Prompt_Rules/` - Template and style definitions

### Output Generation Layer
- `AI_Film_Factory_Sandbox/03_Shots/` - Intermediate shot data
- `AI_Film_Factory_Sandbox/04_Storyboards/` - Final storyboard images

## Workflow Process

1. **Input Processing**: User provides story draft text through API endpoint 
2. **Shot Analysis**: DirectorAgent analyzes draft and breaks into cinematic shots
3. **Character Resolution**: CharacterRegistry resolves character names to descriptions  
4. **Prompt Generation**: PromptBuilder constructs detailed prompts for each shot
5. **Image Generation**: ComfyUI generates images based on constructed prompts
6. **Output Compilation**: Results are saved as storyboard files

## Configuration Files

- `config.json`: Core system configuration settings
- `project_config.json`: Project-specific parameters  
- `.env`: Environment variables and API keys

## Testing and Validation

The system includes various test modules:
- `test_prompt_builder.py`: Tests prompt building functionality
- `test_text_gen.py`: Validates text generation components  
- `test_comfy_pipeline.py`: End-to-end pipeline testing
- Component-specific tests for each module

## External Dependencies

- LM Studio API service (local language model backend)
- ComfyUI image generation service 
- Python libraries: requests, json, os, pathlib, etc.