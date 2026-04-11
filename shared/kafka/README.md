# Shared Kafka Library
**Owner: Member 1 (Rahul)**
For use by Members 2–5 (Profile, Job, Application, Messaging/Connection services).

---

## Setup

```bash
pip install confluent-kafka mysql-connector-python
```

Make sure Kafka is running:
```bash
docker compose up -d
python -m shared.kafka.topic_setup  # creates all 9 topics
```

---

## Producing an Event

```python
from shared.kafka import KafkaProducer, APPLICATION_SUBMITTED

producer = KafkaProducer()
producer.produce_event(
    topic="application.submitted",
    event_type=APPLICATION_SUBMITTED,
    actor_id=member_id,
    entity_type="application",
    entity_id=application_id,
    payload={"job_id": job_id, "member_id": member_id, "resume_ref": resume_ref},
)
```

`trace_id` and `idempotency_key` are auto-generated if you don't pass them.
To propagate a trace across a multi-step workflow, pass the same `trace_id` to every event.

**If produce fails**, a `KafkaPublishError` is raised — catch it in your FastAPI handler and return `KAFKA_PUBLISH_FAILED`:

```python
from shared.kafka import KafkaPublishError

try:
    producer.produce_event(...)
except KafkaPublishError as e:
    return {"success": False, "error": {"code": "KAFKA_PUBLISH_FAILED", "details": str(e)}}
```

---

## Writing a Consumer Handler

```python
from shared.kafka import KafkaConsumer

def handle_app_submitted(event: dict, mysql_conn):
    cursor = mysql_conn.cursor()
    cursor.execute(
        "UPDATE jobs SET applicants_count = applicants_count + 1 WHERE job_id = %s",
        (event["payload"]["job_id"],)
    )
    # DO NOT call mysql_conn.commit() — the consumer framework commits for you

consumer = KafkaConsumer(
    topics=["application.submitted"],
    group_id="job-service-app-counter",
    handler=handle_app_submitted,
)
consumer.run()  # blocking — run this as a separate process
```

Run your consumer as a standalone worker:
```bash
python services/job/worker.py
```

---

## How Idempotency Works

Every Kafka message has an `idempotency_key` in the envelope. Before calling your handler, the consumer checks the `idempotency_keys` MySQL table. If the key exists, the message is skipped and the offset is committed. If not, your handler runs, the key is inserted, and both the MySQL transaction and Kafka offset are committed atomically.

**This means:** if Kafka redelivers a message after a crash, your handler will not be called a second time. You do not need to write any duplicate-prevention logic in your handler.

---

## How Errors and Retries Work

If your handler raises an exception, the consumer will retry the message up to **3 times** without committing the Kafka offset (so Kafka redelivers). After 3 failures, the message is routed to `{topic}.dlq` (dead-letter queue) and the offset is committed so the consumer moves on.

**Do not catch and swallow errors in your handler.** Let them propagate so the retry/DLQ logic kicks in.

---

## Event Types

```python
from shared.kafka import (
    JOB_VIEWED, JOB_SAVED,
    APPLICATION_SUBMITTED, APPLICATION_STATUS_UPDATED,
    MESSAGE_SENT, CONNECTION_REQUESTED, CONNECTION_ACCEPTED,
    AI_REQUESTED, AI_COMPLETED,
)
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka broker |
| `MYSQL_HOST` | `127.0.0.1` | MySQL host |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `root` | MySQL user |
| `MYSQL_PASSWORD` | `root` | MySQL password |
| `MYSQL_DATABASE` | `linkedin_distributed_systems` | DB name |

See `shared/kafka/config.py` for full defaults.

---

## Topic Reference

| Topic | Partitions | Your service |
|---|---|---|
| `job.viewed` | 3 | Member 3 produces, Member 7 consumes |
| `job.saved` | 1 | Member 3 produces, Member 7 consumes |
| `application.submitted` | 3 | Member 4 produces, Member 6 + Member 7 consume |
| `application.status.updated` | 1 | Member 4 produces, Member 7 + Notification consume |
| `message.sent` | 3 | Member 5 produces, Member 7 + Notification consume |
| `connection.requested` | 1 | Member 5 produces, Member 7 consumes |
| `connection.accepted` | 1 | Member 5 produces, Member 7 consumes |
| `ai.requests` | 1 | Member 6 Agent Service produces + consumes |
| `ai.results` | 1 | Member 6 Hiring Assistant produces + consumes |
