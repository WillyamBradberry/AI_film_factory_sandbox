### 3. Обновление queue.py (web_app/core/queue.py)
Важно: VRAM Management. Для работы с локальным ИИ (LM Studio) нам нужно освободить память, занятую ComfyUI, иначе они будут конфликтовать за VRAM.

В async def _process_task:

``` python
    # ... inside _process_task logic for action "rebuild" ...

                if action == "rebuild":
                    # VRAM PRE-FLIGHT: Free ComfyUI memory so LM Studio can load context
                    print(f"[VRAM] Preparing {action}: Freeing ComfyUI...")
                    await _ensure_comfy_memory_free() 
                    
                    try:
                        success = False
                        if shot_manager:
                            # Use asyncio.to_thread for the async method wrapper or call directly if loop is set up
                            success = await self._run_async_method(shot_manager.rebuild_prompt, shot_id, episode)
                            
                        # VRAM POST-FLIGHT: Free LM Studio to prepare for ComfyUI
                        print(f"[VRAM] Post {action}: Unloading all...")
                        await _vram_postflight() 
                        
                        if success:
                            # Update status to regenerate so image is created from new prompt
                            shot = load_shot_json(shots_dir, shot_id) # reload fresh
                            shot["status"] = "regenerate"
                            save_shot_json(shots_dir, shot)

                    except Exception as e:
                        print(f"[-] Error during rebuild: {e}")
```

---

> (Примечание: _ensure_comfy_memory_free и _vram_postflight уже есть в коде, нужно просто расставить вызовы).