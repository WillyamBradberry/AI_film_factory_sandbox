---

> ✅ **All tasks completed** (2026-06-17). P0–P6 refactoring is fully implemented and deployed.

**Task: Refactor Project Structure + Implement Shot Status System + New CLI Modes**

### 1. Folder Structure Update (User already moved the folder)

- Move shots folder inside storyboard → new path: storyboard/shots
- Update **ALL** paths in the codebase from shots/ to storyboard/shots/

### 2. Changes to Individual Shot Files (shot_N.json or shot_N.md)

For every shot file:

- **Remove** the property final_prompt (no longer needed).
- **Add** new status field: "status": "complete"
  Possible values:
	- complete
	- rebuild (regenerate prompt only)
	- regenerate (regenerate image only)
	- recreate (full recreate: prompt + image)
	  
### 3. New Shot Management Functions

Implement the following functions (preferably in a new or existing shot_manager.py or inside director_agent.py):

- rebuild_prompt(shot_id) — Regenerate only the prompt for a shot when status is rebuild
- regenerate_image(shot_id) — Send request to ComfyUI to regenerate only the image when status is regenerate
- recreate_shot(shot_id) — Fully recreate both prompt and image when status is recreate

### 4. New CLI Arguments for server.py

Add support for these command-line parameters:
python server.py --draft ideas_test      # Use ideas_test.md with higher priority than config file
python server.py --comfy                 # Run only the image generation stage (skip analysis)
python server.py --checkhealth           # Health check: verify "Full Scenario Analysis" and consistency with existing shots
python server.py --checkup               # Check all shots by status and automatically trigger rebuild/regenerate/recreate as needed

### 5. Detailed Requirements

- Update all import paths and file operations to the new storyboard/shots structure.
- When loading/saving shots, handle the new status field.
- --checkhealth should:
    - Check if "Full Scenario Analysis" file exists
    - Compare mentioned shots/locations/characters in the analysis vs actual shot files and report mismatches.
- --checkup should:
    - Scan all shots
    - If status ≠ complete, automatically run the corresponding action (rebuild, regenerate, or recreate)
    - Update the main template / analysis file accordingly.

### 6. Documentation Updates

- Rewrite AI_Film_Factory_Sandbox/PROJECT_MATRIX.md
- Update all running guides / README with the new CLI commands and usage examples.
  
**After finishing, please show me:**

1. Updated server.py (main changes)
2. Example of new shot_001.json structure
3. Updated PROJECT_MATRIX.md (relevant sections)
