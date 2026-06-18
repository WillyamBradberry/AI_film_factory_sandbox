"""
Shots API — CRUD operations for storyboard shots.

Endpoints:
    GET  /api/shots/{episode}              — List all shots for an episode (grid data)
    GET  /api/shot/{episode}/{shot_id}     — Get full shot detail
    PATCH /api/shot/{episode}/{shot_id}/prompt     — Update prompt
    PATCH /api/shot/{episode}/{shot_id}/characters — Update characters
    PATCH /api/shot/{episode}/{shot_id}/metadata   — Update metadata
    PATCH /api/shot/{episode}/{shot_id}/style      — Update style
    POST  /api/shot/{episode}/{shot_id}/approve    — Set state=approved
    POST  /api/shot/{episode}/{shot_id}/archive    — Set state=archived
    POST  /api/shot/{episode}/{shot_id}/rebuild    — Queue rebuild
    POST  /api/shot/{episode}/{shot_id}/regenerate — Queue regenerate
    POST  /api/shot/{episode}/{shot_id}/recreate   — Queue recreate
    POST  /api/batch/regenerate                  — Batch regenerate multiple shots
"""

import os
import json
import glob
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from pipeline.shot_serializer import (
    load_shot_json, load_all_shots, save_shot_json, SCHEMA_VERSION
)

router = APIRouter(tags=["shots"])


# --- Pydantic models for PATCH requests ---

class PromptUpdate(BaseModel):
    edited: str
    active: Optional[str] = "edited"


class CharactersUpdate(BaseModel):
    main_characters: list[str] = []
    enemies: list[str] = []


class MetadataUpdate(BaseModel):
    shot_number: Optional[int] = None
    title: Optional[str] = None
    camera: Optional[str] = None
    lighting: Optional[str] = None
    location: Optional[str] = None
    scene_id: Optional[str] = None


class StyleUpdate(BaseModel):
    profile_id: Optional[str] = None
    override_tags: Optional[str] = None


class ActionParams(BaseModel):
    """Parameters for shot actions (rebuild/regenerate/recreate)."""
    model: Optional[str] = None
    style: Optional[str] = None
    force: bool = False


# --- Helper functions ---

def _get_shots_base(request: Request) -> str:
    """Get the shots base directory from app state."""
    return request.app.state.shots_base


def _get_episode_dir(request: Request, episode: str) -> str:
    """Get the shots directory for an episode."""
    return os.path.join(_get_shots_base(request), episode)


def _load_shot(request: Request, episode: str, shot_id: str) -> dict:
    """Load a shot, raising 404 if not found."""
    shots_dir = _get_episode_dir(request, episode)
    shot = load_shot_json(shots_dir, shot_id)
    if shot is None:
        raise HTTPException(status_code=404, detail=f"Shot {shot_id} not found in {episode}")
    return shot


def _save_shot(request: Request, episode: str, shot: dict) -> None:
    """Save a shot to disk."""
    shots_dir = _get_episode_dir(request, episode)
    save_shot_json(shots_dir, shot)


# --- Endpoints ---

@router.get("/shots/{episode}")
async def list_shots(episode: str, request: Request):
    """List all shots for an episode (grid view data).

    Returns a lightweight list suitable for rendering the storyboard grid.
    """
    shots_dir = _get_episode_dir(request, episode)
    if not os.path.isdir(shots_dir):
        return JSONResponse(status_code=200, content=[])

    project_root = request.app.state.project_root
    shots = load_all_shots(project_root, episode)
    # Sort by shot_number numerically to avoid alphabetical ordering (1, 10, 2, ...).
    shots.sort(key=lambda s: s.get("shot_number", 0) or 0)
    grid_data = []
    for shot in shots:
        entry = {
            "uuid": shot.get("uuid", ""),
            "shot_id": shot.get("shot_id", ""),
            "shot_number": shot.get("shot_number", int(shot.get("shot_id", "0"))),
            "title": shot.get("title", ""),
            "state": shot.get("state", "ready"),
            "status": shot.get("status", "complete"),
            "characters": shot.get("main_characters", []),
            "enemies": shot.get("enemies", []),
            "location": shot.get("location", ""),
            "style": shot.get("style", {}).get("profile_id", "comic_black_white"),
            "model": shot.get("render_pipeline", {}).get("current_model", "flux2"),
        }

        stage_b = shot.get("render_pipeline", {}).get("stage_b_final", {})
        image_file = stage_b.get("image_file", shot.get("generated_image", ""))
        if image_file:
            thumb_rel = f"{_thumb_name(image_file)}"
            thumb_url = f"/shots-media/{episode}/{thumb_rel}"
            # Add cache buster based on actual file mtime so stale thumbnails are never served.
            # When regenerate overwrites the same PNG, thumbnail is rewritten too — this ?v= param changes.
            full_thumb_path = os.path.join(_get_shots_base(request), episode, "output", thumb_rel)
            entry["thumbnail_url"] = _add_cache_buster(thumb_url, full_thumb_path)
        else:
            entry["thumbnail_url"] = ""

        grid_data.append(entry)

    return JSONResponse(status_code=200, content=grid_data)


@router.get("/shot/{episode}/{shot_id}")
async def get_shot_detail(episode: str, shot_id: str, request: Request):
    """Get full shot detail (complete v2 JSON).

    Adds thumbnail_url with mtime-based cache buster so the detail view
    always displays freshly regenerated images without a hard refresh.
    """
    shot = _load_shot(request, episode, shot_id)

    # Ensure thumbnail_url is present with a fresh cache buster.
    stage_b = shot.get("render_pipeline", {}).get("stage_b_final", {})
    image_file = stage_b.get("image_file", shot.get("generated_image", ""))
    if image_file:
        thumb_rel = _thumb_name(image_file)
        thumb_url = f"/shots-media/{episode}/{thumb_rel}"
        full_thumb_path = os.path.join(_get_shots_base(request), episode, "output", thumb_rel)
        shot["thumbnail_url"] = _add_cache_buster(thumb_url, full_thumb_path)

    return JSONResponse(status_code=200, content=shot)


@router.patch("/shot/{episode}/{shot_id}/prompt")
async def update_prompt(episode: str, shot_id: str, update: PromptUpdate, request: Request):
    """Update the prompt for a shot.

    Body: { "edited": "new prompt text", "active": "edited" }
    """
    shot = _load_shot(request, episode, shot_id)

    if "prompt" not in shot:
        shot["prompt"] = {"generated": "", "edited": "", "active": "generated"}

    shot["prompt"]["edited"] = update.edited
    shot["prompt"]["active"] = update.active if update.active in ("generated", "edited") else "edited"

    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content=shot)


@router.patch("/shot/{episode}/{shot_id}/characters")
async def update_characters(episode: str, shot_id: str, update: CharactersUpdate, request: Request):
    """Update the characters for a shot.

    Body: { "main_characters": ["komandante"], "enemies": ["hell-dog"] }
    """
    shot = _load_shot(request, episode, shot_id)

    shot["main_characters"] = update.main_characters
    shot["enemies"] = update.enemies

    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content=shot)


@router.patch("/shot/{episode}/{shot_id}/metadata")
async def update_metadata(episode: str, shot_id: str, update: MetadataUpdate, request: Request):
    """Update metadata fields for a shot.

    Body: { "shot_number": 5, "title": "New Title", "camera": "Close-up" }
    """
    shot = _load_shot(request, episode, shot_id)

    if update.shot_number is not None:
        shot["shot_number"] = update.shot_number
    if update.title is not None:
        shot["title"] = update.title
    if update.camera is not None:
        shot["camera"] = update.camera
    if update.lighting is not None:
        shot["lighting"] = update.lighting
    if update.location is not None:
        shot["location"] = update.location
    if update.scene_id is not None:
        shot["scene_id"] = update.scene_id

    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content=shot)


@router.patch("/shot/{episode}/{shot_id}/style")
async def update_style(episode: str, shot_id: str, update: StyleUpdate, request: Request):
    """Update the style for a shot.

    Body: { "profile_id": "noir", "override_tags": "extra dark" }
    Does NOT trigger regeneration.
    """
    shot = _load_shot(request, episode, shot_id)

    if "style" not in shot:
        shot["style"] = {"profile_id": "comic_black_white", "override_tags": ""}

    if update.profile_id is not None:
        shot["style"]["profile_id"] = update.profile_id
    if update.override_tags is not None:
        shot["style"]["override_tags"] = update.override_tags

    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content=shot)


@router.post("/shot/{episode}/{shot_id}/approve")
async def approve_shot(episode: str, shot_id: str, request: Request):
    """Set shot state to 'approved'."""
    shot = _load_shot(request, episode, shot_id)
    shot["state"] = "approved"
    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content={"status": "approved", "shot_id": shot_id})


@router.post("/shot/{episode}/{shot_id}/archive")
async def archive_shot(episode: str, shot_id: str, request: Request):
    """Set shot state to 'archived'."""
    shot = _load_shot(request, episode, shot_id)
    shot["state"] = "archived"
    _save_shot(request, episode, shot)
    return JSONResponse(status_code=200, content={"status": "archived", "shot_id": shot_id})


@router.post("/shot/{episode}/{shot_id}/rebuild")
async def rebuild_shot(episode: str, shot_id: str, request: Request, force: bool = Query(False)):
    """Queue a rebuild action for a shot.

    Rebuild regenerates the prompt only (keeps existing image).
    Sets shot.status = 'rebuild' before queueing.
    """
    shot = _load_shot(request, episode, shot_id)

    if shot.get("status") not in ("complete", "") and not force:
        raise HTTPException(
            status_code=409,
            detail=f"Shot {shot_id} is currently {shot.get('status')}. Use force=true to override."
        )

    shot["status"] = "rebuild"
    _save_shot(request, episode, shot)

    from web_app.core.queue import enqueue
    result = enqueue(episode, shot_id, "rebuild")

    return JSONResponse(status_code=200, content={
        "task_id": f"task_{shot_id}_{episode}",
        "status": result,
        "action": "rebuild"
    })


@router.post("/shot/{episode}/{shot_id}/regenerate")
async def regenerate_shot(episode: str, shot_id: str, request: Request, params: ActionParams = ActionParams()):
    """Queue a regenerate action for a shot.

    Regenerate regenerates the image only (keeps existing prompt).
    Sets shot.status = 'regenerate' before queueing.

    Body (optional): { "model": "flux2", "style": "comic_black_white", "force": false }
    """
    shot = _load_shot(request, episode, shot_id)

    if shot.get("status") not in ("complete", "") and not params.force:
        raise HTTPException(
            status_code=409,
            detail=f"Shot {shot_id} is currently {shot.get('status')}. Use force=true to override."
        )

    shot["status"] = "regenerate"
    _save_shot(request, episode, shot)

    from web_app.core.queue import enqueue
    result = enqueue(episode, shot_id, "regenerate", {
        "model": params.model or shot.get("render_pipeline", {}).get("current_model", "flux2"),
        "style": params.style or shot.get("style", {}).get("profile_id", "comic_black_white"),
    })

    return JSONResponse(status_code=200, content={
        "task_id": f"task_{shot_id}_{episode}",
        "status": result,
        "action": "regenerate"
    })


@router.post("/shot/{episode}/{shot_id}/recreate")
async def recreate_shot(episode: str, shot_id: str, request: Request, params: ActionParams = ActionParams()):
    """Queue a recreate action for a shot.

    Recreate does a full rebuild (prompt + image).
    Sets shot.status = 'recreate' before queueing.

    Body (optional): { "model": "flux2", "style": "comic_black_white", "force": false }
    """
    shot = _load_shot(request, episode, shot_id)

    if shot.get("status") not in ("complete", "") and not params.force:
        raise HTTPException(
            status_code=409,
            detail=f"Shot {shot_id} is currently {shot.get('status')}. Use force=true to override."
        )

    shot["status"] = "recreate"
    _save_shot(request, episode, shot)

    from web_app.core.queue import enqueue
    result = enqueue(episode, shot_id, "recreate", {
        "model": params.model or shot.get("render_pipeline", {}).get("current_model", "flux2"),
        "style": params.style or shot.get("style", {}).get("profile_id", "comic_black_white"),
    })

    return JSONResponse(status_code=200, content={
        "task_id": f"task_{shot_id}_{episode}",
        "status": result,
        "action": "recreate"
    })


class BatchRegenerateParams(BaseModel):
    """Parameters for batch regenerate action."""
    shot_ids: list[str] = []
    model: Optional[str] = None
    style: Optional[str] = None
    force: bool = False


@router.post("/batch/regenerate")
async def batch_regenerate(request: Request, params: BatchRegenerateParams):
    """Batch regenerate multiple shots.

    Queues individual regenerate tasks for each shot in the list.
    Returns summary of queued tasks.

    Body: { "shot_ids": ["1", "2", "3"], "model": "flux2", "style": "comic_black_white", "force": false }
    """
    episode = request.query_params.get("episode") or ""
    if not episode:
        raise HTTPException(status_code=400, detail="Missing 'episode' query parameter")

    shots_dir = _get_episode_dir(request, episode)
    results = []
    queued_count = 0
    skipped_count = 0

    for shot_id in params.shot_ids:
        shot = load_shot_json(shots_dir, shot_id)
        if not shot:
            skipped_count += 1
            results.append({
                "shot_id": shot_id,
                "status": "skipped",
                "reason": f"Shot {shot_id} not found in {episode}"
            })
            continue

        # Check current status unless force is true
        if shot.get("status") not in ("complete", "") and not params.force:
            skipped_count += 1
            results.append({
                "shot_id": shot_id,
                "status": "skipped",
                "reason": f"Shot {shot_id} is currently {shot.get('status')}"
            })
            continue

        # Update status and queue
        shot["status"] = "regenerate"
        save_shot_json(shots_dir, shot)

        from web_app.core.queue import enqueue
        result = enqueue(episode, shot_id, "regenerate", {
            "model": params.model or shot.get("render_pipeline", {}).get("current_model", "flux2"),
            "style": params.style or shot.get("style", {}).get("profile_id", "comic_black_white"),
        })

        queued_count += 1
        results.append({
            "shot_id": shot_id,
            "status": result,
            "action": "regenerate"
        })

    return JSONResponse(status_code=200, content={
        "total": len(params.shot_ids),
        "queued": queued_count,
        "skipped": skipped_count,
        "details": results
    })


# --- Internal helpers ---

def _thumb_name(image_file: str) -> str:
    """Generate thumbnail filename from image filename.

    e.g. shot_001_final.png → shot_001_thumb.jpg
    """
    base, _ = os.path.splitext(image_file)
    return f"{base}_thumb.jpg"


def _add_cache_buster(url: str, filepath: str) -> str:
    """Add a cache-busting query parameter based on file modification time.

    This prevents the browser from serving stale thumbnails after regeneration.
    """
    if not url or not filepath:
        return url
    try:
        mtime = os.path.getmtime(filepath)
        # Use integer timestamp as cache buster (seconds precision is enough)
        return f"{url}?v={int(mtime)}"
    except OSError:
        # Fallback: no cache buster if file doesn't exist yet
        return url
