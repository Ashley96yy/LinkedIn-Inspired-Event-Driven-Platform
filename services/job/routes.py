"""
FastAPI route handlers for the Job Service.
All endpoints use POST per the project API contract.

Kafka events emitted (fire-and-forget, never block the response):
  - job.viewed  → POST /jobs/get
  - job.saved   → POST /jobs/save
"""

import logging
import os
import threading
import time
from typing import List, Optional, Tuple
from datetime import datetime, timezone


from fastapi import APIRouter, Depends, HTTPException

from services.job import db
from services.job.auth import (
    create_access_token,
    get_current_recruiter,
    get_current_user,
    get_optional_user,
)
from services.job.models import (
    CloseJobRequest,
    CreateJobRequest,
    GeoAnalyticsRequest,
    GetJobRequest,
    JobResponse,
    JobsByRecruiterRequest,
    RecruiterCreateRequest,
    RecruiterDashboardRequest,
    RecruiterDashboardResponse,
    RecruiterLoginRequest,
    SaveJobRequest,
    SearchJobRequest,
    TokenResponse,
    TopJobsRequest,
    UpdateJobRequest,
    FunnelRequest,
    FunnelResponse,
)
from shared.kafka.producer import KafkaProducer
from shared.redis.cache import cache_aside, cache_delete
from shared.redis.keys import CacheKey
from shared.redis.config import TTL

logger = logging.getLogger(__name__)
_kafka_producer = KafkaProducer()
_job_owner_cache: dict[str, tuple[str, float]] = {}
_JOB_OWNER_CACHE_TTL_SECONDS = 300.0


router = APIRouter()


def _redis_enabled() -> bool:
    return os.getenv("REDIS_ENABLED", "true").lower() == "true"


def _kafka_enabled() -> bool:
    return os.getenv("KAFKA_ENABLED", "true").lower() == "true"


# ---------------------------------------------------------------------------
# Kafka producer (fire-and-forget helper)
# ---------------------------------------------------------------------------


def _emit_kafka_event(
    topic: str,
    event_type: str,
    actor_id: str,
    entity_type: str,
    entity_id: str,
    payload: dict,
    trace_id: Optional[str] = None,
) -> None:
    """Produce a Kafka event on a background thread — never blocks the caller."""

    def _produce():
        try:
            _kafka_producer.produce_event(
                topic=topic,
                event_type=event_type,
                actor_id=actor_id,
                entity_type=entity_type,
                entity_id=entity_id,
                payload=payload,
                trace_id=trace_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Kafka emit failed for %s on %s: %s", event_type, topic, exc)

    threading.Thread(target=_produce, daemon=True).start()


def _get_job_recruiter_cached(job_id: str) -> Optional[str]:
    now = time.time()
    cached = _job_owner_cache.get(job_id)
    if cached and cached[1] > now:
        return cached[0]
    if cached:
        _job_owner_cache.pop(job_id, None)

    job = db.get_job(job_id)
    recruiter_id = job.get("recruiter_id") if job else None
    if recruiter_id:
        _job_owner_cache[job_id] = (recruiter_id, now + _JOB_OWNER_CACHE_TTL_SECONDS)
    return recruiter_id


# ---------------------------------------------------------------------------
# Recruiter auth
# ---------------------------------------------------------------------------


@router.post("/recruiters/create", response_model=TokenResponse, status_code=201)
def create_recruiter(req: RecruiterCreateRequest):
    """
    Register a new recruiter account and return a JWT.

    - Hashes the password and inserts a row into `recruiters`.
    - Returns a token (role='recruiter') so the client is immediately
      authenticated after sign-up — no separate login step needed.
    - Returns 409 if the email is already registered.
    """
    try:
        recruiter = db.create_recruiter(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    token = create_access_token({"sub": recruiter["recruiter_id"], "role": "recruiter"})
    return {
        "access_token": token,
        "token_type": "bearer",
        "recruiter_id": recruiter["recruiter_id"],
    }


@router.post("/recruiters/login", response_model=TokenResponse)
def recruiter_login(req: RecruiterLoginRequest):
    """
    Authenticate a recruiter and return a JWT.
    The token carries role='recruiter' so write endpoints can distinguish
    recruiters from members.
    """
    recruiter = db.get_recruiter_by_email(req.email)
    if recruiter is None or not db.verify_password(
        req.password, recruiter["password_hash"]
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": recruiter["recruiter_id"], "role": "recruiter"})
    return {
        "access_token": token,
        "token_type": "bearer",
        "recruiter_id": recruiter["recruiter_id"],
    }


# ---------------------------------------------------------------------------
# Job CRUD
# ---------------------------------------------------------------------------


@router.post("/jobs/create", response_model=JobResponse, status_code=201)
def create_job(
    req: CreateJobRequest,
    recruiter_id: str = Depends(get_current_recruiter),
):
    """Create a new job posting. Requires recruiter authentication."""
    try:
        job = db.create_job(recruiter_id, req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return job


@router.post("/jobs/get", response_model=JobResponse)
def get_job(
    req: GetJobRequest,
    current_user: Optional[Tuple[str, str]] = Depends(get_optional_user),
):
    if _redis_enabled():
        job = cache_aside(
            key=CacheKey.job(req.job_id),
            loader=lambda: db.get_job(req.job_id),
            ttl=TTL["job"],
        )
    else:
        job = db.get_job(req.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    if current_user is not None:
        actor_id, _ = current_user
        # Exclude recruiter self-views from engagement metrics and clickstream events.
        if actor_id != job["recruiter_id"]:
            db.increment_job_views(req.job_id)
            db.log_event(
                event_type="job.viewed",
                actor_id=actor_id,
                entity={"entity_type": "job", "entity_id": req.job_id},
                payload={"city": None, "state": None, "source": "job_service"},
            )
            if _kafka_enabled():
                _emit_kafka_event(
                    topic="job.viewed",
                    event_type="job.viewed",
                    actor_id=actor_id,
                    entity_type="job",
                    entity_id=req.job_id,
                    payload={
                        "city": None,
                        "state": None,
                        "source": "job_service",
                    },
                )

    return job


@router.post("/events/ingest")
def ingest_event(
    req: dict,
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    # Ensure actor_id matches the authenticated user
    actor_id = req.get("actor_id")
    if actor_id and actor_id != current_user[0]:
        raise HTTPException(
            status_code=403, detail="Not authorized to ingest events for this actor"
        )
    event_type = req.get("event_type")
    actor_id = req.get("actor_id")
    entity = req.get("entity") or {}
    payload = req.get("payload") or {}
    trace_id = req.get("trace_id")

    if not event_type or not actor_id or not entity.get("entity_id"):
        raise HTTPException(status_code=422, detail="Missing required event fields")

    db.log_event(
        event_type=event_type,
        actor_id=actor_id,
        entity=entity,
        payload=payload,
        trace_id=trace_id,
    )

    should_emit = True
    if event_type == "job.viewed":
        job_id = entity.get("entity_id")
        if isinstance(job_id, str):
            try:
                recruiter_id = _get_job_recruiter_cached(job_id)
                if recruiter_id and recruiter_id == actor_id:
                    should_emit = False
            except Exception:  # noqa: BLE001
                # Best-effort exclusion: on lookup/cache failure, keep ingest path non-blocking.
                should_emit = True

    if _kafka_enabled() and should_emit:
        _emit_kafka_event(
            topic=event_type,
            event_type=event_type,
            actor_id=actor_id,
            entity_type=entity.get("entity_type", "job"),
            entity_id=entity["entity_id"],
            payload=payload,
            trace_id=trace_id,
        )

    return {"status": "ok"}


@router.post("/jobs/update", response_model=JobResponse)
def update_job(
    req: UpdateJobRequest,
    recruiter_id: str = Depends(get_current_recruiter),
):
    updates = req.model_dump(exclude_unset=True)
    try:
        job = db.update_job(req.job_id, recruiter_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found or you do not own this job",
        )
    cache_delete(CacheKey.job(req.job_id))  # invalidate stale cache
    return job


@router.post("/jobs/close", response_model=JobResponse)
def close_job(
    req: CloseJobRequest,
    recruiter_id: str = Depends(get_current_recruiter),
):
    job = db.close_job(req.job_id, recruiter_id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found, already closed, or you do not own this job",
        )
    cache_delete(CacheKey.job(req.job_id))  # invalidate stale cache
    return job


@router.post("/jobs/search", response_model=List[JobResponse])
def search_jobs(req: SearchJobRequest):
    """
    Search open jobs with optional filters.
    No authentication required — this is a public endpoint.
    """
    return db.search_jobs(
        keyword=req.keyword,
        location=req.location,
        employment_type=req.employment_type,
        industry=req.industry,
        work_mode=req.work_mode,
        seniority_level=req.seniority_level,
        salary_min=req.salary_min,
        salary_max=req.salary_max,
        limit=req.limit,
        offset=req.offset,
    )


@router.post("/jobs/byRecruiter", response_model=List[JobResponse])
def jobs_by_recruiter(
    req: JobsByRecruiterRequest,
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    """
    List all jobs posted by a specific recruiter (any status).
    Requires authentication (recruiter or member).
    """
    return db.get_jobs_by_recruiter(req.recruiter_id, req.limit, req.offset)


@router.post("/jobs/save")
def save_job(
    req: SaveJobRequest,
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    """
    Save a job for the authenticated user (member or recruiter).
    Emits a job.saved Kafka event and records the save in MongoDB.
    Returns 409 if the job has already been saved.
    """
    actor_id, _ = current_user

    job = db.get_job(req.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] != "open":
        raise HTTPException(status_code=409, detail="Cannot save a closed job")

    newly_saved = db.save_job_for_member(actor_id, req.job_id)
    if not newly_saved:
        raise HTTPException(status_code=409, detail="Job already saved")

    db.log_event(
        event_type="job.saved",
        actor_id=actor_id,
        entity={"entity_type": "job", "entity_id": req.job_id},
        payload={
            "saved_at": str(datetime.now(timezone.utc)),
            "source": "job_service",
        },
    )

    if _kafka_enabled():
        _emit_kafka_event(
            topic="job.saved",
            event_type="job.saved",
            actor_id=actor_id,
            entity_type="job",
            entity_id=req.job_id,
            payload={
                "saved_at": str(datetime.now(timezone.utc)),
                "source": "job_service",
            },
        )

    return {"message": "Job saved successfully", "job_id": req.job_id}


@router.get("/jobs/saved", response_model=List[JobResponse])
def get_saved_jobs(
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    """
    Return all jobs saved by the authenticated member, most recently saved first.
    """
    actor_id, _ = current_user
    return db.get_saved_jobs_for_member(actor_id)


# ---------------------------------------------------------------------------
# Analytics / Recruiter dashboard
# ---------------------------------------------------------------------------


@router.post(
    "/analytics/recruiter/dashboard",
    response_model=RecruiterDashboardResponse,
)
def recruiter_dashboard(
    req: RecruiterDashboardRequest,
    recruiter_id: str = Depends(get_current_recruiter),
):
    """
    Recruiter analytics dashboard:
      - Top 10 jobs by applications in window
      - Top 5 low-traction open jobs (fewest applications)
      - City distribution of applicants (for the top job)
      - Clicks per job (from MongoDB job.viewed event log)
      - Saved-jobs count per day (from MongoDB job.saved event log)

    Only the authenticated recruiter can view their own dashboard.
    """
    if req.recruiter_id != recruiter_id:
        raise HTTPException(
            status_code=403, detail="Cannot view another recruiter's dashboard"
        )

    dashboard = db.get_recruiter_dashboard(req.recruiter_id, req.window_days)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Recruiter not found")

    return dashboard


@router.post("/analytics/jobs/top", response_model=List[dict])
def top_jobs(
    req: TopJobsRequest,
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    if req.metric == "applications":
        recruiter_id, _ = current_user
        return db.get_top_jobs_by_applications(recruiter_id, req.limit, req.window_days)
    elif req.metric == "views":
        return db.get_top_jobs_by_views(req.limit, req.window_days)
    elif req.metric == "saves":
        return db.get_top_jobs_by_saves(req.limit, req.window_days)
    else:
        raise HTTPException(
            status_code=422, detail="metric must be applications, views, or saves"
        )


@router.post("/analytics/geo", response_model=List[dict])
def geo_analytics_alias(
    req: GeoAnalyticsRequest,
    _current_user: Tuple[str, str] = Depends(get_current_user),
):
    """Alias for /analytics/jobs/geo — matches the project API spec path."""
    return db.get_city_distribution(req.job_id, req.window_days)


@router.post("/analytics/jobs/geo", response_model=List[dict])
def job_geo_analytics(
    req: GeoAnalyticsRequest,
    _current_user: Tuple[str, str] = Depends(get_current_user),
):
    """
    City-wise applicant distribution for a specific job posting.
    Any authenticated user may query.
    """
    return db.get_city_distribution(req.job_id, req.window_days)


@router.post("/analytics/jobs/saves", response_model=List[dict])
def saves_analytics(
    req: RecruiterDashboardRequest,
    recruiter_id: str = Depends(get_current_recruiter),
):
    """
    Saves-per-day for the recruiter's jobs.
    Returns daily counts within the requested window.
    """
    if req.recruiter_id != recruiter_id:
        raise HTTPException(
            status_code=403, detail="Cannot view another recruiter's analytics"
        )
    return db.get_saves_per_day(recruiter_id, req.window_days)


@router.post("/analytics/funnel", response_model=FunnelResponse)
def application_funnel(
    req: FunnelRequest,
    current_user: Tuple[str, str] = Depends(get_current_user),
):
    data = db.get_funnel(req.job_id, req.window_days)
    return FunnelResponse(**data)
