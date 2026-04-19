"""
WebSocket connection manager for streaming AI task progress to the UI.

Keeps a registry of active task_id → list-of-WebSocket connections.
Supervisor calls broadcast() after each step to push updates.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Thread-safe per-task WebSocket connection pool."""

    def __init__(self) -> None:
        self._connections: dict[str, list[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, task_id: str, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._connections.setdefault(task_id, []).append(ws)
        logger.info("WS connected: task_id=%s", task_id)

    async def disconnect(self, task_id: str, ws: WebSocket) -> None:
        async with self._lock:
            if task_id in self._connections:
                try:
                    self._connections[task_id].remove(ws)
                except ValueError:
                    pass
                if not self._connections[task_id]:
                    del self._connections[task_id]
        logger.info("WS disconnected: task_id=%s", task_id)

    async def broadcast(self, task_id: str, message: dict[str, Any]) -> None:
        """Send a JSON message to all connections for a given task_id."""
        async with self._lock:
            conns = list(self._connections.get(task_id, []))

        if not conns:
            return

        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(message)
            except Exception as e:  # noqa: BLE001
                logger.warning("WS send failed (task=%s): %s", task_id, e)
                dead.append(ws)

        # Clean up dead connections
        if dead:
            async with self._lock:
                for ws in dead:
                    if ws in self._connections.get(task_id, []):
                        self._connections[task_id].remove(ws)


# Singleton instance — imported by routes.py and supervisor.py
ws_manager = WebSocketManager()


def broadcast_sync(task_id: str, message: dict[str, Any]) -> None:
    """
    Sync wrapper for supervisor (which runs in a Kafka-consumer thread, not
    an asyncio event loop). Schedules the broadcast on the main loop.
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(
                ws_manager.broadcast(task_id, message), loop
            )
        else:
            # No running loop (e.g., running in standalone worker process) — skip
            logger.debug("No event loop; skipping WS broadcast for task=%s", task_id)
    except RuntimeError:
        # get_event_loop can raise if no loop exists at all
        logger.debug(
            "No event loop available; skipping WS broadcast for task=%s", task_id
        )
