"""
Web-specific configuration loader.

Loads the "web" section from the project's config.json
and provides typed access to web-specific settings.

Usage:
    from web_app.core.config import WebConfig

    config = WebConfig()
    port = config.port
    models = config.available_models
"""

import os
import json
from typing import Optional


# Project root detection (same logic as pipeline/server.py)
PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
DEFAULT_CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


class WebConfig:
    """Typed access to web-specific configuration.

    Loads the "web" section from config.json on init.
    Provides sensible defaults for all fields.
    """

    def __init__(self, config_path: Optional[str] = None):
        self._raw: dict = {}
        self._load(config_path or DEFAULT_CONFIG_PATH)

    def _load(self, config_path: str) -> None:
        """Load configuration from config.json."""
        if not os.path.exists(config_path):
            print(f"[~] [WebConfig] Config not found: {config_path}")
            print("[~] [WebConfig] Using defaults.")
            self._raw = {}
            return

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                full_config = json.load(f)
            self._raw = full_config.get("web", {})
        except Exception as e:
            print(f"[-] [WebConfig] Error loading config: {e}")
            self._raw = {}

    # --- Server ---
    @property
    def port(self) -> int:
        return self._raw.get("port", 8080)

    @property
    def host(self) -> str:
        return self._raw.get("host", "0.0.0.0")

    # --- Display ---
    @property
    def default_resolution(self) -> str:
        return self._raw.get("default_resolution", "1280x720")

    @property
    def theme(self) -> str:
        return self._raw.get("theme", "dark")

    # --- Model & Style ---
    @property
    def default_model(self) -> str:
        return self._raw.get("default_model", "flux2")

    @property
    def default_style(self) -> str:
        return self._raw.get("default_style", "comic_black_white")

    @property
    def available_models(self) -> list[str]:
        return self._raw.get("available_models", ["flux2", "sdxl"])

    # --- Thumbnails ---
    @property
    def thumbnail_size(self) -> tuple[int, int]:
        size = self._raw.get("thumbnail_size", [320, 180])
        return (size[0], size[1]) if len(size) >= 2 else (320, 180)

    # --- Task Queue ---
    @property
    def max_concurrent_tasks(self) -> int:
        return self._raw.get("max_concurrent_tasks", 1)

    @property
    def idle_unload_seconds(self) -> int:
        return self._raw.get("idle_unload_seconds", 60)

    @property
    def comfy_timeout(self) -> int:
        return self._raw.get("comfy_timeout", 600)

    # --- WebSocket ---
    @property
    def ws_heartbeat_interval(self) -> int:
        return self._raw.get("ws_heartbeat_interval", 30)

    # --- Raw access ---
    @property
    def raw(self) -> dict:
        """Return the raw web config dict."""
        return dict(self._raw)

    def get(self, key: str, default=None):
        """Get a raw config value by key."""
        return self._raw.get(key, default)