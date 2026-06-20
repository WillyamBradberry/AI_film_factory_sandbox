# BLOCK 2: Integrate with `pipeline/shot_manager.py`

## Goal

Update the prompt generation controller inside `pipeline/shot_manager.py` to route all "rebuild" tasks through the newly created `PromptRefactorer` instead of the old tag gluing workflow.

## Step-by-Step Task for Agent

1. Open `pipeline/shot_manager.py`.
2. Import `PromptRefactorer` from `pipeline.prompt_refactorer`.
3. Locate `rebuild_prompt(self, shot_id: str, episode_folder: str)` (or its active equivalent).
4. Refactor it into an asynchronous method that:
    - Loads the target `shot.json` file.
    - Extracts the active generator model target (e.g., `"flux2"` or `"sdxl"`).
    - Calls the `PromptRefactorer.refactor_shot_prompt` method.
    - Saves the updated output text directly back into the shot structure under `prompt["generated"]` and sets `prompt["active"] = "generated"`.
    - Forces the shot status to `"regenerate"` to trigger a fresh graphics render on the next queue process.

## Reference Code Template

```python
    # Ensure import is placed at the top of pipeline/shot_manager.py
    from pipeline.prompt_refactorer import PromptRefactorer

    # ... inside ShotManager class ...

    def __init__(self, base_dir: str, config: Optional[dict] = None):
        # ... existing initializations ...
        self.refactorer = PromptRefactorer(base_dir)

    async def rebuild_prompt(self, shot_id: str, episode_folder: str) -> bool:
        """
        Asynchronously parses the current shot configuration, adapts 
        its text via prompt refactorer, and updates shot storage.
        """
        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        shot_data = self.load_shot_json(shots_dir, shot_id)
        if not shot_data:
            print(f"[-] ShotManager: Failed to load shot metadata for {shot_id}")
            return False

        # Determine target pipeline model (fallback to flux2)
        current_model = shot_data.get("render_pipeline", {}).get("current_model", "flux2")

        # Execute AI Refactoring
        optimized_prompt = await self.refactorer.refactor_shot_prompt(shot_data, current_model)
        if not optimized_prompt:
            print(f"[-] ShotManager: Prompt refactoring returned empty for {shot_id}")
            return False

        # Apply structural changes to prompt object
        if "prompt" not in shot_data:
            shot_data["prompt"] = {}

        shot_data["prompt"]["generated"] = optimized_prompt
        shot_data["prompt"]["active"] = "generated"
        shot_data["status"] = "regenerate" # Queue for rendering automatically

        # Save back to shot.json
        self.save_shot_json(shots_dir, shot_data)
        print(f"[+] ShotManager: Shot {shot_id} successfully rebuilt for {current_model}.")
        return True
```

## BLOCK: CONSTRAINTS

**Strictly adhere to the following rules during implementation:**

1.  **Scope of Changes:**
    *   ✅ Allowed: Modifying `pipeline/shot_manager.py`.
    *   ✅ Allowed: Creating a new file `pipeline/prompt_refactorer.py` (or adding logic to an existing one).
    *   ❌ FORBIDDEN: Changing `web_app/core/queue.py`. It manages VRAM and the task queue — its logic must remain invisible to the new code.
    *   ❌ FORBIDDEN: Touching Frontend (`detail.js`, `index.html`). Buttons are already created; we only answer for their correct backend response.

2.  **Backward Compatibility:**
    *   Method signatures must remain compatible with existing calls. Do not break current imports.
    *   If AI refactoring fails or returns an error -> return `False` instead of raising unhandled exceptions (crashes).

3.  **Data Integrity (JSON Schema):**
    *   The AI result must be written exclusively to the field `shot["prompt"]["generated"]`.
    *   The `active` flag must switch to `"generated"` so that the UI displays the optimized text upon update.

4.  **Asynchronicity:**
    *   The method `rebuild_prompt` must be implemented as `async def`, as it awaits a response from the local LLM (HTTP request).
