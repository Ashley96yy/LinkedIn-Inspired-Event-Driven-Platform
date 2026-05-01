import json
import logging
import threading
import time
import uuid

import mysql.connector

from shared.kafka.config import MYSQL_CONFIG
from shared.kafka.producer import KafkaProducer

logger = logging.getLogger(__name__)


def save_outbox_event(
    cursor, aggregate_type: str, aggregate_id: str, event_type: str, payload: dict
) -> None:
    """Save an event to the outbox table within the current database transaction."""
    event_id = str(uuid.uuid4())
    cursor.execute(
        """
        INSERT INTO outbox_events (
            event_id, aggregate_type, aggregate_id, event_type, payload
        ) VALUES (%s, %s, %s, %s, %s)
        """,
        (event_id, aggregate_type, aggregate_id, event_type, json.dumps(payload)),
    )


def _sweep_outbox(producer: KafkaProducer):
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)
        # Select unpublished events, lock them for update
        cursor.execute(
            "SELECT * FROM outbox_events WHERE published_at IS NULL ORDER BY created_at ASC LIMIT 100 FOR UPDATE SKIP LOCKED"
        )
        rows = cursor.fetchall()
        if not rows:
            return

        for row in rows:
            try:
                if isinstance(row["payload"], str):
                    payload = json.loads(row["payload"])
                else:
                    payload = row["payload"]
            except (TypeError, json.JSONDecodeError):
                payload = row["payload"]

            # Fire event to Kafka
            from shared.events.event_types import TOPIC_FOR_EVENT

            topic = TOPIC_FOR_EVENT.get(row["event_type"], row["event_type"])
            producer.publish(topic, payload)

            # Mark as published
            cursor.execute(
                "UPDATE outbox_events SET published_at = CURRENT_TIMESTAMP WHERE event_id = %s",
                (row["event_id"],),
            )

        conn.commit()
    except Exception as e:
        logger.error(f"Error sweeping outbox: {e}")
        conn.rollback()
    finally:
        if conn.is_connected():
            conn.close()


def run_outbox_sweeper_loop(interval_seconds: int = 2):
    """Run the outbox sweeper indefinitely."""
    producer = KafkaProducer()
    while True:
        try:
            _sweep_outbox(producer)
        except Exception as e:
            logger.error(f"Unhandled error in outbox sweeper: {e}")
        time.sleep(interval_seconds)


def start_outbox_sweeper_thread(interval_seconds: int = 2):
    """Start the outbox sweeper in a background daemon thread."""
    thread = threading.Thread(
        target=run_outbox_sweeper_loop, args=(interval_seconds,), daemon=True
    )
    thread.start()
    return thread
