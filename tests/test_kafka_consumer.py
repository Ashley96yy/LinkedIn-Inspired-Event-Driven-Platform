"""tests/test_kafka_consumer.py"""
import json
import pytest
from unittest.mock import MagicMock, patch, call

from shared.kafka.envelope import build_envelope, APPLICATION_SUBMITTED


def _make_envelope(**overrides):
    kwargs = dict(
        event_type=APPLICATION_SUBMITTED,
        actor_id="member-001",
        entity_type="application",
        entity_id="app-001",
        payload={"job_id": "job-001"},
        idempotency_key="idem-key-001",
    )
    kwargs.update(overrides)
    return build_envelope(**kwargs)


def _make_msg(envelope: dict, topic="application.submitted", error=None):
    msg = MagicMock()
    msg.value.return_value  = json.dumps(envelope).encode("utf-8")
    msg.topic.return_value  = topic
    msg.partition.return_value = 0
    msg.offset.return_value    = 42
    msg.error.return_value  = error
    return msg


@pytest.fixture
def consumer_under_test():
    """Build a KafkaConsumer with all external deps mocked."""
    with patch("shared.kafka.consumer.ConfluentConsumer") as mock_consumer_cls, \
         patch("shared.kafka.consumer.KafkaProducer")     as mock_producer_cls, \
         patch("shared.kafka.consumer.mysql.connector.connect") as mock_mysql, \
         patch("shared.kafka.consumer.signal.signal"):

        mock_confluent = MagicMock()
        mock_consumer_cls.return_value = mock_confluent

        mock_producer = MagicMock()
        mock_producer_cls.return_value = mock_producer

        mock_conn = MagicMock()
        mock_mysql.return_value = mock_conn

        from shared.kafka.consumer import KafkaConsumer

        handler = MagicMock()
        c = KafkaConsumer(
            topics=["application.submitted"],
            group_id="test-group",
            handler=handler,
        )
        c._mock_confluent = mock_confluent
        c._mock_conn      = mock_conn
        c._mock_producer  = mock_producer
        c._handler        = handler
        yield c


def _run_one_message(consumer, msg):
    """Feed one message through _handle_message directly."""
    consumer._handle_message(msg)


def test_consumer_calls_handler_on_valid_message(consumer_under_test):
    c = consumer_under_test
    with patch("shared.kafka.consumer.is_duplicate", return_value=False), \
         patch("shared.kafka.consumer.mark_processed"):
        msg = _make_msg(_make_envelope())
        _run_one_message(c, msg)
    c._handler.assert_called_once()
    event_arg = c._handler.call_args[0][0]
    assert event_arg["event_type"] == APPLICATION_SUBMITTED


def test_consumer_skips_duplicate_idempotency_key(consumer_under_test):
    c = consumer_under_test
    with patch("shared.kafka.consumer.is_duplicate", return_value=True):
        msg = _make_msg(_make_envelope())
        _run_one_message(c, msg)
    c._handler.assert_not_called()
    c._mock_confluent.commit.assert_called_once_with(message=msg, asynchronous=False)


def test_consumer_commits_offset_after_success(consumer_under_test):
    c = consumer_under_test
    with patch("shared.kafka.consumer.is_duplicate", return_value=False), \
         patch("shared.kafka.consumer.mark_processed"):
        msg = _make_msg(_make_envelope())
        _run_one_message(c, msg)
    c._mock_confluent.commit.assert_called_once_with(message=msg, asynchronous=False)
    c._mock_conn.commit.assert_called_once()


def test_consumer_does_not_commit_offset_on_handler_error(consumer_under_test):
    c = consumer_under_test
    c._handler.side_effect = ValueError("handler blew up")
    with patch("shared.kafka.consumer.is_duplicate", return_value=False), \
         patch("shared.kafka.consumer.mark_processed"):
        msg = _make_msg(_make_envelope())
        _run_one_message(c, msg)
    # Offset should NOT be committed on first failure (retry pending)
    c._mock_confluent.commit.assert_not_called()
    c._mock_conn.rollback.assert_called_once()


def test_consumer_sends_to_dlq_after_max_retries(consumer_under_test):
    c = consumer_under_test
    c._handler.side_effect = ValueError("persistent failure")
    envelope = _make_envelope(idempotency_key="idem-dlq-test")
    msg = _make_msg(envelope)
    msg_key = f"application.submitted-0-42"

    with patch("shared.kafka.consumer.is_duplicate", return_value=False), \
         patch("shared.kafka.consumer.mark_processed"):
        # Simulate MAX_RETRIES already reached
        from shared.kafka.consumer import MAX_RETRIES
        c._retry_counts[msg_key] = MAX_RETRIES - 1
        _run_one_message(c, msg)

    # After max retries, offset IS committed and DLQ producer is called
    c._mock_confluent.commit.assert_called_once_with(message=msg, asynchronous=False)
    c._mock_producer._producer.produce.assert_called_once()
    dlq_topic = c._mock_producer._producer.produce.call_args[1]["topic"]
    assert dlq_topic == "application.submitted.dlq"
