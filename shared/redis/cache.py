"""
shared/redis/cache.py
Cache-aside wrapper for Redis — the primary API services import.

Provides:
    - cache_get / cache_set / cache_delete   (low-level)
    - cache_invalidate_pattern               (bulk invalidation via SCAN)
    - cache_aside                            (read-through pattern in one call)

All operations are fail-open: if Redis is down, the service falls back to
the database transparently. A cache miss or Redis error is never user-facing.

Usage:
    from shared.redis.cache import cache_aside, cache_delete
    from shared.redis.keys import CacheKey
    from shared.redis.config import TTL

    # Read-through: check cache first, call DB on miss, store result
    profile = cache_aside(
        key=CacheKey.profile(member_id),
        loader=lambda: db.get_member(member_id),
        ttl=TTL["profile"],
    )

    # Invalidate after a write
    cache_delete(CacheKey.profile(member_id))
"""

import json
import logging
from typing import Any, Callable, Optional

import redis

from shared.redis.client import get_redis_client
from shared.redis.config import DEFAULT_TTL

logger = logging.getLogger(__name__)


def cache_get(key: str) -> Optional[Any]:
    """Fetch a JSON-serialized value from cache. Returns None on miss or error."""
    try:
        raw = get_redis_client().get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except (redis.RedisError, json.JSONDecodeError) as exc:
        logger.warning("cache_get(%s) failed: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl: int = DEFAULT_TTL) -> bool:
    """Store a JSON-serializable value in cache with a TTL. Returns True on success."""
    try:
        serialized = json.dumps(value, default=str)
        get_redis_client().setex(key, ttl, serialized)
        return True
    except (redis.RedisError, TypeError) as exc:
        logger.warning("cache_set(%s) failed: %s", key, exc)
        return False


def cache_delete(key: str) -> bool:
    """Delete a single cache key. Returns True if the key existed."""
    try:
        return bool(get_redis_client().delete(key))
    except redis.RedisError as exc:
        logger.warning("cache_delete(%s) failed: %s", key, exc)
        return False


def cache_invalidate_pattern(pattern: str) -> int:
    """
    Delete all keys matching a glob pattern (e.g. "job_search:*").
    Uses SCAN to avoid blocking Redis on large keyspaces.
    Returns the number of keys deleted.
    """
    deleted = 0
    try:
        client = get_redis_client()
        cursor = 0
        while True:
            cursor, keys = client.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                deleted += client.delete(*keys)
            if cursor == 0:
                break
    except redis.RedisError as exc:
        logger.warning("cache_invalidate_pattern(%s) failed: %s", pattern, exc)
    return deleted


def cache_aside(
    key: str,
    loader: Callable[[], Any],
    ttl: int = DEFAULT_TTL,
) -> Any:
    """
    Cache-aside (read-through) pattern:
      1. Try cache → return on hit.
      2. On miss → call loader() to fetch from DB.
      3. Store the result in cache (if not None).
      4. Return the result.

    If Redis is unreachable, transparently falls through to loader().
    """
    cached = cache_get(key)
    if cached is not None:
        logger.debug("cache HIT  %s", key)
        return cached

    logger.debug("cache MISS %s — calling loader", key)
    result = loader()

    if result is not None:
        cache_set(key, result, ttl)

    return result
