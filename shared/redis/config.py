"""
shared/redis/config.py
Redis connection configuration — reads from environment with docker-compose defaults.

Mirrors the pattern in shared/kafka/config.py so all infrastructure config
is consistently loaded from env vars (and from .env via python-dotenv when
services use it).
"""

import os

# Normalize empty REDIS_PASSWORD to None — .env files commonly set
# REDIS_PASSWORD= (empty), and redis-py would attempt AUTH with an
# empty string, which fails.
_redis_password = os.getenv("REDIS_PASSWORD")
_redis_password = _redis_password or None

REDIS_CONFIG = {
    "host": os.getenv("REDIS_HOST", "127.0.0.1"),
    "port": int(os.getenv("REDIS_PORT", "6380")),
    "db": int(os.getenv("REDIS_DB", "0")),
    "password": _redis_password,
    "decode_responses": True,
    # Socket timeouts ensure cache operations fail fast when Redis is
    # unreachable, preserving the fail-open guarantee.
    "socket_connect_timeout": float(os.getenv("REDIS_SOCKET_CONNECT_TIMEOUT", "1.0")),
    "socket_timeout": float(os.getenv("REDIS_SOCKET_TIMEOUT", "1.0")),
}

# Default TTLs (seconds) — tuned per access pattern.
# Services can override per call; these are the shared baseline.
DEFAULT_TTL = int(os.getenv("REDIS_DEFAULT_TTL", "300"))

TTL = {
    "profile": 300,  # member profile — read-heavy, rarely updated
    "job": 300,  # job detail — read-heavy, changes on edit
    "recruiter": 300,  # recruiter profile — similar to member
    "search": 60,  # search results — short-lived, high churn
    "dashboard": 120,  # dashboards — moderate computation, stale OK
    "count": 120,  # counters (views, connections) — eventually consistent
}
