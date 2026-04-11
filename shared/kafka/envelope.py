"""
shared/kafka/envelope.py
Builds and validates the standard Kafka event envelope for all services.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

# ── Event type constants ───────────────────────────────────────────────────────
JOB_VIEWED = "job.viewed"
JOB_SAVED = "job.saved"
APPLICATION_SUBMITTED = "application.submitted"
APPLICATION_STATUS_UPDATED = "application.status.updated"
MESSAGE_SENT = "message.sent"
CONNECTION_REQUESTED = "connection.requested"
CONNECTION_ACCEPTED = "connection.accepted"
AI_REQUESTED = "ai.requested"
AI_COMPLETED = "ai.completed"

ALLOWED_EVENT_TYPES = {
    JOB_VIEWED,
    JOB_SAVED,
    APPLICATION_SUBMITTED,
    APPLICATION_STATUS_UPDATED,
    MESSAGE_SENT,
    CONNECTION_REQUESTED,
    CONNECTION_ACCEPTED,
    AI_REQUESTED,
    AI_COMPLETED,
}

ALLOWED_ENTITY_TYPES = {
    "job",
    "application",
    "thread",
    "connection",
    "message",
    "ai_task",
}

REQUIRED_FIELDS = {
    "event_type",
    "trace_id",
    "timestamp",
    "actor_id",
    "entity",
    "payload",
    "idempotency_key",
}


def build_envelope(
    event_type: str,
    actor_id: str,
    entity_type: str,
    entity_id: str,
    payload: dict,
    trace_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> dict:
    """
    Build a validated Kafka event envelope.
    Auto-generates trace_id and idempotency_key if not provided.
    Raises ValueError if event_type or entity_type is invalid.
    """
    if event_type not in ALLOWED_EVENT_TYPES:
        raise ValueError(
            f"Invalid event_type '{event_type}'. Allowed: {ALLOWED_EVENT_TYPES}"
        )
    if entity_type not in ALLOWED_ENTITY_TYPES:
        raise ValueError(
            f"Invalid entity_type '{entity_type}'. Allowed: {ALLOWED_ENTITY_TYPES}"
        )

    return {
        "event_type": event_type,
        "trace_id": trace_id or str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor_id": actor_id,
        "entity": {
            "entity_type": entity_type,
            "entity_id": entity_id,
        },
        "payload": payload,
        "idempotency_key": idempotency_key or str(uuid.uuid4()),
    }


def validate_envelope(envelope: dict) -> None:
    """
    Validate a Kafka event envelope dict.
    Raises ValueError with a descriptive message if invalid.
    """
    missing = REQUIRED_FIELDS - set(envelope.keys())
    if missing:
        raise ValueError(f"Envelope missing required fields: {missing}")

    if envelope["event_type"] not in ALLOWED_EVENT_TYPES:
        raise ValueError(f"Invalid event_type '{envelope['event_type']}'")

    entity = envelope.get("entity", {})
    if (
        not isinstance(entity, dict)
        or "entity_type" not in entity
        or "entity_id" not in entity
    ):
        raise ValueError(
            "Envelope 'entity' must be a dict with 'entity_type' and 'entity_id'"
        )
