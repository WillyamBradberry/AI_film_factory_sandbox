### 2. Обновление ShotManager (pipeline/shot_manager.py)
Заменяем старую логику сборки на вызов нового рефактора. Также добавляем метод для ручного сохранения (на случай если нужно сохранить только текст без запуска ИИ).

В shot_manager.py:

``` python

    # ... imports ...
    from pipeline.prompt_refactorer import PromptRefactorer
    from pipeline.shot_serializer import load_shot_json, save_shot_json, ensure_status_field
    import asyncio

class ShotManager:
    def __init__(self, base_dir: str, config: Optional[dict] = None):
        # ... existing init ...
        self.refactorer = PromptRefactorer(base_dir)

    async def rebuild_prompt(self, shot_id: str, episode_folder: str) -> bool:
        """
        NEW LOGIC: AI Refactoring.
        Takes current prompt (or user edits), sends to local LLM for optimization 
        based on model rules and camera context.
        """
        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        
        # 1. Get model info from shot or config
        current_model = "flux2" # Default
        if shot := load_shot_json(shots_dir, shot_id):
            current_model = shot.get("render_pipeline", {}).get("current_model", "flux2")

        # 2. Call the async AI Refactorer
        optimized_prompt = await self.refactorer.refactor_shot_prompt(shot_id, episode_folder, current_model)
        
        if not optimized_prompt:
            print(f"[-] ShotManager: AI Refactoring failed for {shot_id}")
            return False

        # 3. Save result directly to JSON (acting as "Auto-Save")
        self.refactorer.apply_refactored_result(shot_id, episode_folder, optimized_prompt)
        
        # Trigger regeneration immediately after successful refactor
        print(f"[+] ShotManager: Prompt refactored for {shot_id}. Queuing regeneration.")
        return True

    # ... keep regenerate_image and other methods as is ...
```

---

