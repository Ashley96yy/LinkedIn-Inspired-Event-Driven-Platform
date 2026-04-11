"""tests/test_kafka_idempotency.py"""
import pytest
from unittest.mock import MagicMock, patch
import mysql.connector

from shared.kafka.idempotency import is_duplicate, mark_processed


def _mock_conn(fetchone_result=None, raise_integrity_error=False):
    """Build a mock MySQL connection."""
    cursor = MagicMock()
    cursor.fetchone.return_value = fetchone_result
    if raise_integrity_error:
        cursor.execute.side_effect = mysql.connector.IntegrityError("Duplicate entry")
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


def test_is_duplicate_returns_false_for_new_key():
    conn, _ = _mock_conn(fetchone_result=None)
    assert is_duplicate("new-key-001", conn) is False


def test_is_duplicate_returns_true_for_existing_key():
    conn, _ = _mock_conn(fetchone_result=(1,))
    assert is_duplicate("existing-key-001", conn) is True


def test_mark_processed_inserts_key():
    conn, cursor = _mock_conn()
    mark_processed("new-key-002", conn)
    cursor.execute.assert_called_once()
    call_args = cursor.execute.call_args[0]
    assert "INSERT INTO idempotency_keys" in call_args[0]
    assert call_args[1][0] == "new-key-002"


def test_mark_processed_then_is_duplicate_returns_true():
    """Integration-style: mark then check using consistent mock state."""
    stored_keys = set()

    def mock_execute(sql, params=None):
        if "INSERT" in sql and params:
            stored_keys.add(params[0])

    def mock_fetchone():
        # Returns a row if key is in stored_keys
        key = cursor.execute.call_args[0][1][0]
        return (1,) if key in stored_keys else None

    cursor = MagicMock()
    cursor.execute.side_effect = mock_execute
    cursor.fetchone.side_effect = mock_fetchone
    conn = MagicMock()
    conn.cursor.return_value = cursor

    mark_processed("key-003", conn)
    # Now simulate is_duplicate check
    cursor.execute.side_effect = None  # reset for SELECT
    cursor.fetchone.return_value = (1,)  # key was stored
    assert is_duplicate("key-003", conn) is True


def test_mark_processed_duplicate_key_no_error():
    """Calling mark_processed twice should not raise — race condition safe."""
    conn, _ = _mock_conn(raise_integrity_error=True)
    # Should not raise even though IntegrityError occurs
    mark_processed("duplicate-key-004", conn)


def test_is_duplicate_closes_cursor():
    conn, cursor = _mock_conn(fetchone_result=None)
    is_duplicate("key-005", conn)
    cursor.close.assert_called_once()


def test_mark_processed_closes_cursor():
    conn, cursor = _mock_conn()
    mark_processed("key-006", conn)
    cursor.close.assert_called_once()
