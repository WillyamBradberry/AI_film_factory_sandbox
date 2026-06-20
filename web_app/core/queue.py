"""
In-memory async task queue for shot processing (rebuild/regenerate/recreate).

Features:
    - Single-threaded async worker loop
    - Processes one task at a time (configurable)
    - Calls existing pipeline functions via asyncio.to_thread
    - Broadcasts progress via events.py
    - VRAM management between tasks (preflight/postflight with ComfyUI)
"""

import asyncio
import os
import subprocess
import sys
from collections import deque
from typing import Optional, Callable

# Ensure project root is on sys.path before any pipeline imports
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from web_app.core import events
from pipeline import shot_serializer
from pipeline.shot_manager import ShotManager


# Globals
task_queue: deque[dict] = deque()
worker_task: Optional[asyncio.Task] = None
lock = asyncio.Lock()
is_running = False
shot_manager: Optional[ShotManager] = None
base_dir = PROJECT_ROOT
config: dict = {}
comfyui_server: str = "http://127.0.0.1:8188"


def init(base_dir_path: str, app_config: dict) -> None:
    """Initialize the queue with project paths and config.

    Args:
        base_dir_path: Project root directory.
        app_config: Full config dict (for web settings).
    """
    global base_dir, config, shot_manager, comfyui_server
    base_dir = base_dir_path
    config = app_config
    shot_manager = ShotManager(base_dir, config)
    # Read ComfyUI server address from config
    comfyui_cfg = app_config.get("comfyui", {})
    if comfyui_cfg:
        host = comfyui_cfg.get("host", "127.0.0.1")
        port = str(comfyui_cfg.get("port", 8188))
        comfyui_server = f"http://{host}:{port}"


async def start_worker() -> None:
    """Start the background worker loop."""
    global worker_task, is_running
    if is_running:
        return
    is_running = True
    worker_task = asyncio.create_task(_worker_loop())
    print("[+] Queue worker started")


async def stop_worker() -> None:
    """Stop the background worker loop."""
    global worker_task, is_running
    is_running = False
    if worker_task:
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass
        worker_task = None
    print("[+] Queue worker stopped")


def enqueue(episode: str, shot_id: str, action: str, params: dict = None) -> str:
    """Add a task to the queue.

    Args:
        episode: Episode folder name.
        shot_id: Shot ID to process.
        action: One of 'rebuild', 'regenerate', 'recreate'.
        params: Optional dict with model, style, force params.

    Returns:
        Status string ('queued' or 'busy').
    """
    for task in task_queue:
        if task["episode"] == episode and task["shot_id"] == shot_id:
            return "already_queued"

    task = {
        "episode": episode,
        "shot_id": shot_id,
        "action": action,
        "params": params or {},
    }
    task_queue.append(task)
    print(f"[+] Queued {action} for {episode}/shot_{shot_id}")
    return "queued"


def get_queue_length() -> int:
    """Get current queue length."""
    return len(task_queue)


async def _worker_loop() -> None:
    """Main worker loop — processes tasks one at a time.

    VRAM management strategy:
      - Before each task: preflight (free ComfyUI VRAM for LM Studio analysis)
      - After each task: postflight (unload models based on which engine was used)
    
    Engine-specific cleanup rules:
      - rebuild: uses LMstudio → only unload ComfyUI models (preserve LMstudio)
      - regenerate: uses ComfyUI → only unload LMstudio models (preserve ComfyUI)
      - recreate: uses both → unload all models
    """
    global is_running

    while is_running:
        if task_queue:
            task = task_queue.popleft()

            # VRAM preflight: prepare compute path for the current task.
            await _prepare_vram_for_task(task["action"])

            try:
                await _process_task(task)
            finally:
                try:
                    # Pass action type to postflight for conditional cleanup
                    await _vram_postflight(task["action"])
                except Exception as e:
                    print(f"[-] VRAM postflight error (non-fatal): {e}")

        else:
            await asyncio.sleep(0.5)


async def _prepare_vram_for_task(action: str) -> None:
    """Prepare VRAM based on task type.

    - regenerate: unload LM Studio models and ensure ComfyUI is ready
    - rebuild: free ComfyUI memory so LM Studio can load
    - recreate: free ComfyUI memory before rebuild; ComfyUI is prepared before regeneration
    """
    if action == 'regenerate':
        await _ensure_lmstudio_models_unloaded()
        await _ensure_comfy_ready()
    elif action == 'recreate':
        await _ensure_comfy_memory_free()
    elif action == 'rebuild':
        # REBUILD uses only LMstudio — no VRAM preparation needed
        await _ensure_comfy_memory_free()
        # pass
    else:
        await _ensure_comfy_memory_free()


async def _ensure_lmstudio_models_unloaded() -> None:
    """Unload LM Studio models before launching or using ComfyUI."""
    try:
        from pipeline.lm_studio_client import LMStudioClient
        from pipeline.model_unloader import ModelUnloader

        lm_studio = LMStudioClient(
            base_url=config.get("lm_studio_api_url", "http://127.0.0.1:1234"),
            launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None,
        )

        if await _run_sync(lm_studio.is_available, 2):
            print("[~] VRAM: LM Studio доступен. Выгружаю модели перед использованием ComfyUI...")
            await asyncio.to_thread(ModelUnloader(lm_studio).free_vram)
    except Exception as e:
        print(f"[-] Failed to unload LM Studio models: {e}")


async def _ensure_comfy_ready() -> None:
    """Ensure ComfyUI is running and its GPU memory is free."""
    try:
        from pipeline.comfy_client import ComfyUIClient

        comfy = ComfyUIClient(
            server_address=comfyui_server,
            comfyui_path=config.get("comfyui_path"),
            auto_start=config.get("auto_start_comfyui", True),
            startup_timeout=int(config.get("comfyui_startup_timeout", 60)),
            launcher_path=config.get("comfyui_launcher_path"),
        )

        if not await _run_sync(comfy.ensure_gpu_free, 30):
            raise RuntimeError("Failed to ensure ComfyUI is available and GPU is free")
    except RuntimeError:
        raise
    except Exception as e:
        print(f"[-] Failed to prepare ComfyUI: {e}")
        raise


async def _ensure_comfy_memory_free() -> None:
    """Free ComfyUI memory if ComfyUI is running, without starting it."""
    try:
        from pipeline.comfy_client import ComfyUIClient

        comfy = ComfyUIClient(server_address=comfyui_server)
        if await _run_sync(comfy.is_available, 5):
            loaded = await _run_sync(comfy.get_loaded_models, 5)
            if loaded:
                print("[~] VRAM: ComfyUI models загружены. Освобождаю перед LM Studio задачей...")
                await _run_sync(comfy.free_memory)
                await asyncio.sleep(1)
    except Exception as e:
        print(f"[-] Failed to free ComfyUI memory: {e}")


async def _vram_postflight(action: str = "rebuild") -> None:
    """VRAM cleanup after processing — engine-specific.

    Args:
        action: The task type that was processed. Determines which engines to unload:
            - 'rebuild': used LMstudio → only unload ComfyUI (preserve LMstudio)
            - 'regenerate': used ComfyUI → only unload LMstudio (preserve ComfyUI)
            - 'recreate': used both → unload all models
    """
    try:
        if action == "rebuild":
            # REBUILD uses only LMstudio — no VRAM cleanup needed.
            # Do NOT touch ComfyUI, do NOT call unload_all().
            print("[~] VRAM (rebuild): пропускаю — Rebuild использует только LMstudio.")
            pass

        elif action == "regenerate":
            # REGENERATE uses ComfyUI — only unload LMstudio models.
            print("[~] VRAM (regenerate): выгружаю только LMstudio модели...")
            from pipeline.lm_studio_client import LMStudioClient
            from pipeline.model_unloader import ModelUnloader

            lm_studio = LMStudioClient(
                base_url=config.get("lm_studio_api_url", "http://127.0.0.1:1234"),
                launch_path=config.get("lm_studio_path") if config.get("auto_start_lm_studio", True) else None,
            )

            available = await _run_sync(lm_studio.is_available, 2)
            if available:
                await asyncio.to_thread(ModelUnloader(lm_studio).free_vram)
                print("[+] VRAM (regenerate): LMstudio модели выгружены.")
            else:
                print("[~] VRAM (regenerate): LMstudio не доступен, пропускаю.")
            # Do NOT unload ComfyUI — it may be needed for next rebuild/recreate

        elif action == "recreate":
            # RECREATE uses both engines → unload everything
            print("[~] VRAM (recreate): выгружаю все модели...")
            from pipeline.comfy_client import ComfyUIClient
            from pipeline.model_unloader import unload_all

            comfy = ComfyUIClient(server_address=comfyui_server)
            loaded = await _run_sync(comfy.get_loaded_models, 5)
            if loaded:
                print(f"[~] VRAM (recreate): {len(loaded)} моделей ComfyUI загружено. Выгружаю...")
                await _run_sync(comfy.free_memory)

            await asyncio.to_thread(unload_all)
            print("[+] VRAM (recreate): Все модели выгружены.")

        else:
            # Unknown action — safe default: unload all
            print(f"[~] VRAM (unknown action '{action}'): выгружаю все модели...")
            from pipeline.comfy_client import ComfyUIClient
            from pipeline.model_unloader import unload_all

            comfy = ComfyUIClient(server_address=comfyui_server)
            loaded = await _run_sync(comfy.get_loaded_models, 5)
            if loaded:
                print(f"[~] VRAM (unknown): {len(loaded)} моделей ComfyUI загружено. Выгружаю...")
                await _run_sync(comfy.free_memory)

            await asyncio.to_thread(unload_all)
            print("[+] VRAM (unknown): Все модели выгружены.")

    except Exception as e:
        print(f"[-] VRAM postflight error for '{action}': {e}")


async def _run_sync(func, *args):
    """Run a synchronous function in the event loop executor."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, func, *args)


async def _process_task(task: dict) -> None:
    """Process a single task from the queue.

    Args:
        task: Task dict with episode, shot_id, action, params.
    """
    episode = task["episode"]
    shot_id = task["shot_id"]
    action = task["action"]
    params = task["params"]

    shots_dir = os.path.join(base_dir, "storyboard", "shots", episode)
    shot = shot_serializer.load_shot_json(shots_dir, shot_id)

    if not shot:
        await events.broadcast(shot_id, {
            "type": "error",
            "shot_id": shot_id,
            "message": f"Shot {shot_id} not found in {episode}"
        })
        return

    print(f"[~] Processing {action} for {episode}/shot_{shot_id}...")

    await events.broadcast(shot_id, {
        "type": "progress",
        "shot_id": shot_id,
        "stage": "stage_b_final",
        "percent": 0,
        "message": f"Starting {action}..."
    })

    success = False
    max_retries = 3

    for attempt in range(max_retries):
        try:
            async with lock:
                if action == "rebuild":
                    print(f"[Queue] Starting rebuild for {episode}/shot_{shot_id}...", flush=True)
                    # Use PromptRefactorer to optimize the prompt instead of rebuild_prompt
                    from pipeline.prompt_refactorer import PromptRefactorer

                    refactorer = PromptRefactorer(base_dir, config)
                    model = params.get("model", config.get("web", {}).get("default_model", "flux2"))
                    print(f"[Queue] Model: {model}, calling refactor_shot_prompt...", flush=True)
                    
                    # Call refactor_shot_prompt (synchronous, runs in thread pool)
                    optimized_prompt = await asyncio.to_thread(
                        refactorer.refactor_shot_prompt, shot_id, episode, model
                    )
                    print(f"[Queue] refactor_shot_prompt returned: {optimized_prompt is not None}", flush=True)

                    if optimized_prompt:
                        # Apply the refactored result to shot.json
                        success = await asyncio.to_thread(
                            refactorer.apply_refactored_result, shot_id, episode, optimized_prompt
                        )
                        if success:
                            print(f"[+] Queue: Rebuild successful. Prompt refactored for {shot_id}.")
                            # Note: REBUILD no longer sets 'regenerate' status.
                            # The prompt is updated in-place; user can manually trigger regeneration.
                        else:
                            print(f"[-] Queue: Failed to apply refactored prompt for {shot_id}.")
                            await events.broadcast(shot_id, {
                                "type": "error",
                                "shot_id": shot_id,
                                "message": f"Rebuild failed: could not save refactored prompt for shot {shot_id}"
                            })
                    else:
                        success = False
                        print(f"[-] Queue: Prompt refactoring failed for {shot_id}.")
                        await events.broadcast(shot_id, {
                            "type": "error",
                            "shot_id": shot_id,
                            "message": "Rebuild failed: LMstudio недоступен или не удалось оптимизировать промпт. Убедитесь, что модель загружена в LMstudio и API включён."
                        })

                elif action == "regenerate":
                    print(f"[Queue] Starting regenerate for {episode}/shot_{shot_id}...", flush=True)
                    model = params.get("model", config.get("web", {}).get("default_model", "flux2"))
                    style = params.get("style", config.get("web", {}).get("default_style", ""))
                    print(f"[Queue] Regenerate params: model={model}, style={style}", flush=True)
                    await events.broadcast(shot_id, {
                        "type": "progress",
                        "shot_id": shot_id,
                        "stage": "stage_b_final",
                        "percent": 10,
                        "message": f"Regenerating with {model}..."
                    })
                    if shot_manager:
                        shot.setdefault("render_pipeline", {})["current_model"] = model
                        shot.setdefault("style", {})["profile_id"] = style
                        shot_serializer.save_shot_json(shots_dir, shot)
                        print(f"[Queue] Calling _regenerate_with_params...", flush=True)
                        success = await asyncio.to_thread(
                            _regenerate_with_params, shot_id, episode, model, style
                        )
                        print(f"[Queue] _regenerate_with_params returned: {success}", flush=True)

                elif action == "recreate":
                    model = params.get("model", config.get("web", {}).get("default_model", "flux2"))
                    style = params.get("style", config.get("web", {}).get("default_style", ""))
                    if shot_manager:
                        shot.setdefault("render_pipeline", {})["current_model"] = model
                        shot.setdefault("style", {})["profile_id"] = style
                        shot_serializer.save_shot_json(shots_dir, shot)
                        success_rebuild = await asyncio.to_thread(
                            shot_manager.rebuild_prompt, shot_id, episode
                        )
                        if success_rebuild:
                            await _ensure_comfy_ready()
                            success = await asyncio.to_thread(
                                _regenerate_with_params, shot_id, episode, model, style
                            )
                        else:
                            success = False

            if success:
                break

        except Exception as e:
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                print(f"[-] Retry {attempt + 1}/{max_retries} for {action} {episode}/shot_{shot_id} after {wait}s: {e}")
                await asyncio.sleep(wait)
            else:
                print(f"[-] Final error for {action} {episode}/shot_{shot_id}: {e}")
                # Reset status on final error
                try:
                    shot = shot_serializer.load_shot_json(shots_dir, shot_id)
                    if shot:
                        shot["status"] = "complete"
                        shot_serializer.save_shot_json(shots_dir, shot)
                except Exception:
                    pass
                success = False

    # Save shot state
    shot = shot_serializer.load_shot_json(shots_dir, shot_id)

    image_file = ""
    if shot:
        stage_b = shot.get("render_pipeline", {}).get("stage_b_final", {})
        image_file = stage_b.get("image_file", shot.get("generated_image", ""))

    if success:
        await events.broadcast(shot_id, {
            "type": "complete",
            "shot_id": shot_id,
            "stage": "stage_b_final",
            "image_url": f"/shots-media/{episode}/{image_file}" if image_file else "",
            "percent": 100
        })
        await events.broadcast(shot_id, {
            "type": "status_change",
            "shot_id": shot_id,
            "status": "complete"
        })
        print(f"[+] {action} complete for {episode}/shot_{shot_id}")
    else:
        await events.broadcast(shot_id, {
            "type": "error",
            "shot_id": shot_id,
            "message": f"{action} failed — check pipeline logs"
        })
        # Reset status in UI banner so it no longer shows "rebuild" etc.
        await events.broadcast(shot_id, {
            "type": "status_change",
            "shot_id": shot_id,
            "status": "complete"
        })
        print(f"[-] {action} failed for {episode}/shot_{shot_id}")


def _regenerate_with_params(shot_id: str, episode: str, model: str, style: str) -> bool:
    """Regenerate image with specific model and style parameters.

    Args:
        shot_id: Shot ID.
        episode: Episode folder.
        model: Model name (e.g. 'flux2').
        style: Style profile ID.

    Returns:
        True if successful.
    """
    print(f"[_regenerate_with_params] Called: shot={shot_id}, model={model}, style={style}", flush=True)
    if not shot_manager:
        print("[_regenerate_with_params] ERROR: shot_manager is None", flush=True)
        return False

    shots_dir = os.path.join(base_dir, "storyboard", "shots", episode)
    shot = shot_serializer.load_shot_json(shots_dir, shot_id)
    if not shot:
        print(f"[_regenerate_with_params] ERROR: shot not found", flush=True)
        return False

    shot.setdefault("render_pipeline", {})["current_model"] = model
    shot.setdefault("style", {})["profile_id"] = style
    shot_serializer.save_shot_json(shots_dir, shot)
    print(f"[_regenerate_with_params] Calling shot_manager.regenerate_image...", flush=True)

    result = shot_manager.regenerate_image(shot_id, episode, model=model, style=style)
    print(f"[_regenerate_with_params] regenerate_image returned: {result}", flush=True)
    return result


async def _unload_models() -> None:
    """Unload all models from GPU when queue is idle."""
    try:
        # First unload via ComfyUI if available
        from pipeline.comfy_client import ComfyUIClient

        comfy = ComfyUIClient(server_address=comfyui_server)
        loaded = await _run_sync(comfy.get_loaded_models, 5)
        if loaded:
            print(f"[~] Idle unload: {len(loaded)} моделей загружено. Выгружаю...")
            await _run_sync(comfy.free_memory)

        # Also unload via pipeline model_unloader
        from pipeline.model_unloader import unload_all
        await asyncio.to_thread(unload_all)
        print("[~] Models unloaded (idle timeout)")
    except Exception as e:
        print(f"[-] Failed to unload models on idle: {e}")
