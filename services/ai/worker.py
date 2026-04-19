"""
Standalone Kafka worker for the AI Service.

Run:
    python -m services.ai.worker

Consumes ai.requests, runs the Hiring Assistant supervisor, publishes ai.results.
"""

# ── Load .env FIRST, before any other imports that read env vars ────────────
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    # Find .env at the repo root (services/ai/worker.py → ../../)
    repo_root = Path(__file__).resolve().parent.parent.parent
    load_dotenv(repo_root / ".env")
except ImportError:
    pass  # python-dotenv not installed — fall back to shell env vars

import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
)

from services.ai.config import AI_CONSUMER_GROUP, AI_REQUESTS_TOPIC  # noqa: E402
from services.ai.consumers import handle_ai_request  # noqa: E402


def run() -> None:
    from shared.kafka.consumer import KafkaConsumer

    # Debug: log which port we're actually using
    mysql_port = os.getenv("MYSQL_PORT", "3306")
    kafka_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    logging.info(
        "AI Worker starting — MySQL port: %s, Kafka: %s", mysql_port, kafka_servers
    )

    consumer = KafkaConsumer(
        topics=[AI_REQUESTS_TOPIC],
        group_id=AI_CONSUMER_GROUP,
        handler=handle_ai_request,
    )
    consumer.run()


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("\nShutdown requested. Exiting cleanly.", file=sys.stderr)
        sys.exit(0)
