// =====================================================================
// LinkedIn Distributed System — MongoDB init script
// Owner: Member 7 (Naveen)
// Task 3 deliverable 3.3
//
// This script runs automatically on first container start via
// docker-entrypoint-initdb.d. It creates each collection explicitly
// (so they show up in `show collections` even before the first insert)
// and then creates the indexes each service will depend on.
//
// The `events` collection stores the Kafka event envelope defined in
// shared/events/envelope.schema.json — the unique index on
// idempotency_key is what guarantees at-most-once DB effects when a
// Kafka consumer retries a message.
// =====================================================================

const dbName = "linkedin_distributed_systems";
const database = db.getSiblingDB(dbName);

// ---------------------------------------------------------------------
// events — audit log of every Kafka envelope consumed by any service
// ---------------------------------------------------------------------
database.createCollection("events");
database.events.createIndex(
    { event_type: 1, timestamp: -1 },
    { name: "idx_events_type_timestamp" }
);
database.events.createIndex(
    { idempotency_key: 1 },
    { name: "uq_events_idempotency_key", unique: true }
);

// ---------------------------------------------------------------------
// messages — individual chat messages within a thread
// ---------------------------------------------------------------------
database.createCollection("messages");
database.messages.createIndex(
    { thread_id: 1, timestamp: -1 },
    { name: "idx_messages_thread_timestamp" }
);

// ---------------------------------------------------------------------
// threads — conversation metadata between 2+ participants
// ---------------------------------------------------------------------
database.createCollection("threads");
database.threads.createIndex(
    { participant_ids: 1 },
    { name: "idx_threads_participant_ids" }
);

// ---------------------------------------------------------------------
// resume_texts — parsed plain-text resume bodies used by AI skills
// ---------------------------------------------------------------------
database.createCollection("resume_texts");
database.resume_texts.createIndex(
    { member_id: 1 },
    { name: "idx_resume_texts_member_id" }
);

// ---------------------------------------------------------------------
// ai_task_traces — per-task execution trace from the hiring assistant
// ---------------------------------------------------------------------
database.createCollection("ai_task_traces");
database.ai_task_traces.createIndex(
    { task_id: 1 },
    { name: "idx_ai_task_traces_task_id" }
);
database.ai_task_traces.createIndex(
    { trace_id: 1 },
    { name: "idx_ai_task_traces_trace_id" }
);

print("linkedin_distributed_systems Mongo init complete: 5 collections, 7 indexes.");
