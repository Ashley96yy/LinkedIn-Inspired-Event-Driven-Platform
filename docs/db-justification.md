# Database Choice & Indexing Justification

**Owner:** Member 7 (Naveen) — Task 3 deliverable 3.4

This document explains why the LinkedIn Distributed System uses a
polyglot persistence setup (MySQL + MongoDB), which data lives where,
and why each secondary index exists.

---

## 1. Why MySQL for the transactional core

The following entities live in MySQL:

- `members`
- `recruiters`
- `jobs`
- `applications`
- `connection_requests`
- `connections`
- `idempotency_keys`

All of these are **transactional, relational, and integrity-critical**:

1. **Strong referential integrity.** An `application` row is meaningless
   without both a valid `job` and a valid `member`; a `job` without a
   recruiter is an orphan. InnoDB foreign keys enforce these
   relationships at the storage layer so bad data cannot be written
   even if an application service has a bug.
2. **Multi-row, multi-table writes need ACID.** Accepting a connection
   request is a two-step operation: mark the `connection_request` as
   `accepted` *and* insert a row into `connections`. These must either
   both happen or neither happen — exactly what an InnoDB transaction
   gives us.
3. **Uniqueness constraints we actually rely on.** A member cannot
   apply to the same job twice (`UNIQUE (job_id, member_id)`), and two
   members cannot register with the same email
   (`UNIQUE (email)`). These are enforced atomically at the DB level,
   so even a race between two concurrent application services still
   results in exactly one row.
4. **JOINs dominate the query shape.** Recruiter dashboards read
   applications joined with member profiles; members' "my applications"
   views read applications joined with jobs and recruiters. These are
   classic relational queries and SQL is the right tool.
5. **Idempotency table needs a fast primary-key lookup.** Every Kafka
   consumer writes into `idempotency_keys` inside the same transaction
   as its business write, so retries become a no-op. Putting this in
   MySQL keeps the idempotency check + business write in a single
   ACID transaction — which is exactly the guarantee we want.

### Note on JSON columns for `experience` and `education`

These two fields were deliberately **not normalized** into separate
tables. The team agreed that:

- We never filter, sort, or JOIN on experience/education contents.
- They are always fetched as one whole blob when rendering a profile.
- Edits are always whole-blob replacements driven by the profile UI.

A JSON column is the right fit: it keeps the schema simple, avoids
N+1 reads when loading a profile, and still gives us the option to
index specific JSON paths later if a query pattern emerges.

---

## 2. Why MongoDB for events, messaging, AI traces, and resumes

The following collections live in MongoDB:

- `events`
- `messages`
- `threads`
- `resume_texts`
- `ai_task_traces`

These workloads share three properties that make them a poor fit for
MySQL and a natural fit for a document store:

1. **High write volume, append-mostly.** Every Kafka envelope consumed
   by every service is persisted to `events` as an audit trail. Every
   chat message is an insert. Every AI skill invocation emits trace
   records. These are firehose-style writes where horizontal scale
   and cheap inserts matter more than complex JOINs.
2. **Flexible, evolving schemas.** The `payload` inside a Kafka
   envelope varies per `event_type` — an `application.submitted`
   payload is structurally different from a `message.sent` payload.
   Forcing these into a fixed SQL schema would mean either dozens of
   sparse columns or a `payload_json TEXT` column that we can't query.
   MongoDB lets us store each document in its natural shape and still
   query inside it.
3. **Nested / list-valued fields are first-class.** A `thread`
   naturally has an array of `participant_ids`; a `resume_text`
   contains nested sections; an `ai_task_trace` contains an ordered
   list of tool-call steps. Representing these in MongoDB is direct;
   in MySQL it would require either JSON columns (losing query
   expressivity) or join tables (losing the document-level atomicity
   we want).

### `idempotency_key` is unique in `events` on purpose

The Kafka envelope spec (see `shared/events/envelope.schema.json`)
requires every message to carry an `idempotency_key`. The unique
index on `events.idempotency_key` is the consumer-side enforcement
of at-most-once DB effects: if a consumer retries a message after a
partial failure, the second insert fails with a duplicate-key error
and the consumer treats that as "already processed."

---

## 3. Indexing strategy

### MySQL — `db/mysql/indexes.sql`

| Index | Table | Query it serves |
|---|---|---|
| `idx_jobs_location_type_status (location, employment_type, status)` | `jobs` | Member-facing job search with filters. Leftmost-prefix rule means this one index covers "jobs in Hyderabad", "full-time jobs in Hyderabad", and "open full-time jobs in Hyderabad" without needing three indexes. |
| `idx_applications_job_id (job_id)` | `applications` | Recruiter dashboard: "show me everyone who applied to my job". |
| `idx_applications_member_id (member_id)` | `applications` | Member dashboard: "show me every job I've applied to". |
| `idx_connection_requests_requester_receiver (requester_id, receiver_id)` | `connection_requests` | Dedupe check before creating a new request — "have I already invited this person?" |
| `idx_jobs_recruiter_id (recruiter_id)` | `jobs` | Recruiter dashboard: "show me every job I've posted". |
| `idx_jobs_industry (industry)` | `jobs` | Member-facing industry filter on the job search page ("show me Finance roles"). Added in `alter_schema.sql` alongside the `industry` column. |
| `idx_jobs_work_mode (work_mode)` | `jobs` | Member-facing remote/hybrid/onsite filter ("remote only"). Added in `alter_schema.sql` alongside the `work_mode` enum column. |

PKs and UNIQUE constraints are defined in `schema.sql` / `alter_schema.sql`
and already create their own indexes (`members.email`,
`applications (job_id, member_id)`, `applications.idempotency_key`, etc.)
so they are not repeated in `indexes.sql`.

### Why `applications.idempotency_key` is UNIQUE

The Kafka `application.submitted` consumer inserts one row into
`applications` per envelope it processes. If the consumer crashes
after the DB write but before committing the Kafka offset, the same
envelope will be redelivered. The `UNIQUE` constraint on
`applications.idempotency_key` (added in `alter_schema.sql`) means the
retry's insert fails with a duplicate-key error, which the consumer
catches and treats as "already processed" — giving us at-most-once DB
effects on top of at-least-once Kafka delivery. This is the same
pattern used on `events.idempotency_key` in MongoDB (see §2).

### MongoDB — `db/mongo/init.js`

| Collection | Index | Query it serves |
|---|---|---|
| `events` | `{ event_type: 1, timestamp: -1 }` | Analytics replay / debugging — "give me the last N `application.submitted` events". |
| `events` | `{ idempotency_key: 1 }` **unique** | Consumer-side at-most-once enforcement (see §2). |
| `messages` | `{ thread_id: 1, timestamp: -1 }` | Render a conversation newest-first for a given thread. |
| `threads` | `{ participant_ids: 1 }` | "Show me all threads this member is part of." Multi-key index over the array. |
| `resume_texts` | `{ member_id: 1 }` | Fetch the latest parsed resume for a member before running an AI skill. |
| `ai_task_traces` | `{ task_id: 1 }` | Debug a single AI task end-to-end. |
| `ai_task_traces` | `{ trace_id: 1 }` | Correlate an AI task back to the originating workflow across services. |

### General indexing rules we followed

- **Index only for known query patterns.** Every index above maps to
  a query already in the service design. We did not add speculative
  indexes — each one costs write amplification.
- **Composite indexes ordered by the most selective leading column**,
  respecting the leftmost-prefix rule so one index covers multiple
  query variants.
- **Unique indexes do double duty** as both a constraint and a lookup
  path — we get the correctness guarantee and the query acceleration
  from a single structure.
