import pytest
from unittest.mock import MagicMock, patch

from services.message_connection.consumers import (
    handle_message_sent,
    handle_connection_requested,
    handle_connection_accepted,
)


def test_handle_message_sent_success():
    event = {
        "event_type": "message.sent",
        "trace_id": "trace-123",
        "idempotency_key": "idem-123",
        "entity": {"entity_id": "msg-1"},
        "payload": {
            "thread_id": "thread-1",
            "sender_id": "user-a",
            "receiver_id": "user-b",
            "message_length": 10,
        },
    }
    mysql_conn = MagicMock()
    mock_mongo = MagicMock()

    with patch(
        "services.message_connection.consumers._get_mongo_db", return_value=mock_mongo
    ):
        handle_message_sent(event, mysql_conn)

    mock_mongo.message_events.update_one.assert_called_once()
    mock_mongo.events.update_one.assert_called_once()


def test_handle_message_sent_missing_fields():
    event = {
        "event_type": "message.sent",
        "entity": {"entity_id": "msg-1"},
        "payload": {
            "sender_id": "user-a",
            # missing receiver_id
        },
    }
    mysql_conn = MagicMock()

    with pytest.raises(ValueError, match="missing required fields"):
        handle_message_sent(event, mysql_conn)


def test_handle_connection_requested_success():
    event = {
        "event_type": "connection.requested",
        "trace_id": "trace-456",
        "idempotency_key": "idem-456",
        "entity": {"entity_id": "req-1"},
        "payload": {
            "requester_id": "user-a",
            "receiver_id": "user-b",
            "note": "Hi!",
        },
    }

    cursor = MagicMock()
    cursor.fetchone.return_value = (1,)
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    mock_mongo = MagicMock()

    with patch(
        "services.message_connection.consumers._get_mongo_db", return_value=mock_mongo
    ):
        handle_connection_requested(event, mysql_conn)

    cursor.execute.assert_called_once()
    mock_mongo.connection_events.update_one.assert_called_once()
    mock_mongo.events.update_one.assert_called_once()


def test_handle_connection_requested_missing_in_mysql():
    event = {
        "event_type": "connection.requested",
        "trace_id": "trace-456",
        "idempotency_key": "idem-456",
        "entity": {"entity_id": "req-1"},
        "payload": {
            "requester_id": "user-a",
            "receiver_id": "user-b",
            "note": "Hi!",
        },
    }

    cursor = MagicMock()
    cursor.fetchone.return_value = None
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    with pytest.raises(ValueError, match="Connection request not found"):
        handle_connection_requested(event, mysql_conn)


def test_handle_connection_accepted_success():
    event = {
        "event_type": "connection.accepted",
        "trace_id": "trace-789",
        "idempotency_key": "idem-789",
        "entity": {"entity_id": "req-1"},
        "payload": {
            "requester_id": "user-a",
            "receiver_id": "user-b",
            "accepted_at": "2026-04-16T12:00:00Z",
        },
    }

    cursor = MagicMock()
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    mock_mongo = MagicMock()

    with patch(
        "services.message_connection.consumers._get_mongo_db", return_value=mock_mongo
    ):
        handle_connection_accepted(event, mysql_conn)

    cursor.execute.assert_called_once()
    mock_mongo.connection_events.update_one.assert_called_once()
    mock_mongo.events.update_one.assert_called_once()
