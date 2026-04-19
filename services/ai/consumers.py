"""
Kafka consumer handlers for the AI Service.

The shared KafkaConsumer injects a mysql_conn into each handler for
framework-managed idempotency. AI writes go to MongoDB via services.ai.db.

Pattern matches services/application/consumers.py exactly:
- Framework checks idempotency → calls handler → handler writes to MongoDB
  → framework marks_processed in MySQL → framework commits MySQL + Kafka offset.
- If MongoDB write fails, we raise → framework rolls back MySQL → Kafka
  redelivers (up to 3 retries, then DLQ).
"""

from __future__ import annotations

import logging

from services.ai.supervisor import run_shortlist_workflow

logger = logging.getLogger(__name__)


def handle_ai_request(event: dict, mysql_conn) -> None:
    """
    Consume an ai.requested event and run the supervisor.

    Publishing ai.completed is deferred: the supervisor writes the final
    result to ai_task_traces, and a follow-up task (outside this handler
    scope) can publish completion. For MVP, we publish ai.completed inline
    after the supervisor returns.

    Args:
        event: full Kafka envelope (validated by framework)
        mysql_conn: framework-supplied connection (used by framework for
                    idempotency; supervisor uses its own MongoDB client)
    """
    payload = event.get("payload", {})
    entity = event.get("entity", {})

    task_id = entity.get("entity_id")
    trace_id = event.get("trace_id")
    job_id = payload.get("job_id")
    recruiter_id = event.get("actor_id")
    constraints = payload.get("constraints", {})

    if not task_id or not job_id or not recruiter_id:
        raise ValueError("ai.requested payload missing task_id/job_id/recruiter_id")

    logger.info(
        "Handling ai.requested: task=%s trace=%s job=%s recruiter=%s",
        task_id,
        trace_id,
        job_id,
        recruiter_id,
    )

    # Run the workflow — raises on failure → framework retries
    final_result = run_shortlist_workflow(
        task_id=task_id,
        trace_id=trace_id,
        job_id=job_id,
        recruiter_id=recruiter_id,
        constraints=constraints,
    )

    # Publish ai.completed (awaiting_approval) — framework commits MySQL
    # after we return, so this Kafka publish happens inside the handler
    # "transaction" boundary. If publish fails, we raise → retry.
    from shared.events.event_types import EntityType, EventType, TOPIC_FOR_EVENT
    from shared.kafka.producer import KafkaProducer

    producer = KafkaProducer()
    producer.produce_event(
        topic=TOPIC_FOR_EVENT[EventType.AI_COMPLETED],  # → "ai.results"
        event_type=EventType.AI_COMPLETED,
        actor_id="ai-service",
        entity_type=EntityType.AI_TASK,
        entity_id=task_id,
        payload={
            "status": "awaiting_approval",
            "current_step": "outreach_draft_generated",
            "shortlist_count": len(final_result.get("shortlist", [])),
            "job_id": job_id,
        },
        trace_id=trace_id,  # propagate the trace across the whole workflow
    )

    logger.info("ai.completed published: task=%s", task_id)
