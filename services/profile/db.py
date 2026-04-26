"""
Database access layer for the Profile Service.
All MySQL queries for the `members` table live here.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import mysql.connector
from mysql.connector import IntegrityError, pooling
from passlib.context import CryptContext
from pymongo import MongoClient

from shared.kafka.config import MONGO_DB, MONGO_URI, MYSQL_CONFIG
from shared.kafka.outbox import save_outbox_event

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# MongoDB client (lazy singleton — connection pooled by PyMongo)
_mongo_client: MongoClient | None = None


def _get_mongo_db():
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URI)
    return _mongo_client[MONGO_DB]


_pool = pooling.MySQLConnectionPool(
    pool_name="profile_service_pool",
    pool_size=30,
    pool_reset_session=True,
    **MYSQL_CONFIG,
)

def get_connection():
    return _pool.get_connection()


def _hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _row_to_dict(row: tuple, cursor) -> dict:
    columns = [desc[0] for desc in cursor.description]
    d = dict(zip(columns, row))
    for col in ("experience", "education", "skills"):
        if col in d and isinstance(d[col], str):
            d[col] = json.loads(d[col])
    for col in ("created_at", "updated_at"):
        if col in d and d[col] is not None:
            d[col] = str(d[col])
    return d


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create_member(data: dict) -> dict:
    """Insert a new member. Raises ValueError on duplicate email."""
    member_id = str(uuid.uuid4())
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO members (
                member_id, email, password_hash,
                first_name, last_name, phone,
                headline, location, about,
                experience, education, skills,
                profile_photo_url, resume_text
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s, %s
            )
            """,
            (
                member_id,
                data["email"],
                _hash_password(data["password"]),
                data["first_name"],
                data["last_name"],
                data.get("phone"),
                data.get("headline"),
                data.get("location"),
                data.get("about"),
                json.dumps(data.get("experience")) if data.get("experience") else None,
                json.dumps(data.get("education")) if data.get("education") else None,
                json.dumps(data.get("skills")) if data.get("skills") else None,
                data.get("profile_photo_url"),
                data.get("resume_text"),
            ),
        )
        
        save_outbox_event(
            cursor=cursor,
            aggregate_type="member",
            aggregate_id=member_id,
            event_type="profile.created",
            payload={
                "email": data["email"],
                "first_name": data["first_name"],
                "last_name": data["last_name"],
            }
        )
        conn.commit()
    except IntegrityError as e:
        conn.rollback()
        if "uq_members_email" in str(e) or "Duplicate entry" in str(e):
            raise ValueError(f"Email '{data['email']}' already exists") from e
        raise
    finally:
        conn.close()

    return get_member(member_id)


def get_member(member_id: str) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM members WHERE member_id = %s", (member_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        return _row_to_dict(row, cursor)
    finally:
        conn.close()


def get_member_by_email(email: str) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM members WHERE email = %s", (email,))
        row = cursor.fetchone()
        if row is None:
            return None
        return _row_to_dict(row, cursor)
    finally:
        conn.close()


def update_member(member_id: str, updates: dict) -> Optional[dict]:
    """Update the given fields for a member. Returns updated member or None if not found."""
    # Filter out None values and member_id
    fields = {k: v for k, v in updates.items() if v is not None and k != "member_id"}
    if not fields:
        return get_member(member_id)

    # JSON-encode list/dict fields
    for col in ("experience", "education", "skills"):
        if col in fields:
            fields[col] = json.dumps(fields[col])

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [member_id]

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE members SET {set_clause} WHERE member_id = %s",
            values,
        )
        if cursor.rowcount == 0:
            return None
            
        updated_fields = list(fields.keys())
        save_outbox_event(
            cursor=cursor,
            aggregate_type="member",
            aggregate_id=member_id,
            event_type="profile.updated",
            payload={"updated_fields": updated_fields}
        )
        conn.commit()
    except IntegrityError as e:
        conn.rollback()
        if "uq_members_email" in str(e) or "Duplicate entry" in str(e):
            raise ValueError("Email already exists") from e
        raise
    finally:
        conn.close()

    return get_member(member_id)


def delete_member(member_id: str) -> bool:
    """Delete a member by ID. Returns True if deleted, False if not found."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM members WHERE member_id = %s", (member_id,))
        deleted = cursor.rowcount > 0
        if deleted:
            save_outbox_event(
                cursor=cursor,
                aggregate_type="member",
                aggregate_id=member_id,
                event_type="profile.deleted",
                payload={}
            )
        conn.commit()
        return deleted
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def search_members(
    skill: Optional[str] = None,
    location: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict]:
    conditions = []
    params: list[Any] = []

    if skill:
        conditions.append("JSON_CONTAINS(skills, %s)")
        params.append(json.dumps(skill))

    if location:
        conditions.append("location LIKE %s")
        params.append(f"%{location}%")

    if keyword:
        conditions.append(
            "(first_name LIKE %s OR last_name LIKE %s OR headline LIKE %s OR about LIKE %s)"
        )
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw])

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.extend([limit, offset])

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT * FROM members {where} ORDER BY created_at DESC LIMIT %s OFFSET %s",
            params,
        )
        rows = cursor.fetchall()
        return [_row_to_dict(r, cursor) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


def get_member_dashboard(member_id: str) -> Optional[dict]:
    """Profile views (last 30 days from MongoDB events) + application status breakdown."""
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # Check member exists
        cursor.execute(
            "SELECT 1 FROM members WHERE member_id = %s",
            (member_id,),
        )
        if cursor.fetchone() is None:
            return None

        # ── Profile views (last 30 days) from MongoDB events ──
        mongo_db = _get_mongo_db()
        thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
        profile_views_30d = mongo_db.events.count_documents(
            {
                "event_type": "profile.viewed",
                "entity.entity_id": member_id,
                "timestamp": {"$gte": thirty_days_ago},
            }
        )

        # ── Application status breakdown from MySQL ──
        cursor.execute(
            """
            SELECT status, COUNT(*) as cnt
            FROM applications
            WHERE member_id = %s
            GROUP BY status
            """,
            (member_id,),
        )
        breakdown = [{"status": r[0], "count": r[1]} for r in cursor.fetchall()]

        return {
            "member_id": member_id,
            "profile_views_last_30_days": profile_views_30d,
            "application_status_breakdown": breakdown,
        }
    finally:
        conn.close()
