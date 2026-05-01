"""
shared/kafka/producer.py
Synchronous Kafka producer using confluent-kafka.
Thread-safe — one instance per service is sufficient.
"""

import json
import logging
from typing import Optional

from confluent_kafka import Producer as ConfluentProducer, KafkaException

from shared.kafka.config import KAFKA_CONFIG
from shared.kafka.envelope import build_envelope, validate_envelope

logger = logging.getLogger(__name__)


class KafkaPublishError(Exception):
    """Raised when a Kafka produce or flush fails. Caught by service handlers to return KAFKA_PUBLISH_FAILED."""

    def __init__(self, topic: str, event_type: str, cause: Exception):
        self.topic = topic
        self.event_type = event_type
        self.cause = cause
        super().__init__(f"Failed to publish '{event_type}' to '{topic}': {cause}")


class KafkaProducer:
    """
    Wraps confluent-kafka Producer with envelope building and error handling.

    Usage:
        producer = KafkaProducer()
        producer.produce_event(
            topic="application.submitted",
            event_type=APPLICATION_SUBMITTED,
            actor_id=member_id,
            entity_type="application",
            entity_id=app_id,
            payload={"job_id": job_id, ...},
        )
    """

    def __init__(self, config: Optional[dict] = None):
        self._producer = ConfluentProducer(config or KAFKA_CONFIG)
        self._last_error: Optional[Exception] = None

    def _delivery_callback(self, err, msg):
        """Called by confluent-kafka after broker acknowledges (or fails)."""
        if err:
            self._last_error = KafkaException(err)
            logger.error("Delivery failed for topic %s: %s", msg.topic(), err)
        else:
            logger.debug(
                "Delivered to %s [%s] @ offset %s",
                msg.topic(),
                msg.partition(),
                msg.offset(),
            )

    def produce_event(
        self,
        topic: str,
        event_type: str,
        actor_id: str,
        entity_type: str,
        entity_id: str,
        payload: dict,
        trace_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        """
        Build envelope, validate, produce to topic, and flush.
        Returns the envelope dict for logging/tracing.
        Raises KafkaPublishError on any failure.
        """
        self._last_error = None

        envelope = build_envelope(
            event_type=event_type,
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload,
            trace_id=trace_id,
            idempotency_key=idempotency_key,
        )
        validate_envelope(envelope)

        try:
            self._producer.produce(
                topic=topic,
                value=json.dumps(envelope).encode("utf-8"),
                on_delivery=self._delivery_callback,
            )
            remaining = self._producer.flush(timeout=5.0)
            if remaining > 0:
                raise KafkaPublishError(
                    topic,
                    event_type,
                    TimeoutError(f"{remaining} message(s) not delivered within 5s"),
                )
            if self._last_error:
                raise KafkaPublishError(topic, event_type, self._last_error)

        except KafkaPublishError:
            raise
        except Exception as e:
            raise KafkaPublishError(topic, event_type, e) from e

        logger.info(
            "Published %s to %s trace=%s", event_type, topic, envelope["trace_id"]
        )
        return envelope

    def publish(self, topic: str, payload: dict) -> None:
        """
        Generic publish method for backward compatibility and outbox sweeping.
        Automatically derives event_type and entity info from payload if possible,
        otherwise uses defaults.
        """
        # Attempt to derive actor and entity from payload for the envelope
        event_type = payload.get("event_type", "unknown.event")
        actor_id = payload.get("requester_id") or payload.get("actor_id") or "system"
        entity_type = payload.get("entity_type", "connection")
        entity_id = (
            payload.get("aggregate_id") or payload.get("request_id") or "unknown"
        )

        # If payload already looks like an envelope, just publish it
        if "event_type" in payload and "actor_id" in payload and "entity" in payload:
            envelope = payload
        else:
            try:
                from shared.kafka.envelope import build_envelope

                envelope = build_envelope(
                    event_type=event_type,
                    actor_id=actor_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    payload=payload,
                )
            except Exception:
                # Fallback to raw payload if envelope building fails
                envelope = payload

        try:
            self._producer.produce(
                topic=topic,
                value=json.dumps(envelope).encode("utf-8"),
                on_delivery=self._delivery_callback,
            )
            self._producer.flush(timeout=5.0)
        except Exception as e:
            logger.error(f"Failed to publish to {topic}: {e}")
            raise

    def close(self):
        """Flush any remaining messages and shut down cleanly."""
        self._producer.flush(timeout=10.0)
