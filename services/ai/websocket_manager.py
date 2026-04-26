"""
WebSocket connection manager for streaming AI task progress to the UI.

Architecture (cross-container safe):
  - The AI *worker* container calls `publish_progress(task_id, message)` which
    writes to Redis channel  ai_task:<task_id>.
  - The AI *API* container receives WebSocket connections. For each connection
    it spawns an asyncio task that subscribes to the same Redis channel and
    forwards messages to the client.
  - Because Redis is the bus, the worker and API can live in separate containers
    (or even replicas) without any shared in-process state.

The legacy broadcast_sync() stub is kept for backward compatibility: if
Redis is unavailable it is a no-op, which is safe because the client polls
/ai/tasks/status as a fallback.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import redis.asyncio as aioredis
import redis as sync_redis

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
_REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# ─── Sync client used by the worker (non-async context) ─────────────────────

_sync_redis: sync_redis.Redis | None = None


def _get_sync_redis() -> sync_redis.Redis:
    global _sync_redis
    if _sync_redis is None:
        _sync_redis = sync_redis.Redis(
            host=_REDIS_HOST, port=_REDIS_PORT, decode_responses=True
        )
    return _sync_redis


def publish_progress(task_id: str, message: dict[str, Any]) -> None:
    """
    Called by the Kafka worker (sync context) to publish a progress event.
    Any API container subscribed to this channel will forward it to the client.
    """
    try:
        r = _get_sync_redis()
        r.publish(f"ai_task:{task_id}", json.dumps(message))
    except Exception as e:  # noqa: BLE001
        logger.warning("Redis publish failed for task=%s: %s", task_id, e)


# ─── Async helpers used by the FastAPI WebSocket endpoint ───────────────────


async def forward_redis_to_ws(task_id: str, ws: WebSocket) -> None:
    """
    Subscribe to the Redis channel for task_id and forward each published
    message as JSON to the WebSocket. Returns when the task reaches a
    terminal state or the client disconnects.
    """
    TERMINAL = {"completed", "awaiting_approval", "failed", "cancelled"}
    client = aioredis.Redis(host=_REDIS_HOST, port=_REDIS_PORT, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(f"ai_task:{task_id}")

    try:
        async for raw in pubsub.listen():
            if raw["type"] != "message":
                continue
            try:
                msg = json.loads(raw["data"])
            except (TypeError, json.JSONDecodeError):
                continue

            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001
                break  # Client disconnected

            if msg.get("status") in TERMINAL:
                break
    finally:
        await pubsub.unsubscribe(f"ai_task:{task_id}")
        await client.aclose()


# ─── Legacy sync wrapper (no-op if Redis unavailable) ───────────────────────


def broadcast_sync(task_id: str, message: dict[str, Any]) -> None:
    """
    Backward-compat shim used by supervisor.py (sync context).
    Delegates to publish_progress so the message reaches any subscribed WS.
    """
    publish_progress(task_id, message)
