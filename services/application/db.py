"""
Database access layer for the Application Service.
Handles MySQL reads/writes for job applications and MongoDB note storage.
"""

import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from mysql.connector import IntegrityError, pooling
from mysql.connector.errors import PoolError

from shared.kafka.config import MONGO_DB, MONGO_URI, MYSQL_CONFIG
from shared.kafka.outbox import save_outbox_event
from shared.events.event_types import EventType, EntityType

_mongo_client = None


def _kafka_enabled() -> bool:
    return os.getenv("KAFKA_ENABLED", "true").lower() == "true"


_pool = pooling.MySQLConnectionPool(
    pool_name="application_service_pool",
    pool_size=int(os.environ.get("MYSQL_POOL_SIZE", "20")),
    pool_reset_session=False,
    **MYSQL_CONFIG,
)


def get_connection():
    # MySQLConnectionPool is non-blocking by default; under burst load this can
    # raise PoolError immediately. Retry briefly to smooth transient spikes.
    attempts = int(os.getenv("MYSQL_POOL_GET_ATTEMPTS", "5"))
    sleep_ms = int(os.getenv("MYSQL_POOL_GET_SLEEP_MS", "20"))
    for idx in range(max(1, attempts)):
        try:
            return _pool.get_connection()
        except PoolError:
            if idx == attempts - 1:
                raise
            time.sleep(max(0, sleep_ms) / 1000.0)


def _get_mongo_db():
    global _mongo_client
    if _mongo_client is None:
        from pymongo import MongoClient

        _mongo_client = MongoClient(MONGO_URI)
    return _mongo_client[MONGO_DB]


def _row_to_dict(row: tuple, cursor) -> dict:
    columns = [desc[0] for desc in cursor.description]
    data = dict(zip(columns, row))
    if isinstance(data.get("answers"), str):
        data["answers"] = json.loads(data["answers"])
    if data.get("created_at") is not None:
        data["application_datetime"] = str(data["created_at"])
    if data.get("updated_at") is not None:
        data["updated_at"] = str(data["updated_at"])
    data.pop("created_at", None)
    return data


def _ensure_job_open(cursor, job_id: str) -> None:
    cursor.execute("SELECT status FROM jobs WHERE job_id = %s", (job_id,))
    row = cursor.fetchone()
    if row is None:
        raise LookupError("Job not found")
    if row[0] != "open":
        raise ValueError("Cannot apply to a closed job")


def _ensure_member_exists(cursor, member_id: str) -> None:
    cursor.execute("SELECT 1 FROM members WHERE member_id = %s", (member_id,))
    if cursor.fetchone() is None:
        raise LookupError("Member not found")


def submit_application(data: dict) -> dict:
    application_id = str(uuid.uuid4())
    conn = get_connection()
    try:
        cursor = conn.cursor()
        _ensure_job_open(cursor, data["job_id"])
        _ensure_member_exists(cursor, data["member_id"])
        cursor.execute(
            """
            INSERT INTO applications (
                application_id,
                job_id,
                member_id,
                status,
                resume_ref,
                resume_text,
                cover_letter,
                answers,
                idempotency_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                application_id,
                data["job_id"],
                data["member_id"],
                "submitted",
                data.get("resume_ref"),
                data.get("resume_text"),
                data.get("cover_letter"),
                json.dumps(data.get("answers")) if data.get("answers") else None,
                data.get("idempotency_key"),
            ),
        )
        # Increment applicants_count directly on submit so the count is
        # immediately accurate without waiting for the Kafka consumer.
        cursor.execute(
            "UPDATE jobs SET applicants_count = applicants_count + 1 WHERE job_id = %s",
            (data["job_id"],),
        )

        if _kafka_enabled():
            save_outbox_event(
                cursor=cursor,
                aggregate_type=EntityType.APPLICATION,
                aggregate_id=application_id,
                event_type=EventType.APPLICATION_SUBMITTED,
                payload={
                    "job_id": data["job_id"],
                    "member_id": data["member_id"],
                    "resume_ref": data.get("resume_ref"),
                },
            )
        conn.commit()

        # Invalidate Redis cache so the updated applicants_count is served
        # immediately on the next /jobs/get call.
        try:
            from shared.redis.cache import cache_delete
            from shared.redis.keys import CacheKey
            cache_delete(CacheKey.job(data["job_id"]))
        except Exception as cache_err:
            pass  # Non-fatal: stale cache will expire naturally
    except IntegrityError as e:
        conn.rollback()
        msg = str(e)
        if (
            "uq_applications_job_member" in msg
            or "Duplicate entry" in msg
            or "uq_applications_idempotency_key" in msg
        ):
            idem_key = data.get("idempotency_key")
            if idem_key:
                conn_retry = get_connection()
                try:
                    cursor_retry = conn_retry.cursor()
                    cursor_retry.execute(
                        "SELECT application_id, status FROM applications WHERE idempotency_key = %s",
                        (idem_key,),
                    )
                    row = cursor_retry.fetchone()
                    if row:
                        return {"application_id": row[0], "status": row[1]}
                    # Fallback: dedup by the actual unique-constraint columns.
                    # Under concurrent submits, the row may exist with a different idem_key.
                    cursor_retry.execute(
                        "SELECT application_id, status FROM applications WHERE job_id = %s AND member_id = %s LIMIT 1",
                        (data["job_id"], data["member_id"]),
                    )
                    row = cursor_retry.fetchone()
                    if row:
                        return {"application_id": row[0], "status": row[1]}
                finally:
                    conn_retry.close()

            if "uq_applications_idempotency_key" in msg:
                raise ValueError("Duplicate idempotency key") from e
            raise ValueError("Duplicate application for the same job") from e
        raise
    finally:
        conn.close()

    # Return directly to avoid an immediate extra DB roundtrip/connection under load.
    return {"application_id": application_id, "status": "submitted"}


def get_application(application_id: str) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM applications WHERE application_id = %s",
            (application_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return _row_to_dict(row, cursor)
    finally:
        conn.close()


def list_applications_by_job(job_id: str, page: int, page_size: int) -> dict:
    offset = (page - 1) * page_size
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM applications WHERE job_id = %s", (job_id,))
        total = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT * FROM applications
            WHERE job_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (job_id, page_size, offset),
        )
        items = [_row_to_dict(row, cursor) for row in cursor.fetchall()]
        return {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
        }
    finally:
        conn.close()


def list_applications_by_member(member_id: str, page: int, page_size: int) -> dict:
    offset = (page - 1) * page_size
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM applications WHERE member_id = %s",
            (member_id,),
        )
        total = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT * FROM applications
            WHERE member_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (member_id, page_size, offset),
        )
        items = [_row_to_dict(row, cursor) for row in cursor.fetchall()]
        return {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
        }
    finally:
        conn.close()


def update_application_status(
    application_id: str,
    status: str,
    updated_by: str,
    reason: Optional[str] = None,
) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT status FROM applications WHERE application_id = %s",
            (application_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        old_status = row[0]

        cursor.execute(
            "SELECT 1 FROM recruiters WHERE recruiter_id = %s",
            (updated_by,),
        )
        if cursor.fetchone() is None:
            raise LookupError("Recruiter not found")

        allowed_transitions = {
            "submitted": {"under_review", "rejected"},
            "under_review": {"shortlisted", "rejected", "hired"},
            "shortlisted": {"hired", "rejected"},
            "rejected": set(),
            "hired": set(),
        }
        if status not in allowed_transitions.get(old_status, set()):
            raise ValueError(f"Invalid status transition: {old_status} -> {status}")

        cursor.execute(
            """
            UPDATE applications
            SET status = %s
            WHERE application_id = %s
            """,
            (status, application_id),
        )

        if _kafka_enabled():
            save_outbox_event(
                cursor=cursor,
                aggregate_type=EntityType.APPLICATION,
                aggregate_id=application_id,
                event_type=EventType.APPLICATION_STATUS_UPDATED,
                payload={
                    "job_id": "resolved_by_consumer",
                    "member_id": "resolved_by_consumer",
                    "old_status": old_status,
                    "new_status": status,
                    "reason": reason,
                    "recruiter_id": updated_by,
                },
            )

        conn.commit()

        if reason:
            _get_mongo_db().application_notes.insert_one(
                {
                    "note_id": str(uuid.uuid4()),
                    "application_id": application_id,
                    "recruiter_id": updated_by,
                    "note": reason,
                    "note_type": "status_reason",
                    "created_at": datetime.now(timezone.utc),
                }
            )

        return {
            "application_id": application_id,
            "old_status": old_status,
            "new_status": status,
            "updated": True,
        }
    finally:
        conn.close()


def add_application_note(application_id: str, recruiter_id: str, note: str) -> dict:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM applications WHERE application_id = %s",
            (application_id,),
        )
        if cursor.fetchone() is None:
            raise LookupError("Application not found")

        cursor.execute(
            "SELECT 1 FROM recruiters WHERE recruiter_id = %s",
            (recruiter_id,),
        )
        if cursor.fetchone() is None:
            raise LookupError("Recruiter not found")
    finally:
        conn.close()

    _get_mongo_db().application_notes.insert_one(
        {
            "note_id": str(uuid.uuid4()),
            "application_id": application_id,
            "recruiter_id": recruiter_id,
            "note": note,
            "note_type": "recruiter_note",
            "created_at": datetime.now(timezone.utc),
        }
    )

    return {
        "application_id": application_id,
        "note_added": True,
    }


def close_mongo_client() -> None:
    global _mongo_client
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None