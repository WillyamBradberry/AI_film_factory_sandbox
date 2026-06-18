"""
Event bus for WebSocket broadcasting.

Maintains a dict of connected WebSocket connections by episode.
Provides broadcast() to send messages to all subscribers of a shot/episode.

Usage:
    from web_app.core import events

    # Register a WebSocket
    events.subscribe(episode, websocket)

    # Broadcast to all subscribers of a shot
    await events.broadcast(shot_id, {"type": "progress", "percent": 50})

    # Unregister on disconnect
    events.unsubscribe(episode, websocket)
"""

import json
from typing import Optional
from fastapi import WebSocket


# Registry: episode -> set of WebSocket connections
_subscribers: dict[str, set[WebSocket]] = {}

# Reverse index: shot_id -> set of episodes (for broadcast)
_shot_to_episodes: dict[str, set[str]] = {}


def subscribe(episode: str, websocket: WebSocket) -> None:
    """Subscribe a WebSocket connection to an episode.

    Args:
        episode: Episode ID (e.g. 'epizod_1').
        websocket: WebSocket connection.
    """
    if episode not in _subscribers:
        _subscribers[episode] = set()
    _subscribers[episode].add(websocket)
    print(f"[+] WS subscribed: {episode} (total: {len(_subscribers[episode])})")


def unsubscribe(episode: str, websocket: WebSocket) -> None:
    """Unsubscribe a WebSocket connection from an episode.

    Args:
        episode: Episode ID.
        websocket: WebSocket connection.
    """
    if episode in _subscribers:
        _subscribers[episode].discard(websocket)
        if not _subscribers[episode]:
            del _subscribers[episode]


def unsubscribe_all(websocket: WebSocket) -> None:
    """Remove a WebSocket from all episode subscriptions.

    Args:
        websocket: WebSocket connection to remove.
    """
    for episode in list(_subscribers.keys()):
        _subscribers[episode].discard(websocket)
        if not _subscribers[episode]:
            del _subscribers[episode]


async def broadcast(shot_id: str, message: dict) -> None:
    """Broadcast a message to all subscribers of a shot's episode.

    The message is sent as JSON to all connected WebSocket clients
    that are subscribed to the episode containing this shot.

    Args:
        shot_id: Shot ID (used to look up episode mapping).
        message: Dict payload to send as JSON.
    """
    # We don't know which episode a shot belongs to from here,
    # so we broadcast to ALL subscribers of ALL episodes.
    # This is the simplest approach — clients filter by shot_id.
    disconnected: list[WebSocket] = []

    for episode, connections in _subscribers.items():
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception:
                disconnected.append(ws)

    # Clean up disconnected clients
    for ws in disconnected:
        unsubscribe_all(ws)


def get_subscriber_count() -> int:
    """Get total number of connected WebSocket clients."""
    return sum(len(conns) for conns in _subscribers.values())


def get_episodes() -> list[str]:
    """Get list of episodes with active subscribers."""
    return list(_subscribers.keys())