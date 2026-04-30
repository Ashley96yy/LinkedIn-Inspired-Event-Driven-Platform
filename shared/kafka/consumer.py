"""
shared/kafka/consumer.py
Blocking Kafka consumer with manual offset commit, idempotency checking,
retry logic (up to 3 attempts), and dead-letter queue routing.
"""

import json
import logging
import signal
from typing import Callable, List, Optional

import mysql.connector
from confluent_kafka import Consumer as ConfluentConsumer, KafkaError

from shared.kafka.config import KAFKA_CONFIG, MYSQL_CONFIG
from shared.kafka.envelope import validate_envelope
from shared.kafka.idempotency import is_duplicate, mark_processed
from shared.kafka.producer import KafkaProducer

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


class KafkaConsumer:
    """
    Blocking poll-loop consumer for a list of topics.

    Handler signature: handler(event: dict, mysql_conn) -> None
    - event is the full deserialized envelope dict
    - mysql_conn is a live MySQL connection (do NOT commit inside the handler)
    - raise any exception to trigger retry / DLQ routing
    - the consumer commits both MySQL and Kafka offset after success

    Usage:
        def handle_app_submitted(event, mysql_conn):
            cursor = mysql_conn.cursor()
            cursor.execute("UPDATE jobs SET applicants_count = applicants_count + 1 WHERE job_id = %s",
                           (event["payload"]["job_id"],))

        consumer = KafkaConsumer(
            topics=["application.submitted"],
            group_id="job-service-app-counter",
            handler=handle_app_submitted,
        )
        consumer.run()
    """

    def __init__(
        self,
        topics: List[str],
        group_id: str,
        handler: Callable[[dict, any], None],
        config: Optional[dict] = None,
    ):
        self.topics = topics
        self.group_id = group_id
        self.handler = handler
        self._running = False
        self._retry_counts: dict = {}  # message key → retry count

        kafka_conf = {
            **(config or KAFKA_CONFIG),
            "group.id": group_id,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
            "max.poll.interval.ms": 300000,
        }
        self._consumer = ConfluentConsumer(kafka_conf)
        self._dlq_producer = KafkaProducer()
        self._mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
        self._mysql_conn.autocommit = False

        # Graceful shutdown on SIGINT / SIGTERM
        signal.signal(signal.SIGINT, lambda s, f: self.shutdown())
        signal.signal(signal.SIGTERM, lambda s, f: self.shutdown())

    def run(self) -> None:
        """Start the blocking poll loop. Exits cleanly on shutdown()."""
        self._running = True
        self._consumer.subscribe(self.topics)
        logger.info(
            "Consumer started — topics: %s group: %s", self.topics, self.group_id
        )

        while self._running:
            msg = self._consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Consumer error: %s", msg.error())
                continue

            self._handle_message(msg)

        self._consumer.close()
        logger.info("Consumer shut down cleanly.")

    def _handle_message(self, msg) -> None:
        logger.debug(
            "Message received: topic=%s partition=%s offset=%s",
            msg.topic(),
            msg.partition(),
            msg.offset(),
        )
        """Deserialize, validate, idempotency-check, call handler, commit."""
        msg_key = f"{msg.topic()}-{msg.partition()}-{msg.offset()}"

        # Deserialize
        try:
            event = json.loads(msg.value().decode("utf-8"))
            validate_envelope(event)
        except Exception as e:
            logger.error(
                "Invalid envelope, sending to DLQ. key=%s error=%s", msg_key, e
            )
            self._send_to_dlq(msg, event={}, reason=str(e))
            self._consumer.commit(message=msg, asynchronous=False)
            return

        idempotency_key = event["idempotency_key"]
        trace_id = event["trace_id"]

        # Idempotency check
        if is_duplicate(idempotency_key, self._mysql_conn):
            logger.info("Duplicate skipped trace=%s key=%s", trace_id, idempotency_key)
            self._consumer.commit(message=msg, asynchronous=False)
            return

        # Retry tracking
        retries = self._retry_counts.get(msg_key, 0)

        try:
            self.handler(event, self._mysql_conn)
            mark_processed(idempotency_key, self._mysql_conn)
            self._mysql_conn.commit()
            self._consumer.commit(message=msg, asynchronous=False)
            self._retry_counts.pop(msg_key, None)
            logger.info("Processed trace=%s topic=%s", trace_id, msg.topic())

        except Exception as e:
            self._mysql_conn.rollback()
            retries += 1
            self._retry_counts[msg_key] = retries

            if retries < MAX_RETRIES:
                logger.warning(
                    "Handler error (attempt %d/%d) trace=%s: %s",
                    retries,
                    MAX_RETRIES,
                    trace_id,
                    e,
                )
                # Do NOT commit offset — Kafka will redeliver
            else:
                logger.error(
                    "Max retries reached trace=%s, sending to DLQ: %s", trace_id, e
                )
                self._send_to_dlq(msg, event, reason=str(e))
                self._consumer.commit(message=msg, asynchronous=False)
                self._retry_counts.pop(msg_key, None)

    def _send_to_dlq(self, msg, event: dict, reason: str) -> None:
        """Route failed message to {topic}.dlq for manual inspection."""
        dlq_topic = f"{msg.topic()}.dlq"
        try:
            self._dlq_producer._producer.produce(
                topic=dlq_topic,
                value=msg.value(),  # forward original bytes
                headers={
                    "failure_reason": reason.encode("utf-8"),
                    "trace_id": event.get("trace_id", "unknown").encode("utf-8"),
                },
            )
            self._dlq_producer._producer.flush(timeout=5.0)
            logger.info("Sent to DLQ topic=%s", dlq_topic)
        except Exception as dlq_err:
            logger.error("Failed to send to DLQ %s: %s", dlq_topic, dlq_err)

    def shutdown(self) -> None:
        """Signal the poll loop to exit on next iteration."""
        logger.info("Shutdown signal received.")
        self._running = False
