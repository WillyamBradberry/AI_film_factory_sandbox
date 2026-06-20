# TASK 3: Implement VRAM Management For AI Rebuild

## Context & Goal
**Problem:** When the system performs an "AI Rebuild" (optimizing prompts via LM Studio), it competes for GPU resources with ComfyUI. If both are active simultaneously, this causes Out-Of-Memory (OOM) errors.
**Goal:** Implement strict memory flushing in `web_app/core/queue.py` to ensure the GPU is cleared before loading the LLM and cleared again after the prompt is ready for rendering.

## Requirements

1. **Pre-flight (Before AI Call):**
   - Execute `_ensure_comfy_memory_free()` to unload ComfyUI models.

2. **Execution:**
   - Run `shot_manager.rebuild_prompt(shot_id, episode)`.

3. **Post-flight (After AI Call):**
   - Execute `_vram_postflight()` to dump LLM context and prepare GPU for image generation.

4. **State Management:**
   - If the rebuild succeeds, set the shot status to `regenerate` (so the subsequent queue loop triggers image rendering).

5. **Constraints:**
   - Modify **only** `web_app/core/queue.py`.
   - Do **not** modify frontend files.
   - Do **not** modify `PromptRefactorer` or `ShotManager` core logic.
   - Preserve existing error handling mechanisms.

## Reference Implementation Logic

Insert the following logic into `_process_task` (or equivalent worker method) inside `queue.py`:

```python
    # ... existing imports ...

    async def _process_task(self, task: dict):
        episode = task["episode"]
        shot_id = task["shot_id"]
        action = task["action"]
        
        shots_dir = os.path.join(base_dir, "storyboard", "shots", episode)
        # ... (existing load logic)

        if action == "rebuild":
            print(f"[VRAM Guard] Preparing Rebuild: Emptying ComfyUI GPU resources...")
            
            # 1. PRE-FLIGHT: Free VRAM for LM Studio
            await self._ensure_comfy_memory_free() 

            success = False
            try:
                if shot_manager:
                    print(f"[~] Queue: Calling rebuild_prompt for {shot_id}...")
                    # Call the AI refactor logic (assuming it is async or wrapped)
                    success = await asyncio.to_thread(
                        shot_manager.rebuild_prompt, shot_id, episode
                    )

                if success:
                    print(f"[+] Queue: Rebuild successful. Status set to 'regenerate'.")
                    
            except Exception as e:
                print(f"[-] Queue Execution Error during rebuild task: {e}")
                # Ensure recovery on error even if it fails
                await self._vram_postflight() 
                return

        # 2. POST-FLIGHT: Wipe LLM context / caches to make room for Flux/SDXL
        print(f"[VRAM Guard] Post-Rebuild: Flushing GPU memory...")
        await self._vram_postflight()

        if success:
            # Update status so the next loop iteration triggers image generation
            shot = load_shot_json(shots_dir, shot_id) 
            if shot:
                shot["status"] = "regenerate"
                save_shot_json(shots_dir, shot)
                
            print(f"[+] Queue: Task {shot_id} completed. Ready for regeneration.")

    # ... (rest of existing code)
```

## Deliverables
1. Updated `web_app/core/queue.py`.
2. Verification that LM Studio loads without crashing ComfyUI and vice versa.
3. List of modified files.
