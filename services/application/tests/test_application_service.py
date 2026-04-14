from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from services.application.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "application"}


@patch("services.application.routes._get_producer")
@patch("services.application.routes.db.submit_application")
def test_submit_application_success(mock_submit_application, mock_get_producer):
    mock_submit_application.return_value = {
        "application_id": "app-123",
        "status": "submitted",
    }
    mock_producer = MagicMock()
    mock_get_producer.return_value = mock_producer

    response = client.post(
        "/applications/submit",
        json={
            "job_id": "job-1",
            "member_id": "member-1",
            "resume_ref": "resume.pdf",
            "resume_text": "text",
            "cover_letter": "hello",
            "answers": {"q1": "yes"},
            "idempotency_key": "idem-1",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "application_id": "app-123",
        "status": "submitted",
    }
    assert mock_producer.produce_event.call_count == 1


@patch("services.application.routes.db.submit_application")
def test_submit_application_duplicate_rejected(mock_submit_application):
    mock_submit_application.side_effect = ValueError(
        "Duplicate application for the same job"
    )

    response = client.post(
        "/applications/submit",
        json={"job_id": "job-1", "member_id": "member-1"},
    )

    assert response.status_code == 409
    assert "Duplicate application" in response.json()["detail"]


@patch("services.application.routes.db.submit_application")
def test_submit_application_closed_job_rejected(mock_submit_application):
    mock_submit_application.side_effect = ValueError("Cannot apply to a closed job")

    response = client.post(
        "/applications/submit",
        json={"job_id": "job-closed", "member_id": "member-1"},
    )

    assert response.status_code == 409
    assert "closed job" in response.json()["detail"]


@patch("services.application.routes._get_producer")
@patch("services.application.routes.db.submit_application")
def test_submit_application_kafka_failure_returns_503(
    mock_submit_application, mock_get_producer
):
    mock_submit_application.return_value = {
        "application_id": "app-123",
        "status": "submitted",
    }
    mock_producer = MagicMock()
    mock_producer.produce_event.side_effect = RuntimeError("broker unavailable")
    mock_get_producer.return_value = mock_producer

    response = client.post(
        "/applications/submit",
        json={"job_id": "job-1", "member_id": "member-1"},
    )

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "KAFKA_PUBLISH_FAILED"


@patch("services.application.routes.db.get_application")
def test_get_application_success(mock_get_application):
    mock_get_application.return_value = {
        "application_id": "app-123",
        "job_id": "job-1",
        "member_id": "member-1",
        "status": "submitted",
        "resume_ref": None,
        "resume_text": None,
        "cover_letter": None,
        "answers": None,
        "application_datetime": "2026-04-13 12:00:00",
        "updated_at": "2026-04-13 12:00:00",
    }

    response = client.post("/applications/get", json={"application_id": "app-123"})

    assert response.status_code == 200
    assert response.json()["application_id"] == "app-123"


@patch("services.application.routes.db.get_application")
def test_get_application_not_found(mock_get_application):
    mock_get_application.return_value = None

    response = client.post("/applications/get", json={"application_id": "missing"})

    assert response.status_code == 404


@patch("services.application.routes.db.list_applications_by_job")
def test_list_applications_by_job(mock_list):
    mock_list.return_value = {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
    }

    response = client.post(
        "/applications/byJob",
        json={"job_id": "job-1", "page": 1, "page_size": 20},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


@patch("services.application.routes.db.list_applications_by_member")
def test_list_applications_by_member(mock_list):
    mock_list.return_value = {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
    }

    response = client.post(
        "/applications/byMember",
        json={"member_id": "member-1", "page": 1, "page_size": 20},
    )

    assert response.status_code == 200
    assert response.json()["page_size"] == 20


@patch("services.application.routes._get_producer")
@patch("services.application.routes.db.update_application_status")
def test_update_application_status_success(mock_update_status, mock_get_producer):
    mock_update_status.return_value = {
        "application_id": "app-123",
        "old_status": "submitted",
        "new_status": "interview",
        "updated": True,
    }
    mock_producer = MagicMock()
    mock_get_producer.return_value = mock_producer

    response = client.post(
        "/applications/updateStatus",
        json={
            "application_id": "app-123",
            "status": "interview",
            "updated_by": "recruiter-1",
            "reason": "Strong skills overlap",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["old_status"] == "submitted"
    assert data["new_status"] == "interview"
    assert mock_producer.produce_event.call_count == 1


@patch("services.application.routes._get_producer")
@patch("services.application.routes.db.update_application_status")
def test_update_application_status_kafka_failure_returns_503(
    mock_update_status, mock_get_producer
):
    mock_update_status.return_value = {
        "application_id": "app-123",
        "old_status": "submitted",
        "new_status": "offer",
        "updated": True,
    }
    mock_producer = MagicMock()
    mock_producer.produce_event.side_effect = RuntimeError("publish failed")
    mock_get_producer.return_value = mock_producer

    response = client.post(
        "/applications/updateStatus",
        json={
            "application_id": "app-123",
            "status": "offer",
            "updated_by": "recruiter-1",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "KAFKA_PUBLISH_FAILED"


@patch("services.application.routes.db.add_application_note")
def test_add_application_note_success(mock_add_note):
    mock_add_note.return_value = {
        "application_id": "app-123",
        "note_added": True,
    }

    response = client.post(
        "/applications/addNote",
        json={
            "application_id": "app-123",
            "recruiter_id": "recruiter-1",
            "note": "Strong candidate",
        },
    )

    assert response.status_code == 200
    assert response.json()["note_added"] is True
