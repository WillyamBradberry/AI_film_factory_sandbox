"""
AI Film Factory Storyboard — FastAPI Web Application.

Provides a web UI for viewing and editing storyboard shots.
Launched via `python pipeline/server.py --app`.

Uses:
    - FastAPI (async, WebSocket native)
    - Uvicorn (ASGI server)
    - Static files from web_app/static/
    - SPA fallback: all non-API routes serve index.html
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from web_app.core.lock import acquire_lock, release_lock
from web_app.core.config import WebConfig
from web_app.core import queue

# API routers (will be implemented in subsequent phases)
from web_app.api import episodes
from web_app.api import shots
from web_app.api import characters
from web_app.api import websocket
from web_app.api import entities


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: acquire lock on startup, release on shutdown."""
    # Startup
    try:
        acquire_lock()
    except RuntimeError as e:
        print(f"[-] {e}")
        print("[-] Exiting.")
        # We need to prevent the server from starting
        # The RuntimeError will propagate through uvicorn
        raise

    # Load config for later use
    config = WebConfig()
    app.state.config = config

    print(f"[+] Web app starting on {config.host}:{config.port}")
    print(f"[+] Default model: {config.default_model}")
    print(f"[+] Default style: {config.default_style}")

    # Set project root from CWD (where user runs the server)
    PROJECT_ROOT = os.path.normpath(os.getcwd())
    app.state.project_root = PROJECT_ROOT
    app.state.shots_base = os.path.join(PROJECT_ROOT, "storyboard", "shots")

    # Initialize and start the async task queue
    # Load the full config for queue init
    import json as _json
    _config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "config.json")
    _full_config = {}
    if os.path.exists(_config_path):
        try:
            with open(_config_path, "r", encoding="utf-8") as _f:
                _full_config = _json.load(_f)
        except Exception as _e:
            print(f"[-] Failed to load config: {_e}")

    queue.init(PROJECT_ROOT if os.path.isdir(PROJECT_ROOT) else os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), _full_config)
    await queue.start_worker()

    yield

    # Shutdown: stop worker, release lock
    await queue.stop_worker()
    release_lock()


# Create FastAPI app
app = FastAPI(
    title="AI Film Factory Storyboard",
    description="Web UI for viewing and editing storyboard shots",
    version="2.0.0",
    lifespan=lifespan,
)

# Determine the absolute path to the static directory
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

# Mount static files
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Thumbnail generation — create thumbnails on first request via dynamic route
import os as _os
from fastapi.responses import FileResponse
from fastapi import Request
import asyncio as _asyncio

SHOTS_DIR = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "storyboard", "shots"))
THUMB_SIZE = (320, 180)

async def _generate_thumbnail(img_path: str, thumb_path: str) -> None:
    """Generate a thumbnail using Pillow if available."""
    try:
        from PIL import Image
    except ImportError:
        # No Pillow — just copy the original as fallback
        import shutil
        shutil.copy2(img_path, thumb_path)
        return
    
    loop = _asyncio.get_event_loop()
    def _generate():
        try:
            img = Image.open(img_path)
            img.thumbnail(THUMB_SIZE, Image.LANCZOS)
            # Convert to RGB if needed (for PNG with alpha)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            img.save(thumb_path, 'JPEG', quality=85)
        except Exception:
            # Fallback: copy original
            import shutil
            shutil.copy2(img_path, thumb_path)
    await loop.run_in_executor(None, _generate)

if _os.path.isdir(SHOTS_DIR):
    from fastapi import HTTPException as _HTTPException
    
    @app.get("/shots-media/{episode:path}/{image_name:path}")
    async def serve_shot_image(episode: str, image_name: str, request: Request):
        """Serve shot images with automatic thumbnail generation."""
        import re
        
        # Determine full path
        full_path = _os.path.normpath(_os.path.join(SHOTS_DIR, episode, image_name))
        
        # Security check: prevent directory traversal
        if not full_path.startswith(_os.path.normpath(SHOTS_DIR)):
            raise _HTTPException(status_code=403, detail="Access denied")
        
        # Check if requesting a thumbnail
        thumb_match = re.match(r'(.+)_thumb\.(jpg|jpeg|png)$', image_name)
        if thumb_match:
            # Thumbnail request — generate if missing
            base_name = thumb_match.group(1)
            # Try common original extensions
            for orig_ext in ['.png', '.jpg', '.jpeg', '.webp']:
                orig_path = _os.path.normpath(_os.path.join(SHOTS_DIR, episode, f"{base_name}{orig_ext}"))
                if _os.path.exists(orig_path):
                    if not _os.path.exists(full_path):
                        await _generate_thumbnail(orig_path, full_path)
                    return FileResponse(full_path)
            
            # If original not found, return 404
            raise _HTTPException(status_code=404, detail="Image not found")
        
        # Regular image request
        if _os.path.exists(full_path) and _os.path.isfile(full_path):
            return FileResponse(full_path)
        
        raise _HTTPException(status_code=404, detail="Image not found")

# API routes
app.include_router(episodes.router, prefix="/api")
app.include_router(shots.router, prefix="/api")
app.include_router(characters.router, prefix="/api")
app.include_router(websocket.router, prefix="/ws")
app.include_router(entities.router, prefix="/api")


@app.get("/api/stylesheet")
async def get_stylesheet():
    """Return parsed style names from stylesheet.md."""
    import re
    
    stylesheet_path = os.path.join(PROJECT_ROOT, "templates", "stylesheet.md")
    if not os.path.exists(stylesheet_path):
        return {"styles": []}
    
    try:
        with open(stylesheet_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Extract style names from [!name]+ patterns
        styles = re.findall(r'\[!([^\]]+)\]\+', content)
        return {"styles": styles}
    except Exception as e:
        return {"styles": [], "error": str(e)}


# SPA fallback: serve index.html for all other non-API routes
@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    """Serve index.html for all non-API routes (SPA mode).

    This allows client-side routing in the frontend.
    """
    # Don't catch API routes (they're handled by routers)
    if full_path.startswith("api/") or full_path.startswith("ws/"):
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=404,
            content={"detail": "Not Found"}
        )

    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)

    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=404,
        content={"detail": "index.html not found"}
    )


# Root endpoint redirects to index.html
@app.get("/")
async def root():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=200,
        content={"message": "AI Film Factory Storyboard API. Serve with --app flag."}
    )