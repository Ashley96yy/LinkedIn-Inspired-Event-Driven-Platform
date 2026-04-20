# AI Service — LinkedIn Distributed System

**Owner:** Member 6 (Ruchika Chaurasia)
**Port:** 8005
**Language:** Python 3.12 + FastAPI
**AI stack:** spaCy (en_core_web_sm) + scikit-learn TF-IDF cosine similarity
**No external LLM APIs required** — all extraction and matching runs locally.

---

## Purpose

Provides the Agentic AI layer described in Section 5.7 of the API documentation. The service:

1. Exposes two standalone AI "skills" via REST (`/ai/parse-resume`, `/ai/match-candidates`)
2. Orchestrates a multi-step *Hiring Assistant* workflow via Kafka (`ai.requests` → supervisor → `ai.results`)
3. Streams workflow progress to the recruiter UI over WebSocket (`/ai/ws/{task_id}`)
4. Supports human-in-the-loop approval before recruiter-facing output is finalized
5. Collects match-quality and approval-rate metrics for the analytics dashboard

## Architecture

┌──────────┐   POST /ai/tasks/submit    ┌─────────────┐
│ Recruiter│ ─────────────────────────> │ routes.py   │
│    UI    │                            │  (FastAPI)  │
│  (WS)    │ <── GET /ai/ws/{task_id} ─ └──────┬──────┘
└──────────┘                                   │ produces
v
┌───────────────────┐
│   ai.requests     │ (Kafka)
└───────────────────┘
│ consumes
v
┌───────────────────┐
│    worker.py      │
│  (KafkaConsumer)  │
└──────────┬────────┘
│ calls
v
┌───────────────────┐
│   supervisor.py   │
│ (orchestrator)    │
└──┬────────┬───────┘
│        │
┌───────v─┐  ┌───v──────────┐
│ Resume  │  │ Matcher      │
│ Parser  │  │ (TF-IDF)     │
│ (spaCy) │  │              │
└─────────┘  └──────────────┘
│
writes each step  │
v
┌─────────────────────┐
│ ai_task_traces      │ (MongoDB)
│ resume_texts        │ (read)
└─────────────────────┘
│ publishes
v
┌───────────────────┐
│   ai.results      │ (Kafka)
└───────────────────┘

## Multi-Step Workflow

When a recruiter submits a `candidate_shortlist_outreach` task:

1. `ai.requested` event hits Kafka
2. Supervisor fetches job context from MySQL + candidate profiles
3. Resume Parser extracts skills/experience/education from each candidate's `resume_text`
4. Matcher ranks candidates by TF-IDF cosine similarity of skills
5. Top-N shortlist + outreach draft generated
6. Supervisor publishes `ai.completed` with status `awaiting_approval`
7. WebSocket pushes progress updates to UI at each step
8. Recruiter calls `/ai/tasks/approve` with approved/edited output
9. Task finalized; final result available at `/ai/tasks/result`

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/ai/parse-resume` | Run Resume Parser skill standalone |
| POST | `/ai/match-candidates` | Run Job-Candidate Matcher standalone |
| POST | `/ai/tasks/submit` | Queue a multi-step AI task |
| POST | `/ai/tasks/status` | Check task status |
| POST | `/ai/tasks/approve` | Human approval of generated output |
| POST | `/ai/tasks/result` | Fetch final completed result |
| GET  | `/ai/ws/{task_id}` | WebSocket: live progress updates |
| GET  | `/health` | Service health check |

## Data Storage

- **MongoDB `resume_texts`** (read): 10k resumes — 2,484 real, 7,516 synthetic
- **MongoDB `ai_task_traces`** (write): persists every workflow step with `task_id`, `trace_id`, step name, result, timestamp
- **MongoDB `ai_metrics`** (write): match-quality scores and approval decisions for dashboard
- **MySQL `idempotency_keys`** (framework): handled automatically by `shared.kafka.KafkaConsumer`

## Running the Service

See `../../docs/` for system-level setup. Service-specific:

```bash
# API server (FastAPI)
uvicorn services.ai.main:app --host 0.0.0.0 --port 8005 --reload

# Kafka consumer worker (separate process)
python -m services.ai.worker
```

## Testing

```bash
# Unit tests (no DB)
pytest tests/test_ai_resume_parser.py tests/test_ai_matching.py -v

# Integration tests (requires Docker stack + seed data)
pytest services/ai/tests/ -v
```

## Performance Targets

- Resume parsing: < 2 seconds per resume (achieved: ~300ms average)
- Matching: < 5 seconds for 100 candidates (achieved: ~800ms for 100)

## Metrics Dashboard (Task 32)

The service exposes aggregated metrics via four POST endpoints. All require
no authentication for MVP; the body reserves `recruiter_id` for future filtering.

### Endpoints

| Method | Path | Returns |
|---|---|---|
| POST | `/ai/metrics/dashboard` | Full dashboard — all four sections bundled |
| POST | `/ai/metrics/dashboard/approval` | Approval rate + decision breakdown |
| POST | `/ai/metrics/dashboard/quality` | Match score stats + distribution |
| POST | `/ai/metrics/dashboard/workflow` | Tasks by status + avg duration |

### Example — full dashboard

```bash
curl -X POST http://localhost:8005/ai/metrics/dashboard \
  -H "Content-Type: application/json" \
  -d '{}' | python -m json.tool
```

Sample response:
```json
{
  "overview": {
    "total_tasks": 14,
    "tasks_last_24h": 5,
    "approval_rate_percentage": 85.71,
    "avg_top_match_score": 0.6742
  },
  "approval": {
    "total_approvals": 12,
    "total_rejections": 2,
    "total_decisions": 14,
    "approval_rate_percentage": 85.71,
    "decisions_by_status": {"approved": 12, "rejected": 2}
  },
  "quality": { "...": "..." },
  "workflow": { "...": "..." }
}
```

### Data sources

- `ai_task_traces` (MongoDB): per-task workflow state, status, timestamps
- `ai_metrics` (MongoDB): per-task match quality + approval events, recorded
  by the supervisor and the approval endpoint respectively