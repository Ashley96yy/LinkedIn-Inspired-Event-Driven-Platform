"""
FastAPI route handlers for the Application Service.
All endpoints use POST as specified in the project API contract.
"""

import logging
import os

from fastapi import APIRouter, HTTPException, Depends

from services.application import db
from services.application.auth import get_current_member, get_current_recruiter
from shared.events.event_types import EntityType, EventType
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
    if req.member_id != current_member:
        raise HTTPException(status_code=403, detail="Not authorized to submit for this member")
    idem_key = req.idempotency_key or ""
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
        application = db.submit_application(req.model_dump())
    except ValueError as e:
        detail = str(e)
        if "closed job" in detail.lower():
            raise HTTPException(status_code=409, detail=detail)
        raise HTTPException(status_code=409, detail=detail)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))

    try:
        _get_producer().produce_event(
            topic="application.submitted",
            event_type=EventType.APPLICATION_SUBMITTED,
            actor_id=req.member_id,
            entity_type=EntityType.APPLICATION,
            entity_id=application["application_id"],
            payload={
                "job_id": req.job_id,
                "member_id": req.member_id,
                "resume_ref": req.resume_ref,
                "resume_text": req.resume_text,
                "status": application["status"],
            },
            idempotency_key=req.idempotency_key,
        )
    except Exception as e:
        logger.error("Failed to publish application.submitted: %s", e)
        raise HTTPException(
            status_code=503,
            detail={
                "code": "KAFKA_PUBLISH_FAILED",
                "message": str(e),
            },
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
    current_user: str = Depends(get_current_member), # simplistic auth for both
):
    application = db.get_application(req.application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@router.post("/applications/byJob", response_model=PaginatedApplicationsResponse)
def list_applications_by_job(
    req: ApplicationsByJobRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    return db.list_applications_by_job(req.job_id, req.page, req.page_size)


@router.post("/applications/byMember", response_model=PaginatedApplicationsResponse)
def list_applications_by_member(
    req: ApplicationsByMemberRequest,
    current_member: str = Depends(get_current_member),
):
    if req.member_id != current_member:
        raise HTTPException(status_code=403, detail="Not authorized to list applications for this member")
    return db.list_applications_by_member(req.member_id, req.page, req.page_size)


@router.post(
    "/applications/updateStatus",
    response_model=UpdateStatusResponse,
)
def update_application_status(
    req: UpdateApplicationStatusRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    if req.updated_by != current_recruiter:
        raise HTTPException(status_code=403, detail="Not authorized")
    try:
        result = db.update_application_status(
            application_id=req.application_id,
            status=req.status,
            updated_by=req.updated_by,
            reason=req.reason,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if result is None:
        raise HTTPException(status_code=404, detail="Application not found")

    try:
        _get_producer().produce_event(
            topic="application.status.updated",
            event_type=EventType.APPLICATION_STATUS_UPDATED,
            actor_id=req.updated_by,
            entity_type=EntityType.APPLICATION,
            entity_id=req.application_id,
            payload={
                "application_id": req.application_id,
                "updated_by": req.updated_by,
                "old_status": result["old_status"],
                "new_status": result["new_status"],
                "reason": req.reason,
            },
        )
    except Exception as e:
        logger.error("Failed to publish application.status.updated: %s", e)
        raise HTTPException(
            status_code=503,
            detail={
                "code": "KAFKA_PUBLISH_FAILED",
                "message": str(e),
            },
        )

    return result


@router.post("/applications/addNote", response_model=AddNoteResponse)
def add_application_note(
    req: AddApplicationNoteRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    if req.recruiter_id != current_recruiter:
        raise HTTPException(status_code=403, detail="Not authorized")
    try:
        return db.add_application_note(
            application_id=req.application_id,
            recruiter_id=req.recruiter_id,
            note=req.note,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
