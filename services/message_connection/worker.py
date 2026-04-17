"""
Standalone Kafka workers for the Messaging & Connection Service async flows.

Examples:
    python -m services.message_connection.worker messages
    python -m services.message_connection.worker connection-requested
    python -m services.message_connection.worker connection-accepted
"""

import sys

from services.message_connection.consumers import (
    handle_connection_accepted,
    handle_connection_requested,
    handle_message_sent,
)


def run_messages_worker() -> None:
    from shared.kafka.consumer import KafkaConsumer

    consumer = KafkaConsumer(
        topics=["message.sent"],
        group_id="messaging-service-messages",
        handler=handle_message_sent,
    )
    consumer.run()


def run_connection_requested_worker() -> None:
    from shared.kafka.consumer import KafkaConsumer

    consumer = KafkaConsumer(
        topics=["connection.requested"],
        group_id="messaging-service-connection-requested",
        handler=handle_connection_requested,
    )
    consumer.run()


def run_connection_accepted_worker() -> None:
    from shared.kafka.consumer import KafkaConsumer

    consumer = KafkaConsumer(
        topics=["connection.accepted"],
        group_id="messaging-service-connection-accepted",
        handler=handle_connection_accepted,
    )
    consumer.run()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "messages"
    if mode == "messages":
        run_messages_worker()
    elif mode == "connection-requested":
        run_connection_requested_worker()
    elif mode == "connection-accepted":
        run_connection_accepted_worker()
    else:
        raise SystemExit(
            "Usage: python -m services.message_connection.worker"
            " [messages|connection-requested|connection-accepted]"
        )
