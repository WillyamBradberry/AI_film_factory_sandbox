"""
WebSocket API — progress updates for async tasks.

Endpoints:
    WS /ws/progress — subscribe to progress updates for an episode

Protocol:
    Client → Server: { "type": "subscribe", "episode": "epizod_1" }
    Server → Client: { "type": "progress", "shot_id": "001", "percent": 45, ... }
    Server → Client: { "type": "complete", "shot_id": "001", ... }
    Server → Client: { "type": "error", "shot_id": "001", "message": "..." }
"""

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from web_app.core import events

router = APIRouter(tags=["websocket"])


@router.websocket("/progress")
async def websocket_progress(websocket: WebSocket):
    """WebSocket endpoint for progress updates.

    Client connects and sends a subscribe message:
        { "type": "subscribe", "episode": "epizod_1" }

    The server will then send progress/complete/error messages for all shots
    in that episode. Multiple episodes can be subscribed simultaneously.
    """
    await websocket.accept()

    # Track which episodes this client is subscribed to
    subscribed_episodes: set[str] = set()

    try:
        # Send welcome message
        await websocket.send_json({
            "type": "connected",
            "message": "Progress WebSocket connected",
            "version": "2.0"
        })

        # Handle incoming messages
        while True:
            try:
                data = await websocket.receive_text()
                msg = json.loads(data)

                if msg.get("type") == "subscribe":
                    episode = msg.get("episode", "")
                    if episode:
                        subscribed_episodes.add(episode)
                        events.subscribe(episode, websocket)
                        await websocket.send_json({
                            "type": "subscribed",
                            "episode": episode,
                            "message": f"Subscribed to {episode}"
                        })

                elif msg.get("type") == "unsubscribe":
                    episode = msg.get("episode", "")
                    if episode in subscribed_episodes:
                        subscribed_episodes.discard(episode)
                        events.unsubscribe(episode, websocket)
                        await websocket.send_json({
                            "type": "unsubscribed",
                            "episode": episode
                        })

                elif msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON"
                })
            except WebSocketDisconnect:
                break

    except Exception as e:
        print(f"[-] WebSocket error: {e}")
    finally:
        # Cleanup: unsubscribe from all episodes
        for episode in subscribed_episodes:
            events.unsubscribe(episode, websocket)
        events.unsubscribe_all(websocket)
        try:
            await websocket.close()
        except Exception:
            pass