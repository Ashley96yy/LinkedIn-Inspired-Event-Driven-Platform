"""
shared/kafka/topic_setup.py
Creates all 9 Kafka topics on startup. Idempotent — skips existing topics.

Usage:
    python -m shared.kafka.topic_setup
"""
import logging
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka.error import KafkaException
from shared.kafka.config import KAFKA_CONFIG

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# topic_name → (partitions, notes)
TOPICS = {
    "job.viewed":                   (3, "High volume — analytics clickstream"),
    "job.saved":                    (1, "Low volume"),
    "application.submitted":        (3, "Medium volume — order per job_id matters"),
    "application.status.updated":   (1, "Low volume"),
    "message.sent":                 (3, "High volume — real-time messaging"),
    "connection.requested":         (1, "Low volume"),
    "connection.accepted":          (1, "Low volume"),
    "ai.requests":                  (1, "Sequential AI processing — keep ordered"),
    "ai.results":                   (1, "Sequential AI results"),
}

REPLICATION_FACTOR = 1  # single broker in dev


def create_topics() -> None:
    admin = AdminClient(KAFKA_CONFIG)

    # Get existing topics to skip
    existing = set(admin.list_topics(timeout=10).topics.keys())
    logger.info("Existing topics: %s", existing or "(none)")

    new_topics = [
        NewTopic(name, num_partitions=partitions, replication_factor=REPLICATION_FACTOR)
        for name, (partitions, _) in TOPICS.items()
        if name not in existing
    ]

    if not new_topics:
        logger.info("All topics already exist — nothing to do.")
        return

    results = admin.create_topics(new_topics)
    for topic, future in results.items():
        try:
            future.result()
            partitions, note = TOPICS[topic]
            logger.info("✓ Created %-35s partitions=%d  # %s", topic, partitions, note)
        except KafkaException as e:
            if "TOPIC_ALREADY_EXISTS" in str(e):
                logger.info("  Skipped (already exists): %s", topic)
            else:
                logger.error("✗ Failed to create %s: %s", topic, e)


if __name__ == "__main__":
    create_topics()
