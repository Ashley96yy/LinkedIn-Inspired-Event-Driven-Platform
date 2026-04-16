# Job Service
**Port:** `8002`  
**Tech:** FastAPI · MySQL · MongoDB · Kafka

---

## Overview

The Job Service handles all job posting operations — CRUD, search, save, and analytics. It is one of the core microservices in the LinkedIn Distributed System. Recruiters create and manage job postings through this service; members search and save jobs. All key actions emit Kafka events for downstream consumers.

---

## Files

```
services/job/
├── __init__.py        Empty package marker
├── main.py            FastAPI app entry point — run on port 8002
├── auth.py            JWT authentication (recruiter + member tokens)
├── models.py          Pydantic request/response models
├── db.py              MySQL + MongoDB data access layer
├── routes.py          All FastAPI route handlers
└── tests/
    └── test_job_services.py   Integration tests
```

---

## Setup

**1. Start dependencies:**
```bash
docker compose up -d
```

**2. Install requirements:**
```bash
pip install -r requirements.txt
```

**3. Run the service:**
```bash
uvicorn services.job.main:app --host 0.0.0.0 --port 8002 --reload
```

**4. Health check:**
```bash
curl http://localhost:8002/health
# → {"status": "ok", "service": "job"}
```

---

## Authentication

The service issues its own JWT tokens for recruiters via `/recruiters/login`.  
Member tokens issued by the Profile Service (port 8001) are also accepted for read operations.

Both token types share the same `JWT_SECRET_KEY` environment variable.

| Token type | Role claim | Can access |
|---|---|---|
| Recruiter token | `role=recruiter` | All endpoints including write/close/dashboard |
| Member token | `role=member` | Read-only: search, get, save, analytics |
| No token | — | `POST /jobs/search` only (public) |

---

## Endpoints

### Auth
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/recruiters/login` | None | Authenticate recruiter, returns JWT |

### Job CRUD
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/jobs/create` | Recruiter | Create a new job posting |
| POST | `/jobs/get` | Optional | Get job by `job_id` — emits `job.viewed` event |
| POST | `/jobs/update` | Recruiter (owner) | Update job fields |
| POST | `/jobs/close` | Recruiter (owner) | Transition status `open → closed` |
| POST | `/jobs/search` | None (public) | Search open jobs with filters |
| POST | `/jobs/byRecruiter` | Any auth | List all jobs by a recruiter |
| POST | `/jobs/save` | Any auth | Save a job — emits `job.saved` event |

### Analytics
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/analytics/recruiter/dashboard` | Recruiter (owner) | Full dashboard: top jobs, low traction, city map, clicks, saves |
| POST | `/analytics/jobs/top` | Any auth | Top N jobs by metric (`applications` / `views` / `saves`) within a window |
| POST | `/analytics/funnel` | Any auth | Conversion funnel: views → saves → applications for a job |
| POST | `/analytics/geo` | Any auth | City/state distribution of applicants for a job |
| POST | `/analytics/jobs/geo` | Any auth | Same as `/analytics/geo` (legacy path kept for compatibility) |
| POST | `/analytics/jobs/saves` | Recruiter (owner) | Saves per day for recruiter's jobs |

---

## Kafka Events

Events are emitted **fire-and-forget on a background thread** — they never block or fail the HTTP response.

| Event | Topic | Trigger |
|---|---|---|
| `job.viewed` | `job.viewed` | `POST /jobs/get` (authenticated user only) |
| `job.saved` | `job.saved` | `POST /jobs/save` |

---

## Analytics Details

### `/analytics/recruiter/dashboard`
Returns all 5 Section 8.1 graph datasets in one call:
- **Top 10 jobs by applications** (MySQL, within window)
- **Top 5 low-traction jobs** (MySQL, open jobs with fewest applications)
- **City distribution** (MySQL JOIN on members.location JSON)
- **Clicks per job** (MongoDB `events` collection, `job.viewed`)
- **Saves per day** (MongoDB `events` collection, `job.saved`)

### `/analytics/jobs/top`
```json
{ "metric": "applications|views|saves", "window_days": 30, "limit": 10 }
```
- `applications` → MySQL `applications` table (recruiter's own jobs)
- `views` → MongoDB `job.viewed` events (system-wide)
- `saves` → MongoDB `job.saved` events (system-wide)

### `/analytics/funnel`
```json
{ "job_id": "...", "window_days": 30 }
```
Returns `views`, `saves`, `applications` counts + conversion percentages (`view_to_save_pct`, `save_to_apply_pct`, `view_to_apply_pct`). Percentages are `null` when the denominator is zero.

### `/analytics/geo`
```json
{ "job_id": "...", "window_days": 30 }
```
Returns city + state breakdown of members who applied to that job, sorted by count descending.

---

## Data Sources

| Data | Source |
|---|---|
| Job postings, applications, members | MySQL (`jobs`, `applications`, `members`, `recruiters` tables) |
| Job views and saves (event log) | MongoDB `events` collection |
| Job save records | MongoDB `saved_jobs` collection |
| Recruiter notes | MongoDB `application_notes` collection |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka broker |
| `MYSQL_HOST` | `127.0.0.1` | MySQL host |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `root` | MySQL user |
| `MYSQL_PASSWORD` | `root` | MySQL password |
| `MYSQL_DATABASE` | `linkedin_distributed_systems` | Database name |
| `MONGO_URI` | `mongodb://localhost:27017` | MongoDB URI |
| `JWT_SECRET_KEY` | `dev-secret-...` | JWT signing key — **must be set in production** |

---

## Running Tests

```bash
# From repo root
python -m pytest services/job/tests/test_job_services.py -v
```

Prerequisites: MySQL running, schema applied (`schema.sql` + `alter_schema.sql`), MongoDB running.

---

## Failure Handling

| Failure | Behaviour |
|---|---|
| Apply to closed job | `409 Conflict` (handled in Application Service) |
| Duplicate job save | `409 Conflict` |
| Recruiter updating another's job | `404 Not Found` (ownership enforced at DB query level) |
| Kafka publish failure | Logged as warning, HTTP response still succeeds |
| DB connection error | `500 Internal Server Error` |
<img width="1115" height="991" alt="image" src="https://github.com/user-attachments/assets/d81fb34a-a0dc-42ac-890a-b06878761ca8" />

