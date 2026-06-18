
# Task: Create a Technical Specification for Storyboard UI Refactoring

You are a Senior Software Architect and Product Designer.

Your task is NOT to implement code.

Your task is to create a complete technical specification and phased refactoring plan for an existing AI Storyboard Generator system.

The specification must:

- analyze requirements
    
- identify architectural risks
    
- propose improvements if necessary
    
- define data structures
    
- define UI architecture
    
- define frontend/backend responsibilities
    
- define migration strategy from the current implementation
    
- split implementation into small incremental milestones
    

---

# Current Situation

The system already exists.

Current storyboard output is generated as Markdown (.md) files and rendered inside Obsidian.

The generation pipeline already works and includes:

- Story Analysis
    
- Prompt Builder
    
- Prompt Adapter
    
- Image Generation
    
- Regeneration functions
    
- Character database
    
- Scene database
    

The goal is NOT to rewrite the pipeline.

The goal is to refactor the storyboard presentation layer and improve per-shot workflow.

---

# New Storyboard Format

Replace Markdown storyboard pages with an HTML-based application.

The application should be launched in:

```bash
chrome.exe --app
```

mode.

Default storyboard resolution:

```text
1280x720
```

Resolution must be configurable.

---

# Main Storyboard Page

The main page should display a grid layout.

Each tile represents a storyboard shot.

Each tile contains:

- storyboard image preview
    
- shot number
    
- scene name
    

Example:

```text
[Image Preview]

Shot 12
Warehouse Entrance
```

---

# Hover Behavior

When hovering a tile:

display a tooltip containing:

- character names present in the shot
    
- scene metadata
    

Example:

```text
Characters:
John
Kate

Location:
Warehouse
```

---

# Shot Detail View

When a tile is clicked:

open a dedicated shot page.

The shot page should occupy the full application window.

Layout:

```text
+------------------------------------+
|                                    |
|           IMAGE                    |
|                                    |
+----------------------+-------------+
|                      |             |
|                      |  Prompt     |
|                      |  Editor     |
|                      |             |
+----------------------+-------------+
```

---

# Prompt Panel

The right-side panel must contain:

- editable prompt
    
- copy button
    
- save button
    

Prompt editing must not regenerate anything automatically.

Changes are saved separately.

---

# Character Management

Characters are displayed as tags.

Example:

```text
#John
#Kate
#Guard
```

Requirements:

- add character
    
- remove character
    
- character selection via dropdown list
    
- update shot metadata
    

The UI must update the shot manifest without requiring manual file editing.

---

# Regeneration Actions

Replace current Markdown status workflow with action buttons.

Buttons:

|Button|Description|
|---|---|
|rebuild|Regenerate prompt only|
|regenerate|Regenerate image only|
|recreate|Regenerate both prompt and image|

Definitions:

### rebuild

- regenerate prompt
    
- keep current image
    

### regenerate

- regenerate image
    
- keep current prompt
    

### recreate

- regenerate prompt
    
- regenerate image
    

---

# Existing Pipeline Integration

These buttons must call existing regeneration functions.

Do NOT redesign generation logic.

Reuse existing functions whenever possible.

Requirements:

- clear memory before execution if required
    
- execute only for current shot
    
- do not restart full project generation
    
- do not rebuild entire storyboard
    

---

# Model Selection

Before image regeneration:

display radio button selection.

Models:

- Flux2
    
- SDXL
    

The architecture must support adding more models later.

Example:

```text
(o) Flux2
( ) SDXL
```

---

# Style Selection

Before regeneration:

display style selector.

Examples:

- Storyboard
    
- Line Art
    
- Cinematic
    
- Photorealistic
    
- Noir
    
- Anime
    

Architecture must support user-defined styles.

---

# Required Deliverables

Produce:

## 1. Architecture Review

Analyze current requirements.

Identify weaknesses.

Identify hidden risks.

---

## 2. Data Model

Define:

- Shot Manifest structure
    
- Scene structure
    
- Character structure
    
- UI state structure
    

---

## 3. Frontend Architecture

Recommend:

- Framework
    
- Folder structure
    
- State management
    
- Routing
    

---

## 4. Backend Architecture

Define:

- API endpoints
    
- Regeneration workflow
    
- Model selection workflow
    

---

## 5. Migration Plan

Describe how to migrate from:

```text
Markdown Storyboards
```

to

```text
HTML Application
```

without breaking existing functionality.

---

## 6. Implementation Roadmap

Split implementation into small milestones.

Each milestone should:

- have a goal
    
- contain implementation tasks
    
- contain acceptance criteria
    

---

## 7. Future Expansion

The design must remain compatible with future features:

- start frame generation
    
- end frame generation
    
- video generation
    
- character sheets
    
- location sheets
    
- visual bible
    
- multi-model pipelines
    

Provide recommendations for future-proof architecture.