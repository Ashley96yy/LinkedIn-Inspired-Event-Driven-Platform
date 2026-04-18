import logging
import sys

from services.application.consumers import (
    handle_application_status_updated,
    handle_application_submitted,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s"
)

"""
Standalone Kafka workers for the Application Service async flows.

Examples:
    python -m services.application.worker submitted
    python -m services.application.worker status
"""


def run_submitted_worker() -> None:
    from shared.kafka.consumer import KafkaConsumer

    consumer = KafkaConsumer(
        topics=["application.submitted"],
        group_id="application-service-submitted",
        handler=handle_application_submitted,
    )
    consumer.run()


def run_status_worker() -> None:
    from shared.kafka.consumer import KafkaConsumer

    consumer = KafkaConsumer(
        topics=["application.status.updated"],
        group_id="application-service-status",
        handler=handle_application_status_updated,
    )
    consumer.run()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "submitted"
    if mode == "submitted":
        run_submitted_worker()
    elif mode == "status":
        run_status_worker()
    else:
        raise SystemExit(
            "Usage: python -m services.application.worker [submitted|status]"
        )
