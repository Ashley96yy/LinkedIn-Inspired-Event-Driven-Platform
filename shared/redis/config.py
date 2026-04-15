"""
shared/redis/config.py
Redis connection configuration — reads from environment with docker-compose defaults.

Mirrors the pattern in shared/kafka/config.py so all infrastructure config
is consistently loaded from env vars (and from .env via python-dotenv when
services use it).
"""

import os

REDIS_CONFIG = {
    "host": os.getenv("REDIS_HOST", "127.0.0.1"),
    "port": int(os.getenv("REDIS_PORT", "6380")),
    "db": int(os.getenv("REDIS_DB", "0")),
    "password": os.getenv("REDIS_PASSWORD", None),
    "decode_responses": True,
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
