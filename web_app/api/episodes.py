"""
Episodes API — list available episodes and their shot counts.

Endpoints:
    GET /api/episodes — returns list of episodes with shot counts
"""

import os
import glob
import json
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["episodes"])


@router.get("/episodes")
async def list_episodes(request: Request):
    """List all episodes that have shot files.

    Scans the storyboard/shots/ directory for subdirectories
    containing shot_*.json files.

    Returns:
        List of {episode_id, title, shot_count}
    """
    project_root = request.app.state.project_root
    shots_base = os.path.join(project_root, "storyboard", "shots")

    if not os.path.isdir(shots_base):
        return JSONResponse(status_code=200, content=[])

    episodes = []
    for item in sorted(os.listdir(shots_base)):
        episode_dir = os.path.join(shots_base, item)
        if not os.path.isdir(episode_dir):
            continue

        # Count shot files
        json_files = glob.glob(os.path.join(episode_dir, "shot_*.json"))
        md_files = glob.glob(os.path.join(episode_dir, "shot_*.md"))
        shot_count = max(len(json_files), len(md_files))

        if shot_count > 0:
            # Try to get a title from the first shot
            title = _get_episode_title(episode_dir, item)
            episodes.append({
                "episode_id": item,
                "title": title,
                "shot_count": shot_count,
            })

    return JSONResponse(status_code=200, content=episodes)


def _get_episode_title(episode_dir: str, fallback: str) -> str:
    """Try to extract a human-readable title for an episode.

    Looks for episode_id in shot files, or uses a formatted fallback.

    Args:
        episode_dir: Path to the episode directory.
        fallback: Fallback name if no title found.

    Returns:
        Episode title string.
    """
    # Try to read the first shot's episode_id or title
    json_files = sorted(glob.glob(os.path.join(episode_dir, "shot_*.json")))
    if json_files:
        try:
            with open(json_files[0], "r", encoding="utf-8") as f:
                shot = json.load(f)
            title = shot.get("title", "")
            if title:
                return title
        except Exception:
            pass

    # Format the folder name as a title
    name = fallback.replace("_", " ").replace("-", " ").title()
    return name