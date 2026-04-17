"""
Kafka consumer handlers for the Application Service async workflows.

These handlers are designed to run behind the shared KafkaConsumer. They keep
their business-side MySQL writes small and deterministic, and persist workflow
traces to MongoDB for debugging and demo visibility.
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


def handle_application_submitted(event: dict, mysql_conn) -> None:
    payload = event.get("payload", {})
    application_id = event.get("entity", {}).get("entity_id")
    job_id = payload.get("job_id")
    member_id = payload.get("member_id")

    if not application_id or not job_id or not member_id:
        raise ValueError("application.submitted payload missing required fields")

    cursor = mysql_conn.cursor()
    cursor.execute(
        """
        UPDATE applications
        SET submission_source = COALESCE(submission_source, %s)
        WHERE application_id = %s
        """,
        ("kafka_processed", application_id),
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Application not found for workflow: {application_id}")
        
    cursor.execute(
        "UPDATE jobs SET applicants_count = applicants_count + 1 WHERE job_id = %s",
        (job_id,),
    )
    cursor.close()

    try:
            mongo_db = _get_mongo_db()
            result = mongo_db.application_workflows.update_one(
                {"application_id": application_id},
                {
                    "$set": {
                        "trace_id": event["trace_id"],
                        "job_id": job_id,
                        "member_id": member_id,
                        "last_event_type": event["event_type"],
                        "last_status": payload.get("status", "submitted"),
                        "updated_at": datetime.now(timezone.utc),
                    },
                    "$setOnInsert": {
                        "application_id": application_id,
                        "created_at": datetime.now(timezone.utc),
                    },
                },
                upsert=True,
            )

            result = mongo_db.events.update_one(
                {"idempotency_key": event["idempotency_key"]},
                {"$set": event},
                upsert=True,
            )

    except Exception as e:
        print(f">>> MONGO WRITE FAILED: {e}", flush=True)
        raise

def handle_application_status_updated(event: dict, mysql_conn) -> None:
    payload = event.get("payload", {})
    application_id = event.get("entity", {}).get("entity_id")
    new_status = payload.get("new_status")

    if not application_id or not new_status:
        raise ValueError("application.status.updated payload missing required fields")

    cursor = mysql_conn.cursor()
    cursor.execute(
        "SELECT 1 FROM applications WHERE application_id = %s",
        (application_id,),
    )
    if cursor.fetchone() is None:
        cursor.close()
        raise ValueError(f"Application not found for workflow: {application_id}")
    cursor.close()

    mongo_db = _get_mongo_db()
    mongo_db.application_status_history.update_one(
        {"idempotency_key": event["idempotency_key"]},
        {
            "$set": {
                "trace_id": event["trace_id"],
                "application_id": application_id,
                "old_status": payload.get("old_status"),
                "new_status": new_status,
                "updated_by": payload.get("updated_by"),
                "reason": payload.get("reason"),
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
    mongo_db.application_workflows.update_one(
        {"application_id": application_id},
        {
            "$set": {
                "trace_id": event["trace_id"],
                "last_event_type": event["event_type"],
                "last_status": new_status,
                "updated_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
