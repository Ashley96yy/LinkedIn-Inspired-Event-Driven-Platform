"""
FastAPI route handlers for the Application Service.
All endpoints use POST as specified in the project API contract.
"""

import logging
import os
import uuid

from fastapi import APIRouter, HTTPException, Depends, Query
from mysql.connector.errors import PoolError

from services.application import db
from services.application.auth import get_current_member, get_current_recruiter
from shared.redis.cache import cache_get, cache_set

from services.application.models import (
    AddApplicationNoteRequest,
    AddNoteResponse,
    ApplicationResponse,
    ApplicationsByJobRequest,
    ApplicationsByMemberRequest,
    GetApplicationRequest,
    PaginatedApplicationsResponse,
    SubmitApplicationRequest,
    SubmitApplicationResponse,
    UpdateApplicationStatusRequest,
    UpdateStatusResponse,
)

router = APIRouter()
logger = logging.getLogger(__name__)
_producer = None


class _NoOpProducer:
    # Used when KAFKA_ENABLED=false (benchmark runs). Keeps the submit path
    # green without emitting events; AI worker simply receives nothing.
    def produce_event(self, topic, **kwargs):
        logger.debug("KAFKA_ENABLED=false: skipping produce topic=%s", topic)
        return {}


def _get_producer():
    global _producer
    if os.getenv("KAFKA_ENABLED", "true").lower() in ("false", "0", "no"):
        return _NoOpProducer()
    if _producer is None:
        from shared.kafka.producer import KafkaProducer

        _producer = KafkaProducer()
    return _producer


def _redis_enabled() -> bool:
    return os.getenv("REDIS_ENABLED", "true").lower() == "true"


@router.post(
    "/applications/submit",
    response_model=SubmitApplicationResponse,
    status_code=201,
)
def submit_application(
    req: SubmitApplicationRequest,
    current_member: str = Depends(get_current_member),
):
    if str(req.member_id) != current_member:
        raise HTTPException(
            status_code=403, detail="Not authorized to submit for this member"
        )
    req_data = req.model_dump(mode="json")
    idem_key = req_data.get("idempotency_key") or f"server-{uuid.uuid4()}"
    req_data["idempotency_key"] = idem_key
    cache_key = f"application:submit:{idem_key}" if idem_key else ""
    if _redis_enabled() and cache_key:
        cached = cache_get(cache_key)
        if (
            isinstance(cached, dict)
            and "application_id" in cached
            and "status" in cached
        ):
            return cached

    try:
        application = db.submit_application(req_data)
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )
    except ValueError as e:
        detail = str(e)
        if "closed job" in detail.lower():
            raise HTTPException(status_code=409, detail=detail)
        raise HTTPException(status_code=409, detail=detail)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if application is None:
        raise HTTPException(
            status_code=409,
            detail="Application could not be created (likely duplicate)",
        )

    response = {
        "application_id": application["application_id"],
        "status": application["status"],
    }
    if _redis_enabled() and cache_key:
        cache_set(cache_key, response, ttl=300)
    return response


@router.post("/applications/get", response_model=ApplicationResponse)
def get_application(
    req: GetApplicationRequest,
    current_user: str = Depends(get_current_member),  # simplistic auth for both
):
    try:
        application = db.get_application(str(req.application_id))
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@router.get("/applications/{application_id}", response_model=ApplicationResponse)
def get_application_read(
    application_id: str,
    current_user: str = Depends(get_current_member),
):
    return get_application(
        GetApplicationRequest(application_id=application_id), current_user
    )


@router.post("/applications/byJob", response_model=PaginatedApplicationsResponse)
def list_applications_by_job(
    req: ApplicationsByJobRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    try:
        return db.list_applications_by_job(str(req.job_id), req.page, req.page_size)
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )


@router.post("/applications/byMember", response_model=PaginatedApplicationsResponse)
def list_applications_by_member(
    req: ApplicationsByMemberRequest,
    current_member: str = Depends(get_current_member),
):
    if str(req.member_id) != current_member:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to list applications for this member",
        )
    try:
        return db.list_applications_by_member(
            str(req.member_id), req.page, req.page_size
        )
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )


@router.get(
    "/applications/member/{member_id}", response_model=PaginatedApplicationsResponse
)
def list_applications_by_member_read(
    member_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_member: str = Depends(get_current_member),
):
    return list_applications_by_member(
        ApplicationsByMemberRequest(
            member_id=member_id, page=page, page_size=page_size
        ),
        current_member,
    )


@router.post(
    "/applications/updateStatus",
    response_model=UpdateStatusResponse,
)
def update_application_status(
    req: UpdateApplicationStatusRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    if str(req.updated_by) != current_recruiter:
        raise HTTPException(status_code=403, detail="Not authorized")
    try:
        result = db.update_application_status(
            application_id=str(req.application_id),
            status=req.status,
            updated_by=str(req.updated_by),
            reason=req.reason,
        )
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if result is None:
        raise HTTPException(status_code=404, detail="Application not found")

    return result


@router.post("/applications/addNote", response_model=AddNoteResponse)
def add_application_note(
    req: AddApplicationNoteRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    if str(req.recruiter_id) != current_recruiter:
        raise HTTPException(status_code=403, detail="Not authorized")
    try:
        return db.add_application_note(
            application_id=str(req.application_id),
            recruiter_id=str(req.recruiter_id),
            note=req.note,
        )
    except PoolError:
        raise HTTPException(
            status_code=503, detail="Database connection pool exhausted"
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
