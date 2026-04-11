"""tests/test_kafka_producer.py"""
import json
import pytest
from unittest.mock import MagicMock, patch

from shared.kafka.producer import KafkaProducer, KafkaPublishError
from shared.kafka.envelope import APPLICATION_SUBMITTED, validate_envelope


@pytest.fixture
def producer():
    with patch("shared.kafka.producer.ConfluentProducer") as mock_cls:
        mock_confluent = MagicMock()
        mock_confluent.flush.return_value = 0  # 0 = all messages delivered
        mock_cls.return_value = mock_confluent
        p = KafkaProducer()
        p._mock_confluent = mock_confluent  # expose for assertions
        yield p


def _produce(producer, **kwargs):
    defaults = dict(
        topic="application.submitted",
        event_type=APPLICATION_SUBMITTED,
        actor_id="member-uuid-001",
        entity_type="application",
        entity_id="app-uuid-001",
        payload={"job_id": "job-uuid-001", "member_id": "member-uuid-001"},
    )
    defaults.update(kwargs)
    return producer.produce_event(**defaults)


def test_produce_event_calls_flush(producer):
    _produce(producer)
    producer._mock_confluent.flush.assert_called_once_with(timeout=5.0)


def test_produce_event_calls_produce(producer):
    _produce(producer)
    producer._mock_confluent.produce.assert_called_once()


def test_produce_event_builds_valid_envelope(producer):
    """Capture the serialized bytes and verify the envelope is valid."""
    captured = {}

    def capture_produce(topic, value, on_delivery):
        captured["topic"] = topic
        captured["value"] = value

    producer._mock_confluent.produce.side_effect = capture_produce
    _produce(producer)

    envelope = json.loads(captured["value"].decode("utf-8"))
    validate_envelope(envelope)  # should not raise
    assert envelope["event_type"] == APPLICATION_SUBMITTED
    assert envelope["actor_id"]   == "member-uuid-001"
    assert "trace_id" in envelope
    assert "idempotency_key" in envelope


def test_produce_event_raises_on_flush_timeout(producer):
    producer._mock_confluent.flush.return_value = 1  # 1 message not delivered
    with pytest.raises(KafkaPublishError) as exc_info:
        _produce(producer)
    assert exc_info.value.topic      == "application.submitted"
    assert exc_info.value.event_type == APPLICATION_SUBMITTED


def test_produce_event_raises_on_produce_exception(producer):
    producer._mock_confluent.produce.side_effect = Exception("broker unavailable")
    with pytest.raises(KafkaPublishError):
        _produce(producer)


def test_produce_event_propagates_trace_id(producer):
    captured = {}

    def capture_produce(topic, value, on_delivery):
        captured["value"] = value

    producer._mock_confluent.produce.side_effect = capture_produce
    _produce(producer, trace_id="my-trace-id-123")

    envelope = json.loads(captured["value"].decode("utf-8"))
    assert envelope["trace_id"] == "my-trace-id-123"


def test_kafka_publish_error_str():
    err = KafkaPublishError("some.topic", "job.viewed", ValueError("boom"))
    assert "job.viewed" in str(err)
    assert "some.topic" in str(err)
