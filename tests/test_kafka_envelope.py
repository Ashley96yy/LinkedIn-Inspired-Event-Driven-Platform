"""tests/test_kafka_envelope.py"""
import pytest
from datetime import datetime, timezone

from shared.kafka.envelope import (
    build_envelope, validate_envelope,
    APPLICATION_SUBMITTED, ALLOWED_EVENT_TYPES, REQUIRED_FIELDS,
)


def _valid_kwargs():
    return dict(
        event_type=APPLICATION_SUBMITTED,
        actor_id="member-uuid-001",
        entity_type="application",
        entity_id="app-uuid-001",
        payload={"job_id": "job-uuid-001", "member_id": "member-uuid-001"},
    )


def test_build_envelope_all_fields():
    env = build_envelope(**_valid_kwargs(), trace_id="trace-001", idempotency_key="idem-001")
    assert env["event_type"]                    == APPLICATION_SUBMITTED
    assert env["trace_id"]                      == "trace-001"
    assert env["idempotency_key"]               == "idem-001"
    assert env["actor_id"]                      == "member-uuid-001"
    assert env["entity"]["entity_type"]         == "application"
    assert env["entity"]["entity_id"]           == "app-uuid-001"
    assert env["payload"]["job_id"]             == "job-uuid-001"


def test_build_envelope_auto_generates_ids():
    env = build_envelope(**_valid_kwargs())
    assert env["trace_id"] and len(env["trace_id"]) == 36      # UUID format
    assert env["idempotency_key"] and len(env["idempotency_key"]) == 36


def test_build_envelope_auto_generates_unique_ids():
    env1 = build_envelope(**_valid_kwargs())
    env2 = build_envelope(**_valid_kwargs())
    assert env1["trace_id"]        != env2["trace_id"]
    assert env1["idempotency_key"] != env2["idempotency_key"]


def test_build_envelope_timestamp_format():
    env = build_envelope(**_valid_kwargs())
    ts = env["timestamp"]
    # Should parse as ISO-8601 without error
    parsed = datetime.fromisoformat(ts)
    assert parsed.tzinfo is not None  # must be timezone-aware


def test_build_envelope_invalid_event_type():
    kwargs = _valid_kwargs()
    kwargs["event_type"] = "bad.event"
    with pytest.raises(ValueError, match="Invalid event_type"):
        build_envelope(**kwargs)


def test_build_envelope_invalid_entity_type():
    kwargs = _valid_kwargs()
    kwargs["entity_type"] = "spaceship"
    with pytest.raises(ValueError, match="Invalid entity_type"):
        build_envelope(**kwargs)


def test_validate_envelope_valid():
    env = build_envelope(**_valid_kwargs())
    validate_envelope(env)  # should not raise


def test_validate_envelope_missing_field():
    for field in REQUIRED_FIELDS:
        env = build_envelope(**_valid_kwargs())
        del env[field]
        with pytest.raises(ValueError, match="missing required fields"):
            validate_envelope(env)


def test_validate_envelope_invalid_event_type():
    env = build_envelope(**_valid_kwargs())
    env["event_type"] = "totally.wrong"
    with pytest.raises(ValueError, match="Invalid event_type"):
        validate_envelope(env)


def test_validate_envelope_malformed_entity():
    env = build_envelope(**_valid_kwargs())
    env["entity"] = {"only_one_key": "value"}
    with pytest.raises(ValueError, match="entity"):
        validate_envelope(env)
