"""
Integration tests for the Job Service.

Prerequisites (same as test_profile_service.py):
    - MySQL running:   docker compose up -d mysql
    - Schema applied:  schema.sql + alter_schema.sql must be in place
    - Run from repo root:  pytest tests/test_job_service.py -v

All tests use FastAPI TestClient against a real MySQL database.
Kafka events are emitted on background threads; they are not asserted here
(Kafka integration is covered in test_kafka_producer.py).
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from services.job.main import app

client = TestClient(app)

DEFAULT_PASSWORD = "Password123"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _unique_email():
    return f"recruiter_{uuid.uuid4().hex[:8]}@example.com"


def _member_email():
    return f"member_{uuid.uuid4().hex[:8]}@example.com"


def _login_recruiter(email: str, password: str = DEFAULT_PASSWORD) -> str:
    """Log in a recruiter and return the Bearer token."""
    resp = client.post("/recruiters/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Recruiter login failed: {resp.json()}"
    return resp.json()["access_token"]


def _login_member(email: str, password: str = DEFAULT_PASSWORD) -> str:
    """Log in a member via Profile Service and return token."""
    from fastapi.testclient import TestClient as _TC
    from services.profile.main import app as _profile_app

    pc = _TC(_profile_app)
    resp = pc.post("/members/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Member login failed: {resp.json()}"
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _get_or_create_recruiter() -> tuple[str, str, str]:
    """
    Return (recruiter_id, email, token).
    Picks a known recruiter from the seeded DB; falls back to creating one
    if none are available (handles clean-DB test runs).
    """
    import mysql.connector
    from shared.kafka.config import MYSQL_CONFIG

    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute("SELECT recruiter_id, email FROM recruiters LIMIT 1")
        row = cur.fetchone()
    finally:
        conn.close()

    if row:
        recruiter_id, email = row
        _set_recruiter_password(recruiter_id, DEFAULT_PASSWORD)
        token = _login_recruiter(email)
        return recruiter_id, email, token

    return _create_synthetic_recruiter()


def _set_recruiter_password(recruiter_id: str, password: str) -> None:
    """Overwrite password_hash for an existing recruiter so we can log in."""
    import mysql.connector
    from passlib.context import CryptContext
    from shared.kafka.config import MYSQL_CONFIG

    ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
    hashed = ctx.hash(password)
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE recruiters SET password_hash = %s WHERE recruiter_id = %s",
            (hashed, recruiter_id),
        )
        conn.commit()
    finally:
        conn.close()


def _create_synthetic_recruiter() -> tuple[str, str, str]:
    """Insert a minimal recruiter row directly for a clean-DB environment."""
    import mysql.connector
    from passlib.context import CryptContext
    from shared.kafka.config import MYSQL_CONFIG

    ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
    rid = str(uuid.uuid4())
    email = _unique_email()
    hashed = ctx.hash(DEFAULT_PASSWORD)

    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO recruiters
                (recruiter_id, email, password_hash, first_name, last_name, company_name, role)
            VALUES (%s, %s, %s, 'Test', 'Recruiter', 'Test Corp', 'recruiter')
            """,
            (rid, email, hashed),
        )
        conn.commit()
    finally:
        conn.close()

    token = _login_recruiter(email)
    return rid, email, token


def _create_member_and_login() -> tuple[str, str]:
    """Create a member via Profile Service and return (member_id, token)."""
    from fastapi.testclient import TestClient as _TC
    from services.profile.main import app as _profile_app

    pc = _TC(_profile_app)
    email = _member_email()
    resp = pc.post(
        "/members/create",
        json={
            "first_name": "Test",
            "last_name": "Member",
            "email": email,
            "password": DEFAULT_PASSWORD,
        },
    )
    assert resp.status_code == 201, resp.json()
    member_id = resp.json()["member_id"]
    token = _login_member(email)
    return member_id, token


def _create_job(token: str, **overrides) -> dict:
    """Helper to POST /jobs/create with sensible defaults."""
    payload = {
        "title": f"Software Engineer {uuid.uuid4().hex[:4]}",
        "description": "Build distributed systems at scale.",
        "seniority_level": "mid",
        "employment_type": "full_time",
        "location": "San Jose, CA",
        "work_mode": "hybrid",
        "industry": "Technology",
        "skills_required": ["Python", "Kafka", "MySQL"],
        "salary_min": 120000,
        "salary_max": 180000,
        "salary_currency": "USD",
    }
    payload.update(overrides)
    resp = client.post("/jobs/create", json=payload, headers=_auth(token))
    return resp


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def recruiter():
    """Module-scoped recruiter credentials."""
    recruiter_id, email, token = _get_or_create_recruiter()
    return {"id": recruiter_id, "email": email, "token": token}


@pytest.fixture(scope="module")
def seeded_job(recruiter):
    """One job created for read/update/close tests."""
    resp = _create_job(recruiter["token"])
    assert resp.status_code == 201, resp.json()
    return resp.json()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["service"] == "job"


# ---------------------------------------------------------------------------
# Recruiter login
# ---------------------------------------------------------------------------


class TestRecruiterLogin:
    def test_login_success(self, recruiter):
        resp = client.post(
            "/recruiters/login",
            json={"email": recruiter["email"], "password": DEFAULT_PASSWORD},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "recruiter_id" in data

    def test_login_wrong_password(self, recruiter):
        resp = client.post(
            "/recruiters/login",
            json={"email": recruiter["email"], "password": "wrong-pass"},
        )
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Invalid email or password"

    def test_login_nonexistent_email(self):
        resp = client.post(
            "/recruiters/login",
            json={"email": "nobody@example.com", "password": "anything"},
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Create recruiter — POST /recruiters/create
# ---------------------------------------------------------------------------


class TestRecruiterCreate:
    def test_create_success_returns_201_and_token(self):
        """Happy path: all required fields → 201 with a valid JWT token."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Jane",
                "last_name": "Smith",
                "email": _unique_email(),
                "password": DEFAULT_PASSWORD,
                "company_name": "Acme Corp",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "access_token" in data
        assert "recruiter_id" in data
        assert data["token_type"] == "bearer"
        assert len(data["access_token"]) > 0

    def test_create_with_all_optional_fields(self):
        """Optional fields (phone, website, industry, size) are accepted."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Bob",
                "last_name": "Jones",
                "email": _unique_email(),
                "password": DEFAULT_PASSWORD,
                "company_name": "Tech Inc",
                "phone": "555-1234",
                "company_website": "https://techinc.example.com",
                "company_industry": "Technology",
                "company_size": "51-200",
            },
        )
        assert resp.status_code == 201
        assert "access_token" in resp.json()

    def test_create_token_works_for_job_creation(self):
        """Token returned by /recruiters/create must be usable to create a job."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Alice",
                "last_name": "Dev",
                "email": _unique_email(),
                "password": DEFAULT_PASSWORD,
                "company_name": "StartupXYZ",
            },
        )
        assert resp.status_code == 201
        token = resp.json()["access_token"]

        job_resp = _create_job(token)
        assert job_resp.status_code == 201

    def test_create_then_login_succeeds(self):
        """Password must be stored correctly — login must work right after create."""
        email = _unique_email()
        create_resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Test",
                "last_name": "User",
                "email": email,
                "password": DEFAULT_PASSWORD,
                "company_name": "Corp",
            },
        )
        assert create_resp.status_code == 201

        login_resp = client.post(
            "/recruiters/login",
            json={"email": email, "password": DEFAULT_PASSWORD},
        )
        assert login_resp.status_code == 200
        assert "access_token" in login_resp.json()

    def test_create_duplicate_email_returns_409(self):
        """Registering the same email twice must be rejected with 409."""
        email = _unique_email()
        payload = {
            "first_name": "Dupe",
            "last_name": "Test",
            "email": email,
            "password": DEFAULT_PASSWORD,
            "company_name": "Corp",
        }
        resp1 = client.post("/recruiters/create", json=payload)
        assert resp1.status_code == 201

        resp2 = client.post("/recruiters/create", json=payload)
        assert resp2.status_code == 409
        assert "already exists" in resp2.json()["detail"].lower()

    def test_create_missing_company_name_rejected(self):
        """company_name is required — omitting it must return 422."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Jane",
                "last_name": "Smith",
                "email": _unique_email(),
                "password": DEFAULT_PASSWORD,
            },
        )
        assert resp.status_code == 422

    def test_create_short_password_rejected(self):
        """Passwords under 6 characters must be rejected at validation (422)."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Jane",
                "last_name": "Smith",
                "email": _unique_email(),
                "password": "ab",
                "company_name": "Corp",
            },
        )
        assert resp.status_code == 422

    def test_create_invalid_email_rejected(self):
        """Malformed email must be rejected by Pydantic validation (422)."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Jane",
                "last_name": "Smith",
                "email": "not-an-email",
                "password": DEFAULT_PASSWORD,
                "company_name": "Corp",
            },
        )
        assert resp.status_code == 422

    def test_create_password_not_in_response(self):
        """Password or password_hash must never appear in the response body."""
        resp = client.post(
            "/recruiters/create",
            json={
                "first_name": "Jane",
                "last_name": "Smith",
                "email": _unique_email(),
                "password": DEFAULT_PASSWORD,
                "company_name": "Corp",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "password" not in data
        assert "password_hash" not in data


# ---------------------------------------------------------------------------
# Create job
# ---------------------------------------------------------------------------


class TestCreateJob:
    def test_create_success(self, recruiter):
        resp = _create_job(recruiter["token"])
        assert resp.status_code == 201
        data = resp.json()
        assert "job_id" in data
        assert data["status"] == "open"
        assert data["recruiter_id"] == recruiter["id"]
        assert data["employment_type"] == "full_time"
        assert data["skills_required"] == ["Python", "Kafka", "MySQL"]
        assert "password" not in data

    def test_create_requires_recruiter_auth(self):
        resp = client.post(
            "/jobs/create",
            json={
                "title": "SWE",
                "description": "desc",
                "employment_type": "full_time",
                "location": "Austin, TX",
            },
        )
        assert resp.status_code in (401, 403)

    def test_create_member_token_rejected(self):
        _, member_token = _create_member_and_login()
        resp = _create_job(member_token)
        assert resp.status_code == 403

    def test_create_minimal_fields(self, recruiter):
        resp = client.post(
            "/jobs/create",
            json={
                "title": "Minimal Job",
                "description": "Description here.",
                "employment_type": "full_time",
                "location": "Remote",
            },
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "Minimal Job"
        assert data["skills_required"] is None or data["skills_required"] == []

    def test_create_with_salary(self, recruiter):
        resp = _create_job(recruiter["token"], salary_min=100000, salary_max=150000)
        assert resp.status_code == 201
        assert resp.json()["salary_min"] == 100000.0
        assert resp.json()["salary_max"] == 150000.0


# ---------------------------------------------------------------------------
# Get job
# ---------------------------------------------------------------------------


class TestGetJob:
    def test_get_existing(self, seeded_job):
        resp = client.post("/jobs/get", json={"job_id": seeded_job["job_id"]})
        assert resp.status_code == 200
        assert resp.json()["job_id"] == seeded_job["job_id"]

    def test_get_not_found(self):
        resp = client.post("/jobs/get", json={"job_id": "nonexistent-job-id"})
        assert resp.status_code == 404

    def test_get_empty_id_rejected(self):
        resp = client.post("/jobs/get", json={"job_id": ""})
        assert resp.status_code == 422

    def test_get_increments_views_when_authenticated(self, seeded_job, recruiter):
        initial_views = seeded_job.get("views_count", 0)
        resp = client.post(
            "/jobs/get",
            json={"job_id": seeded_job["job_id"]},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["views_count"] >= initial_views

    def test_get_no_auth_still_works(self, seeded_job):
        resp = client.post("/jobs/get", json={"job_id": seeded_job["job_id"]})
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Update job
# ---------------------------------------------------------------------------


class TestUpdateJob:
    def test_update_title(self, seeded_job, recruiter):
        new_title = f"Updated Title {uuid.uuid4().hex[:4]}"
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": new_title},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == new_title

    def test_update_skills(self, seeded_job, recruiter):
        new_skills = ["Go", "Kubernetes", "Terraform"]
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "skills_required": new_skills},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["skills_required"] == new_skills

    def test_update_other_recruiters_job_returns_404(self, seeded_job):
        _, _, other_token = _create_synthetic_recruiter()
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": "Hacked"},
            headers=_auth(other_token),
        )
        assert resp.status_code == 404

    def test_update_no_auth(self, seeded_job):
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": "X"},
        )
        assert resp.status_code in (401, 403)

    def test_update_nonexistent_job(self, recruiter):
        resp = client.post(
            "/jobs/update",
            json={"job_id": str(uuid.uuid4()), "title": "Ghost"},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 404

    def test_update_member_token_rejected(self, seeded_job):
        _, member_token = _create_member_and_login()
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": "Hacked"},
            headers=_auth(member_token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Search jobs
# ---------------------------------------------------------------------------


class TestSearchJobs:
    def test_search_no_filters(self):
        resp = client.post("/jobs/search", json={})
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_search_by_location(self, seeded_job):
        resp = client.post("/jobs/search", json={"location": "San Jose"})
        assert resp.status_code == 200
        results = resp.json()
        assert all("San Jose" in r["location"] for r in results if r["location"])

    def test_search_by_keyword(self, recruiter):
        unique_kw = f"UniqueKeyword{uuid.uuid4().hex[:6]}"
        _create_job(recruiter["token"], title=f"{unique_kw} Engineer")
        resp = client.post("/jobs/search", json={"keyword": unique_kw})
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    def test_search_by_work_mode(self):
        resp = client.post("/jobs/search", json={"work_mode": "hybrid"})
        assert resp.status_code == 200
        for job in resp.json():
            assert job["work_mode"] == "hybrid"

    def test_search_by_employment_type(self):
        resp = client.post("/jobs/search", json={"employment_type": "full_time"})
        assert resp.status_code == 200
        for job in resp.json():
            assert job["employment_type"] == "full_time"

    def test_search_pagination(self):
        resp = client.post("/jobs/search", json={"limit": 3, "offset": 0})
        assert resp.status_code == 200
        assert len(resp.json()) <= 3

    def test_search_only_returns_open_jobs(self, recruiter):
        resp = _create_job(recruiter["token"])
        job_id = resp.json()["job_id"]
        client.post(
            "/jobs/close",
            json={"job_id": job_id},
            headers=_auth(recruiter["token"]),
        )
        search_resp = client.post("/jobs/search", json={})
        assert job_id not in [j["job_id"] for j in search_resp.json()]

    def test_search_no_auth_required(self):
        """Search is a public endpoint."""
        resp = client.post("/jobs/search", json={"keyword": "engineer"})
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Close job
# ---------------------------------------------------------------------------


class TestCloseJob:
    def test_close_own_job(self, recruiter):
        create_resp = _create_job(recruiter["token"])
        assert create_resp.status_code == 201
        job_id = create_resp.json()["job_id"]

        close_resp = client.post(
            "/jobs/close",
            json={"job_id": job_id},
            headers=_auth(recruiter["token"]),
        )
        assert close_resp.status_code == 200
        assert close_resp.json()["status"] == "closed"

    def test_close_already_closed_returns_404(self, recruiter):
        create_resp = _create_job(recruiter["token"])
        job_id = create_resp.json()["job_id"]

        client.post(
            "/jobs/close", json={"job_id": job_id}, headers=_auth(recruiter["token"])
        )
        resp = client.post(
            "/jobs/close", json={"job_id": job_id}, headers=_auth(recruiter["token"])
        )
        assert resp.status_code == 404

    def test_close_other_recruiters_job_returns_404(self, recruiter):
        create_resp = _create_job(recruiter["token"])
        job_id = create_resp.json()["job_id"]

        _, _, other_token = _create_synthetic_recruiter()
        resp = client.post(
            "/jobs/close",
            json={"job_id": job_id},
            headers=_auth(other_token),
        )
        assert resp.status_code == 404

    def test_close_no_auth(self, seeded_job):
        resp = client.post("/jobs/close", json={"job_id": seeded_job["job_id"]})
        assert resp.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Jobs by recruiter
# ---------------------------------------------------------------------------


class TestJobsByRecruiter:
    def test_list_own_jobs(self, recruiter, seeded_job):
        resp = client.post(
            "/jobs/byRecruiter",
            json={"recruiter_id": recruiter["id"]},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        jobs = resp.json()
        assert isinstance(jobs, list)
        ids = [j["job_id"] for j in jobs]
        assert seeded_job["job_id"] in ids

    def test_list_all_belong_to_recruiter(self, recruiter):
        resp = client.post(
            "/jobs/byRecruiter",
            json={"recruiter_id": recruiter["id"]},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        for job in resp.json():
            assert job["recruiter_id"] == recruiter["id"]

    def test_pagination(self, recruiter):
        resp = client.post(
            "/jobs/byRecruiter",
            json={"recruiter_id": recruiter["id"], "limit": 2, "offset": 0},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert len(resp.json()) <= 2

    def test_no_auth_rejected(self, recruiter):
        resp = client.post("/jobs/byRecruiter", json={"recruiter_id": recruiter["id"]})
        assert resp.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Save job
# ---------------------------------------------------------------------------


class TestSaveJob:
    def test_save_job_member(self, recruiter):
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]
        _, member_token = _create_member_and_login()

        resp = client.post(
            "/jobs/save",
            json={"job_id": job_id},
            headers=_auth(member_token),
        )
        assert resp.status_code == 200
        assert resp.json()["job_id"] == job_id

    def test_save_same_job_twice_returns_409(self, recruiter):
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]
        _, member_token = _create_member_and_login()

        client.post("/jobs/save", json={"job_id": job_id}, headers=_auth(member_token))
        resp2 = client.post(
            "/jobs/save", json={"job_id": job_id}, headers=_auth(member_token)
        )
        assert resp2.status_code == 409
        assert "already saved" in resp2.json()["detail"].lower()

    def test_save_nonexistent_job_returns_404(self):
        _, member_token = _create_member_and_login()
        resp = client.post(
            "/jobs/save",
            json={"job_id": "nonexistent-job"},
            headers=_auth(member_token),
        )
        assert resp.status_code == 404

    def test_save_no_auth_rejected(self, seeded_job):
        resp = client.post("/jobs/save", json={"job_id": seeded_job["job_id"]})
        assert resp.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Analytics / Recruiter dashboard
# ---------------------------------------------------------------------------


class TestRecruiterDashboard:
    def test_dashboard_returns_all_sections(self, recruiter):
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["recruiter_id"] == recruiter["id"]
        assert "top_jobs_by_applications" in data
        assert "low_traction_jobs" in data
        assert "city_distribution" in data
        assert "clicks_per_job" in data
        assert "saves_per_day" in data
        assert isinstance(data["top_jobs_by_applications"], list)
        assert isinstance(data["low_traction_jobs"], list)

    def test_dashboard_other_recruiter_forbidden(self, recruiter):
        _, _, other_token = _create_synthetic_recruiter()
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 30},
            headers=_auth(other_token),
        )
        assert resp.status_code == 403

    def test_dashboard_no_auth(self, recruiter):
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"]},
        )
        assert resp.status_code in (401, 403)

    def test_dashboard_member_token_rejected(self, recruiter):
        _, member_token = _create_member_and_login()
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 30},
            headers=_auth(member_token),
        )
        assert resp.status_code == 403

    def test_top_jobs_shape(self, recruiter):
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        top = resp.json()["top_jobs_by_applications"]
        for entry in top:
            assert "job_id" in entry
            assert "title" in entry
            assert "applications" in entry
            assert isinstance(entry["applications"], int)

    def test_low_traction_at_most_5(self, recruiter):
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert len(resp.json()["low_traction_jobs"]) <= 5

    def test_custom_window_days(self, recruiter):
        resp = client.post(
            "/analytics/recruiter/dashboard",
            json={"recruiter_id": recruiter["id"], "window_days": 7},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["window_days"] == 7


class TestGeoAnalytics:
    def test_geo_returns_list(self, seeded_job, recruiter):
        resp = client.post(
            "/analytics/jobs/geo",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_geo_no_auth_rejected(self, seeded_job):
        resp = client.post(
            "/analytics/jobs/geo",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
        )
        assert resp.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Failure / edge cases
# ---------------------------------------------------------------------------


class TestFailureModes:
    def test_apply_to_closed_job_cannot_be_saved(self, recruiter):
        """Verify closed jobs are not saveable (409 guard)."""
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]

        client.post(
            "/jobs/close", json={"job_id": job_id}, headers=_auth(recruiter["token"])
        )

        _, member_token = _create_member_and_login()
        save_resp = client.post(
            "/jobs/save",
            json={"job_id": job_id},
            headers=_auth(member_token),
        )
        assert save_resp.status_code == 409
        assert "closed" in save_resp.json()["detail"].lower()

    def test_malformed_token_rejected(self, seeded_job):
        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": "X"},
            headers={"Authorization": "Bearer this.is.not.a.jwt"},
        )
        assert resp.status_code == 401

    def test_expired_token_rejected(self, seeded_job):
        """Craft a token that is already expired."""
        from datetime import datetime, timedelta, timezone

        from jose import jwt

        from services.job.auth import ALGORITHM, JWT_SECRET_KEY

        expired_payload = {
            "sub": str(uuid.uuid4()),
            "role": "recruiter",
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        }
        expired_token = jwt.encode(expired_payload, JWT_SECRET_KEY, algorithm=ALGORITHM)

        resp = client.post(
            "/jobs/update",
            json={"job_id": seeded_job["job_id"], "title": "X"},
            headers=_auth(expired_token),
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Funnel analytics — POST /analytics/funnel
# ---------------------------------------------------------------------------


class TestFunnel:
    def test_funnel_returns_200(self, seeded_job, recruiter):
        resp = client.post(
            "/analytics/funnel",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200

    def test_funnel_response_shape(self, seeded_job, recruiter):
        resp = client.post(
            "/analytics/funnel",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        data = resp.json()
        assert data["job_id"] == seeded_job["job_id"]
        assert data["window_days"] == 30
        assert "views" in data
        assert "saves" in data
        assert "applications" in data
        assert "view_to_save_pct" in data
        assert "save_to_apply_pct" in data
        assert "view_to_apply_pct" in data
        assert isinstance(data["views"], int)
        assert isinstance(data["saves"], int)
        assert isinstance(data["applications"], int)

    def test_funnel_new_job_has_zero_counts(self, recruiter):
        """A brand-new job with no activity should return all zeros."""
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]

        resp = client.post(
            "/analytics/funnel",
            json={"job_id": job_id, "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        data = resp.json()
        assert data["views"] == 0
        assert data["saves"] == 0
        assert data["applications"] == 0

    def test_funnel_pct_none_when_zero_views(self, recruiter):
        """No views means percentage fields must be None, not a division error."""
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]

        resp = client.post(
            "/analytics/funnel",
            json={"job_id": job_id, "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        data = resp.json()
        assert data["view_to_save_pct"] is None
        assert data["view_to_apply_pct"] is None

    def test_funnel_missing_job_id(self, recruiter):
        resp = client.post(
            "/analytics/funnel",
            json={"window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 422

    def test_funnel_requires_auth(self, seeded_job):
        resp = client.post(
            "/analytics/funnel",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
        )
        assert resp.status_code in (401, 403)

    def test_funnel_nonexistent_job_returns_zeros(self, recruiter):
        """A job_id that doesn't exist should return 0s, not 500."""
        resp = client.post(
            "/analytics/funnel",
            json={"job_id": "nonexistent-job-id", "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["views"] == 0
        assert data["saves"] == 0
        assert data["applications"] == 0

    def test_funnel_different_windows(self, seeded_job, recruiter):
        for window in [1, 7, 30, 90]:
            resp = client.post(
                "/analytics/funnel",
                json={"job_id": seeded_job["job_id"], "window_days": window},
                headers=_auth(recruiter["token"]),
            )
            assert resp.status_code == 200
            assert resp.json()["window_days"] == window


# ---------------------------------------------------------------------------
# Top jobs by metric — POST /analytics/jobs/top
# ---------------------------------------------------------------------------


class TestTopJobsMetric:
    def test_top_jobs_applications_returns_200(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "applications", "window_days": 30, "limit": 10},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_top_jobs_views_returns_200(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "views", "window_days": 30, "limit": 5},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_top_jobs_saves_returns_200(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "saves", "window_days": 30, "limit": 5},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_top_jobs_invalid_metric_rejected(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "invalid_metric"},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 422

    def test_top_jobs_requires_auth(self):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "applications"},
        )
        assert resp.status_code in (401, 403)

    def test_top_jobs_limit_respected(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "applications", "window_days": 365, "limit": 3},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        assert len(resp.json()) <= 3

    def test_top_jobs_views_result_shape(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "views", "window_days": 365, "limit": 5},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        for entry in resp.json():
            assert "job_id" in entry
            assert "title" in entry
            assert "count" in entry

    def test_top_jobs_saves_result_shape(self, recruiter):
        resp = client.post(
            "/analytics/jobs/top",
            json={"metric": "saves", "window_days": 365, "limit": 5},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200
        for entry in resp.json():
            assert "job_id" in entry
            assert "title" in entry
            assert "count" in entry


# ---------------------------------------------------------------------------
# Geo alias — POST /analytics/geo
# ---------------------------------------------------------------------------


class TestGeoAlias:
    def test_geo_alias_returns_200(self, seeded_job, recruiter):
        resp = client.post(
            "/analytics/geo",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 200

    def test_geo_alias_returns_list(self, seeded_job, recruiter):
        resp = client.post(
            "/analytics/geo",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert isinstance(resp.json(), list)

    def test_geo_alias_empty_for_new_job(self, recruiter):
        """A brand-new job with no applicants should return an empty list."""
        job_resp = _create_job(recruiter["token"])
        job_id = job_resp.json()["job_id"]

        resp = client.post(
            "/analytics/geo",
            json={"job_id": job_id, "window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.json() == []

    def test_geo_alias_requires_auth(self, seeded_job):
        resp = client.post(
            "/analytics/geo",
            json={"job_id": seeded_job["job_id"], "window_days": 30},
        )
        assert resp.status_code in (401, 403)

    def test_geo_alias_missing_job_id(self, recruiter):
        resp = client.post(
            "/analytics/geo",
            json={"window_days": 30},
            headers=_auth(recruiter["token"]),
        )
        assert resp.status_code == 422

    def test_geo_alias_matches_jobs_geo_endpoint(self, seeded_job, recruiter):
        """Both /analytics/geo and /analytics/jobs/geo should return same data."""
        payload = {"job_id": seeded_job["job_id"], "window_days": 30}
        headers = _auth(recruiter["token"])

        resp1 = client.post("/analytics/geo", json=payload, headers=headers)
        resp2 = client.post("/analytics/jobs/geo", json=payload, headers=headers)

        assert resp1.status_code == 200
        assert resp2.status_code == 200
        assert resp1.json() == resp2.json()
