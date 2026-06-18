"""
Characters API — list available characters from the character registry.

Endpoints:
    GET /api/characters — returns list of all registered characters
"""

import os
import json
import glob
from fastapi import APIRouter
from fastapi.responses import JSONResponse

# Project root detection
PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
)
CHARACTERS_DB_DIR = os.path.join(PROJECT_ROOT, "database", "characters")

router = APIRouter(tags=["characters"])


@router.get("/characters")
async def list_characters():
    """List all registered characters from the character database.

    Scans database/characters/ for .json and .md files.
    Returns a list of character summaries with id, name, and aliases.

    Also scans prompts/styles/ for available style profiles.
    """
    characters = []

    # Load from database/characters/
    if os.path.isdir(CHARACTERS_DB_DIR):
        # Look for .json files first
        json_files = sorted(glob.glob(os.path.join(CHARACTERS_DB_DIR, "*.json")))
        for json_path in json_files:
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                char_id = os.path.splitext(os.path.basename(json_path))[0]
                characters.append({
                    "id": char_id,
                    "name": data.get("name", data.get("id", char_id)),
                    "aliases": data.get("aliases", []),
                    "type": data.get("type", "character"),
                    "description": data.get("description", "")[:200],
                })
            except Exception:
                pass

        # Also scan .md files for character references
        md_files = sorted(glob.glob(os.path.join(CHARACTERS_DB_DIR, "*.md")))
        existing_ids = {c["id"] for c in characters}
        for md_path in md_files:
            char_id = os.path.splitext(os.path.basename(md_path))[0]
            if char_id not in existing_ids:
                characters.append({
                    "id": char_id,
                    "name": char_id.replace("_", " ").title(),
                    "aliases": [],
                    "type": "character",
                    "description": "",
                })

    # Also scan for monster/character files in the characters directory
    # (some projects use characters/ at project root)
    alt_chars_dir = os.path.join(PROJECT_ROOT, "characters")
    if os.path.isdir(alt_chars_dir):
        md_files = sorted(glob.glob(os.path.join(alt_chars_dir, "*.md")))
        existing_ids = {c["id"] for c in characters}
        for md_path in md_files:
            char_id = os.path.splitext(os.path.basename(md_path))[0]
            if char_id not in existing_ids:
                characters.append({
                    "id": char_id,
                    "name": char_id.replace("_", " ").title(),
                    "aliases": [],
                    "type": "character",
                    "description": "",
                })

    return JSONResponse(status_code=200, content=characters)