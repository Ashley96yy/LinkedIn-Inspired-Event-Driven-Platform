"""
shared/redis/client.py
Thread-safe Redis client with connection pooling.

Usage:
    from shared.redis.client import get_redis_client
    r = get_redis_client()
    r.set("key", "value", ex=60)
"""

import logging
from typing import Optional

import redis

from shared.redis.config import REDIS_CONFIG

logger = logging.getLogger(__name__)

_pool: Optional[redis.ConnectionPool] = None


def _get_pool() -> redis.ConnectionPool:
    """Lazily create a single connection pool for the process."""
    global _pool
    if _pool is None:
        _pool = redis.ConnectionPool(**REDIS_CONFIG)
        logger.info(
            "Redis pool created → %s:%s/%s",
            REDIS_CONFIG["host"],
            REDIS_CONFIG["port"],
            REDIS_CONFIG["db"],
        )
    return _pool


def get_redis_client() -> redis.Redis:
    """Return a Redis client backed by the shared connection pool."""
    return redis.Redis(connection_pool=_get_pool())


def ping() -> bool:
    """Health check — returns True if Redis is reachable."""
    try:
        return get_redis_client().ping()
    except redis.ConnectionError:
        logger.warning("Redis ping failed — cache will be bypassed")
        return False
