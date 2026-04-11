# MySQL Schema — ER Diagram

**Owner:** Member 7 (Naveen) — Task 3 deliverable 3.5

This diagram is the entity-relationship view of the MySQL side of the
LinkedIn Distributed System. MongoDB collections (`events`,
`messages`, `threads`, `resume_texts`, `ai_task_traces`) are not shown
because they are not relational — see [db-justification.md](db-justification.md)
for why they live in Mongo instead.

> **Schema state:** this diagram reflects the post-`alter_schema.sql`
> state of the database — i.e. the final shape after both
> [schema.sql](../db/mysql/schema.sql) and
> [alter_schema.sql](../db/mysql/alter_schema.sql) have been applied.
> The `applications.status` enum is `submitted | reviewing | interview |
> offer | rejected`, matching the API doc.

GitHub renders Mermaid natively, so the diagram below should appear
as a picture when this file is viewed on github.com.

```mermaid
erDiagram
    MEMBERS {
        varchar member_id PK
        varchar email UK
        varchar password_hash
        varchar first_name
        varchar last_name
        varchar phone
        varchar headline
        varchar location
        text about
        json experience
        json education
        json skills
        varchar profile_photo_url
        text resume_text
        int connections_count
        int profile_views
        timestamp created_at
        timestamp updated_at
    }

    RECRUITERS {
        varchar recruiter_id PK
        varchar company_id
        varchar email UK
        varchar password_hash
        varchar first_name
        varchar last_name
        varchar phone
        varchar company_name
        varchar company_industry
        varchar company_size
        varchar role
        varchar company_website
        timestamp created_at
        timestamp updated_at
    }

    JOBS {
        varchar job_id PK
        varchar company_id
        varchar recruiter_id FK
        varchar title
        text description
        varchar seniority_level
        varchar location
        enum work_mode
        varchar industry
        json skills_required
        enum employment_type
        enum status
        decimal salary_min
        decimal salary_max
        varchar salary_currency
        int views_count
        int applicants_count
        timestamp posted_at
        timestamp created_at
        timestamp updated_at
    }

    APPLICATIONS {
        varchar application_id PK
        varchar job_id FK
        varchar member_id FK
        enum status
        varchar resume_ref
        text resume_text
        text cover_letter
        json answers
        varchar idempotency_key UK
        varchar submission_source
        timestamp created_at
        timestamp updated_at
    }

    CONNECTION_REQUESTS {
        varchar request_id PK
        varchar requester_id FK
        varchar receiver_id FK
        enum status
        varchar message
        timestamp created_at
        timestamp updated_at
    }

    CONNECTIONS {
        varchar connection_id PK
        varchar member_a_id FK
        varchar member_b_id FK
        timestamp created_at
        timestamp updated_at
    }

    IDEMPOTENCY_KEYS {
        varchar idempotency_key PK
        timestamp created_at
    }

    RECRUITERS ||--o{ JOBS : "posts"
    JOBS ||--o{ APPLICATIONS : "receives"
    MEMBERS ||--o{ APPLICATIONS : "submits"
    MEMBERS ||--o{ CONNECTION_REQUESTS : "sends as requester"
    MEMBERS ||--o{ CONNECTION_REQUESTS : "receives"
    MEMBERS ||--o{ CONNECTIONS : "member_a"
    MEMBERS ||--o{ CONNECTIONS : "member_b"
```

## Constraints at a glance

- **Primary keys** (`PK`): every table has one, all `VARCHAR(64)` UUIDs except `idempotency_keys` which uses its own `VARCHAR(255)`.
- **Unique keys** (`UK`):
  - `members.email`
  - `recruiters.email`
  - `applications (job_id, member_id)` — composite, prevents double-apply.
  - `applications.idempotency_key` — consumer-side at-most-once guard for the Kafka `application.submitted` handler. A retry of the same envelope hits this UNIQUE and the insert is treated as a no-op.
  - `connections (member_a_id, member_b_id)` — composite, prevents duplicate friendships. Application layer stores the pair with `member_a_id < member_b_id`.
- **Foreign keys** (`FK`): all on-delete-cascade so removing a recruiter cleanly removes their jobs/applications, and removing a member cleanly removes their applications and connections. This matches the "right to be forgotten" flow the team agreed on.
