"""
shared/kafka/idempotency.py
MySQL-backed idempotency using the idempotency_keys table.
Both functions operate within the caller's transaction — do NOT commit inside here.
"""

import logging
from datetime import datetime

import mysql.connector

logger = logging.getLogger(__name__)


def is_duplicate(idempotency_key: str, mysql_conn) -> bool:
    """
    Returns True if this key has already been processed.
    Uses the caller's connection — does not commit.
    """
    cursor = mysql_conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM idempotency_keys WHERE idempotency_key = %s LIMIT 1",
            (idempotency_key,),
        )
        return cursor.fetchone() is not None
    finally:
        cursor.close()


def mark_processed(idempotency_key: str, mysql_conn) -> None:
    """
    Insert the key to mark this event as processed.
    Must be called inside the same transaction as the business write.
    If the key already exists (race condition), silently ignores the duplicate.
    Does NOT commit — caller commits the full transaction.
    """
    cursor = mysql_conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO idempotency_keys (idempotency_key, created_at) VALUES (%s, %s)",
            (idempotency_key, datetime.utcnow()),
        )
    except mysql.connector.IntegrityError:
        # Duplicate key — race condition, already processed. Safe to ignore.
        logger.debug(
            "Idempotency key already exists (race condition safe): %s", idempotency_key
        )
    finally:
        cursor.close()
