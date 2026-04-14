from unittest.mock import MagicMock, patch

import pytest

from services.application.consumers import (
    handle_application_status_updated,
    handle_application_submitted,
)


def _submitted_event(**payload_overrides):
    payload = {
        "job_id": "job-1",
        "member_id": "member-1",
        "resume_ref": "resume.pdf",
        "status": "submitted",
    }
    payload.update(payload_overrides)
    return {
        "event_type": "application.submitted",
        "trace_id": "trace-1",
        "idempotency_key": "idem-1",
        "entity": {"entity_type": "application", "entity_id": "app-1"},
        "payload": payload,
    }


def _status_event(**payload_overrides):
    payload = {
        "application_id": "app-1",
        "old_status": "submitted",
        "new_status": "interview",
        "updated_by": "recruiter-1",
        "reason": "Strong fit",
    }
    payload.update(payload_overrides)
    return {
        "event_type": "application.status.updated",
        "trace_id": "trace-2",
        "idempotency_key": "idem-2",
        "entity": {"entity_type": "application", "entity_id": "app-1"},
        "payload": payload,
    }


def test_handle_application_submitted_updates_mysql_and_mongo():
    cursor = MagicMock()
    cursor.rowcount = 1
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    mongo_db = MagicMock()

    with patch("services.application.consumers._get_mongo_db", return_value=mongo_db):
        handle_application_submitted(_submitted_event(), mysql_conn)

    cursor.execute.assert_called_once()
    mongo_db.application_workflows.update_one.assert_called_once()
    mongo_db.events.update_one.assert_called_once()


def test_handle_application_submitted_missing_fields_raises():
    mysql_conn = MagicMock()
    with pytest.raises(ValueError, match="missing required fields"):
        handle_application_submitted(_submitted_event(job_id=None), mysql_conn)


def test_handle_application_submitted_missing_application_raises():
    cursor = MagicMock()
    cursor.rowcount = 0
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    with pytest.raises(ValueError, match="Application not found"):
        handle_application_submitted(_submitted_event(), mysql_conn)


def test_handle_application_status_updated_writes_history():
    cursor = MagicMock()
    cursor.fetchone.return_value = (1,)
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    mongo_db = MagicMock()

    with patch("services.application.consumers._get_mongo_db", return_value=mongo_db):
        handle_application_status_updated(_status_event(), mysql_conn)

    mongo_db.application_status_history.update_one.assert_called_once()
    mongo_db.application_workflows.update_one.assert_called_once()


def test_handle_application_status_updated_missing_fields_raises():
    mysql_conn = MagicMock()
    with pytest.raises(ValueError, match="missing required fields"):
        handle_application_status_updated(_status_event(new_status=None), mysql_conn)


def test_handle_application_status_updated_missing_application_raises():
    cursor = MagicMock()
    cursor.fetchone.return_value = None
    mysql_conn = MagicMock()
    mysql_conn.cursor.return_value = cursor

    with pytest.raises(ValueError, match="Application not found"):
        handle_application_status_updated(_status_event(), mysql_conn)
