"""
Kafka consumer handlers for the Messaging & Connection Service async workflows.

These handlers run behind the shared KafkaConsumer. They persist workflow
traces to MongoDB for analytics, debugging, and demo visibility, and
update MySQL counters where appropriate.
"""

from datetime import datetime, timezone

from shared.kafka.config import MONGO_DB, MONGO_URI

_mongo_client = None


def _get_mongo_db():
    global _mongo_client
    if _mongo_client is None:
        from pymongo import MongoClient

        _mongo_client = MongoClient(MONGO_URI)
    return _mongo_client[MONGO_DB]


# ---------------------------------------------------------------------------
# message.sent
# ---------------------------------------------------------------------------
def handle_message_sent(event: dict, mysql_conn) -> None:
    """
    Processes a message.sent event.
    - Writes an analytics record to MongoDB ``message_events`` collection.
    - Stores the raw event in ``events`` for audit trail.
    Both writes are idempotent (upsert keyed on idempotency_key).
    """
    payload = event.get("payload", {})
    entity = event.get("entity", {})
    message_id = entity.get("entity_id")
    sender_id = payload.get("sender_id")
    receiver_id = payload.get("receiver_id")

    if not message_id or not sender_id or not receiver_id:
        raise ValueError("message.sent payload missing required fields")

    mongo_db = _get_mongo_db()

    # Analytics / workflow record
    mongo_db.message_events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {
            "$set": {
                "trace_id": event["trace_id"],
                "message_id": message_id,
                "thread_id": payload.get("thread_id"),
                "sender_id": sender_id,
                "receiver_id": receiver_id,
                "message_length": payload.get("message_length"),
                "event_type": event["event_type"],
                "idempotency_key": event["idempotency_key"],
                "updated_at": datetime.now(timezone.utc),
            },
            "$setOnInsert": {
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )

    # Raw event audit
    mongo_db.events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {"$set": event},
        upsert=True,
    )


# ---------------------------------------------------------------------------
# connection.requested
# ---------------------------------------------------------------------------
def handle_connection_requested(event: dict, mysql_conn) -> None:
    """
    Processes a connection.requested event.
    - Writes an analytics record to MongoDB ``connection_events`` collection.
    Idempotent via upsert on idempotency_key.
    """
    payload = event.get("payload", {})
    entity = event.get("entity", {})
    request_id = entity.get("entity_id")
    requester_id = payload.get("requester_id")
    receiver_id = payload.get("receiver_id")

    if not request_id or not requester_id or not receiver_id:
        raise ValueError("connection.requested payload missing required fields")

    # Verify the connection request exists in MySQL
    cursor = mysql_conn.cursor()
    cursor.execute(
        "SELECT 1 FROM connection_requests WHERE request_id = %s",
        (request_id,),
    )
    if cursor.fetchone() is None:
        cursor.close()
        raise ValueError(f"Connection request not found for workflow: {request_id}")
    cursor.close()

    mongo_db = _get_mongo_db()
    mongo_db.connection_events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {
            "$set": {
                "trace_id": event["trace_id"],
                "request_id": request_id,
                "requester_id": requester_id,
                "receiver_id": receiver_id,
                "note": payload.get("note"),
                "event_type": event["event_type"],
                "idempotency_key": event["idempotency_key"],
                "updated_at": datetime.now(timezone.utc),
            },
            "$setOnInsert": {
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )

    # Raw event audit
    mongo_db.events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {"$set": event},
        upsert=True,
    )


# ---------------------------------------------------------------------------
# connection.accepted
# ---------------------------------------------------------------------------
def handle_connection_accepted(event: dict, mysql_conn) -> None:
    """
    Processes a connection.accepted event.
    - Records the acceptance in MongoDB ``connection_events``.
    - Increments ``connections_count`` for both members in MySQL.
    Both writes are idempotent.
    """
    payload = event.get("payload", {})
    entity = event.get("entity", {})
    request_id = entity.get("entity_id")
    requester_id = payload.get("requester_id")
    receiver_id = payload.get("receiver_id")

    if not request_id or not requester_id or not receiver_id:
        raise ValueError("connection.accepted payload missing required fields")

    # Idempotent MySQL update: only bump count if not already processed.
    # We use the idempotency_keys table (handled by the shared consumer),
    # so the handler itself just does the raw update.
    cursor = mysql_conn.cursor()
    cursor.execute(
        """
        UPDATE members
        SET connections_count = connections_count + 1
        WHERE member_id IN (%s, %s)
        """,
        (requester_id, receiver_id),
    )
    cursor.close()

    mongo_db = _get_mongo_db()
    mongo_db.connection_events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {
            "$set": {
                "trace_id": event["trace_id"],
                "request_id": request_id,
                "requester_id": requester_id,
                "receiver_id": receiver_id,
                "accepted_at": payload.get("accepted_at"),
                "event_type": event["event_type"],
                "idempotency_key": event["idempotency_key"],
                "updated_at": datetime.now(timezone.utc),
            },
            "$setOnInsert": {
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )

    # Raw event audit
    mongo_db.events.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {"$set": event},
        upsert=True,
    )
