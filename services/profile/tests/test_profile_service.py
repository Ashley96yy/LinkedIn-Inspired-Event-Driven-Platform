"""
Unit tests for the Profile Service API endpoints.
Uses FastAPI TestClient with a real MySQL database.

Prerequisites:
    - MySQL running (docker compose up mysql)
    - Schema applied (schema.sql + alter_schema.sql)
"""

import uuid

from fastapi.testclient import TestClient

from services.profile.main import app

client = TestClient(app)

DEFAULT_PASSWORD = "securepassword123"


def _unique_email():
    return f"test_{uuid.uuid4().hex[:8]}@example.com"


def _create_member(**overrides):
    """Helper to create a member and return the response."""
    payload = {
        "first_name": "Test",
        "last_name": "User",
        "email": _unique_email(),
        "password": DEFAULT_PASSWORD,
        "phone": "555-0100",
        "location": "San Francisco, CA",
        "headline": "Software Engineer",
        "about": "A passionate developer.",
        "experience": [{"company": "Acme", "role": "SWE", "years": 3}],
        "education": [{"school": "MIT", "degree": "BS CS", "year": 2020}],
        "skills": ["Python", "FastAPI", "Kafka"],
        "profile_photo_url": "https://example.com/photo.jpg",
        "resume_text": "Experienced software engineer...",
    }
    payload.update(overrides)
    resp = client.post("/members/create", json=payload)
    return resp


def _login(email: str, password: str = DEFAULT_PASSWORD) -> str:
    """Log in and return the Bearer token."""
    resp = client.post("/members/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Login failed: {resp.json()}"
    return resp.json()["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_and_login(**overrides) -> tuple[dict, str]:
    """Create a member, log in, and return (member_data, token)."""
    email = overrides.pop("email", _unique_email())
    password = overrides.pop("password", DEFAULT_PASSWORD)
    resp = _create_member(email=email, password=password, **overrides)
    assert resp.status_code == 201
    member = resp.json()
    token = _login(email, password)
    return member, token


# ── Health check ──────────────────────────────────────────────────────────


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["service"] == "profile"


# ── Create (public) ──────────────────────────────────────────────────────


class TestCreateMember:
    def test_create_success(self):
        resp = _create_member()
        assert resp.status_code == 201
        data = resp.json()
        assert data["first_name"] == "Test"
        assert data["last_name"] == "User"
        assert "member_id" in data
        assert data["connections_count"] == 0
        assert data["profile_views"] == 0
        # password_hash must never appear in responses
        assert "password_hash" not in data
        assert "password" not in data

    def test_create_duplicate_email(self):
        email = _unique_email()
        resp1 = _create_member(email=email)
        assert resp1.status_code == 201

        resp2 = _create_member(email=email)
        assert resp2.status_code == 409
        assert "already exists" in resp2.json()["detail"]

    def test_create_missing_required_fields(self):
        resp = client.post("/members/create", json={"first_name": "Only"})
        assert resp.status_code == 422

    def test_create_with_skills_list(self):
        resp = _create_member(skills=["Java", "Go", "Rust"])
        assert resp.status_code == 201
        assert resp.json()["skills"] == ["Java", "Go", "Rust"]

    def test_create_empty_names_rejected(self):
        resp = _create_member(first_name="", last_name="")
        assert resp.status_code == 422

    def test_create_invalid_email_rejected(self):
        resp = _create_member(email="not-an-email")
        assert resp.status_code == 422

    def test_create_short_password_rejected(self):
        resp = _create_member(password="ab")
        assert resp.status_code == 422


# ── Login ─────────────────────────────────────────────────────────────────


class TestLogin:
    def test_login_success(self):
        email = _unique_email()
        _create_member(email=email)
        resp = client.post(
            "/members/login",
            json={"email": email, "password": DEFAULT_PASSWORD},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "member_id" in data

    def test_login_wrong_password(self):
        email = _unique_email()
        _create_member(email=email)
        resp = client.post(
            "/members/login", json={"email": email, "password": "wrongpass"}
        )
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Invalid email or password"

    def test_login_nonexistent_email(self):
        resp = client.post(
            "/members/login",
            json={"email": "nobody@example.com", "password": "whatever"},
        )
        assert resp.status_code == 401
        # Same message as wrong password (prevents user enumeration)
        assert resp.json()["detail"] == "Invalid email or password"


# ── Get (auth required) ──────────────────────────────────────────────────


class TestGetMember:
    def test_get_existing(self):
        member, token = _create_and_login()
        resp = client.post(
            "/members/get",
            json={"member_id": member["member_id"]},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json()["email"] == member["email"]

    def test_get_not_found(self):
        _, token = _create_and_login()
        resp = client.post(
            "/members/get",
            json={"member_id": "nonexistent-id"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 404

    def test_get_empty_id_rejected(self):
        _, token = _create_and_login()
        resp = client.post(
            "/members/get",
            json={"member_id": ""},
            headers=_auth_header(token),
        )
        assert resp.status_code == 422

    def test_get_no_auth(self):
        resp = client.post("/members/get", json={"member_id": "any-id"})
        assert resp.status_code in (401, 403)

    def test_get_other_member_profile(self):
        """Any authenticated user can view another member's profile."""
        member1, _ = _create_and_login()
        _, token2 = _create_and_login()
        resp = client.post(
            "/members/get",
            json={"member_id": member1["member_id"]},
            headers=_auth_header(token2),
        )
        assert resp.status_code == 200


# ── Update (auth + owner-only) ───────────────────────────────────────────


class TestUpdateMember:
    def test_update_headline(self):
        member, token = _create_and_login()
        resp = client.post(
            "/members/update",
            json={"member_id": member["member_id"], "headline": "Senior Engineer"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json()["headline"] == "Senior Engineer"

    def test_update_skills(self):
        member, token = _create_and_login()
        resp = client.post(
            "/members/update",
            json={"member_id": member["member_id"], "skills": ["Kafka", "Docker"]},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json()["skills"] == ["Kafka", "Docker"]

    def test_update_owner_succeeds(self):
        member, token = _create_and_login()
        resp = client.post(
            "/members/update",
            json={"member_id": member["member_id"], "headline": "New"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json()["headline"] == "New"

    def test_update_not_found(self):
        """Updating a non-existent member_id that matches the token is 404."""
        _, token = _create_and_login()
        fake_id = str(uuid.uuid4())
        # We need a token whose 'sub' claim is fake_id — create one directly
        from services.profile.auth import create_access_token

        fake_token = create_access_token({"sub": fake_id})
        resp = client.post(
            "/members/update",
            json={"member_id": fake_id, "headline": "Ghost"},
            headers=_auth_header(fake_token),
        )
        assert resp.status_code == 404

    def test_update_other_member_forbidden(self):
        member1, _ = _create_and_login()
        _, token2 = _create_and_login()
        resp = client.post(
            "/members/update",
            json={"member_id": member1["member_id"], "headline": "Hacked"},
            headers=_auth_header(token2),
        )
        assert resp.status_code in (401, 403)

    def test_update_no_auth(self):
        resp = client.post(
            "/members/update",
            json={"member_id": "any-id", "headline": "New"},
        )
        assert resp.status_code in (401, 403)

    def test_update_duplicate_email(self):
        email1 = _unique_email()
        email2 = _unique_email()
        member1, token1 = _create_and_login(email=email1)
        _create_member(email=email2)

        resp = client.post(
            "/members/update",
            json={"member_id": member1["member_id"], "email": email2},
            headers=_auth_header(token1),
        )
        assert resp.status_code == 409


# ── Delete (auth + owner-only) ───────────────────────────────────────────


class TestDeleteMember:
    def test_delete_existing(self):
        member, token = _create_and_login()
        resp = client.post(
            "/members/delete",
            json={"member_id": member["member_id"]},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert "deleted" in resp.json()["message"].lower()

    def test_delete_other_member_forbidden(self):
        member1, _ = _create_and_login()
        _, token2 = _create_and_login()
        resp = client.post(
            "/members/delete",
            json={"member_id": member1["member_id"]},
            headers=_auth_header(token2),
        )
        assert resp.status_code in (401, 403)

    def test_delete_no_auth(self):
        resp = client.post(
            "/members/delete", json={"member_id": "any-id"}
        )
        assert resp.status_code in (401, 403)


# ── Search (auth required) ───────────────────────────────────────────────


class TestSearchMembers:
    def test_search_by_location(self):
        member, token = _create_and_login(location="Austin, TX")
        resp = client.post(
            "/members/search",
            json={"location": "Austin"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        results = resp.json()
        assert isinstance(results, list)
        assert all("Austin" in r["location"] for r in results if r["location"])

    def test_search_by_skill(self):
        _, token = _create_and_login(skills=["UniqueSkill123"])
        resp = client.post(
            "/members/search",
            json={"skill": "UniqueSkill123"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    def test_search_by_keyword(self):
        _, token = _create_and_login(headline="DistinctKeywordXYZ Engineer")
        resp = client.post(
            "/members/search",
            json={"keyword": "DistinctKeywordXYZ"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    def test_search_empty(self):
        _, token = _create_and_login()
        resp = client.post(
            "/members/search", json={}, headers=_auth_header(token)
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_search_pagination(self):
        _, token = _create_and_login()
        resp = client.post(
            "/members/search",
            json={"limit": 5, "offset": 0},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert len(resp.json()) <= 5

    def test_search_no_auth(self):
        resp = client.post("/members/search", json={})
        assert resp.status_code in (401, 403)


# ── Dashboard (auth + owner-only) ────────────────────────────────────────


class TestMemberDashboard:
    def test_dashboard_existing_member(self):
        member, token = _create_and_login()
        resp = client.post(
            "/analytics/member/dashboard",
            json={"member_id": member["member_id"]},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["member_id"] == member["member_id"]
        assert "profile_views_last_30_days" in data
        assert "application_status_breakdown" in data

    def test_dashboard_other_member_forbidden(self):
        member1, _ = _create_and_login()
        _, token2 = _create_and_login()
        resp = client.post(
            "/analytics/member/dashboard",
            json={"member_id": member1["member_id"]},
            headers=_auth_header(token2),
        )
        assert resp.status_code in (401, 403)

    def test_dashboard_no_auth(self):
        resp = client.post(
            "/analytics/member/dashboard",
            json={"member_id": "any-id"},
        )
        assert resp.status_code in (401, 403)
