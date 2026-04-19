"""
services/ai/config.py

Centralized config for the AI Service.
Re-exports DB credentials from shared.kafka.config and adds
AI-specific constants (service port, consumer group, performance targets).
"""

import os

# Re-export shared config so AI service has one source of truth
from shared.kafka.config import (  # noqa: F401  (re-exported for callers)
    KAFKA_CONFIG,
    MYSQL_CONFIG,
    MONGO_URI,
    MONGO_DB,
)

# ── Service-specific constants ──────────────────────────────────────────────
SERVICE_NAME = "ai-service"
SERVICE_PORT = int(os.getenv("AI_SERVICE_PORT", "8005"))

# Kafka
AI_REQUESTS_TOPIC = "ai.requests"
AI_RESULTS_TOPIC = "ai.results"
AI_CONSUMER_GROUP = "ai-service-hiring-assistant"

# spaCy
SPACY_MODEL = os.getenv("SPACY_MODEL", "en_core_web_sm")

# Other services (the Supervisor calls these for job + profile lookups)
PROFILE_SERVICE_URL = os.getenv("PROFILE_SERVICE_URL", "http://localhost:8001")
JOB_SERVICE_URL = os.getenv("JOB_SERVICE_URL", "http://localhost:8002")

# Mongo collection names (centralized to avoid typos)
COLL_RESUME_TEXTS = "resume_texts"
COLL_AI_TASK_TRACES = "ai_task_traces"
COLL_AI_METRICS = "ai_metrics"

# Workflow defaults
DEFAULT_SHORTLIST_SIZE = 10
MAX_CANDIDATES_TO_MATCH = 200  # cap for performance
