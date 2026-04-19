"""
FastAPI route handlers for the Profile Service.
All endpoints use POST as specified in the project API contract.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from services.profile import db
from services.profile.auth import create_access_token, get_current_member
from shared.events.event_types import EntityType, EventType, TOPIC_FOR_EVENT
from shared.kafka.producer import KafkaProducer
from shared.redis.cache import cache_aside, cache_delete
from shared.redis.keys import CacheKey
from services.profile.models import (
    CreateMemberRequest,
    DeleteMemberRequest,
    GetMemberRequest,
    LoginRequest,
    MemberDashboardRequest,
    MemberDashboardResponse,
    MemberResponse,
    SearchMemberRequest,
    TokenResponse,
    UpdateMemberRequest,
)

logger = logging.getLogger(__name__)

producer = KafkaProducer()

router = APIRouter()


# ── Public endpoints ──────────────────────────────────────────────────────


@router.post("/members/create", response_model=MemberResponse, status_code=201)
def create_member(req: CreateMemberRequest):
    try:
        member = db.create_member(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    try:
        producer.produce_event(
            topic=TOPIC_FOR_EVENT[EventType.PROFILE_CREATED],
            event_type=EventType.PROFILE_CREATED,
            actor_id=member["member_id"],
            entity_type=EntityType.MEMBER,
            entity_id=member["member_id"],
            payload={
                "email": member["email"],
                "first_name": member["first_name"],
                "last_name": member["last_name"],
            },
        )
    except Exception as e:
        logger.error("Failed to publish profile created event: %s", e)

    return member


@router.post("/members/login", response_model=TokenResponse)
def login(req: LoginRequest):
    member = db.get_member_by_email(req.email)
    if member is None or not db.verify_password(req.password, member["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token({"sub": member["member_id"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "member_id": member["member_id"],
    }


# ── Protected endpoints ──────────────────────────────────────────────────


@router.post("/members/get", response_model=MemberResponse)
def get_member(
    req: GetMemberRequest,
    current_member: str = Depends(get_current_member),
):
    # Read-through cache: hit Redis first, fall back to MySQL on miss
    member = cache_aside(
        key=CacheKey.profile(req.member_id),
        loader=lambda: db.get_member(req.member_id),
        ttl=3600,
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    # Emit profile-viewed event for downstream consumers (e.g. analytics)
    if req.member_id != current_member:
        try:
            producer.produce_event(
                topic=TOPIC_FOR_EVENT[EventType.PROFILE_VIEWED],
                event_type=EventType.PROFILE_VIEWED,
                actor_id=current_member,
                entity_type=EntityType.MEMBER,
                entity_id=req.member_id,
                payload={"source": "profile_service"},
            )
        except Exception as e:
            logger.warning("Failed to publish profile viewed event: %s", e)

    return member


@router.post("/members/update", response_model=MemberResponse)
def update_member(
    req: UpdateMemberRequest,
    current_member: str = Depends(get_current_member),
):
    if req.member_id != current_member:
        raise HTTPException(
            status_code=403, detail="Cannot modify another member's profile"
        )
    try:
        member = db.update_member(req.member_id, req.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    # Invalidate cached profile so next read fetches fresh data
    cache_delete(CacheKey.profile(req.member_id))

    try:
        updated_fields = list(req.model_dump(exclude_unset=True).keys())
        updated_fields = [f for f in updated_fields if f != "member_id"]
        producer.produce_event(
            topic=TOPIC_FOR_EVENT[EventType.PROFILE_UPDATED],
            event_type=EventType.PROFILE_UPDATED,
            actor_id=req.member_id,
            entity_type=EntityType.MEMBER,
            entity_id=req.member_id,
            payload={"updated_fields": updated_fields},
        )
    except Exception as e:
        logger.error("Failed to publish profile updated event: %s", e)

    return member


@router.post("/members/delete")
def delete_member(
    req: DeleteMemberRequest,
    current_member: str = Depends(get_current_member),
):
    if req.member_id != current_member:
        raise HTTPException(
            status_code=403, detail="Cannot delete another member's profile"
        )
    deleted = db.delete_member(req.member_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Member not found")

    # Invalidate cached profile — member no longer exists
    cache_delete(CacheKey.profile(req.member_id))

    try:
        producer.produce_event(
            topic=TOPIC_FOR_EVENT[EventType.PROFILE_DELETED],
            event_type=EventType.PROFILE_DELETED,
            actor_id=req.member_id,
            entity_type=EntityType.MEMBER,
            entity_id=req.member_id,
            payload={},
        )
    except Exception as e:
        logger.error("Failed to publish profile deleted event: %s", e)

    return {"message": "Member deleted successfully", "member_id": req.member_id}


@router.post("/members/search", response_model=list[MemberResponse])
def search_members(
    req: SearchMemberRequest,
    _current_member: str = Depends(get_current_member),
):
    results = db.search_members(
        skill=req.skill,
        location=req.location,
        keyword=req.keyword,
        limit=req.limit,
        offset=req.offset,
    )
    return results


@router.post("/analytics/member/dashboard", response_model=MemberDashboardResponse)
def member_dashboard(
    req: MemberDashboardRequest,
    current_member: str = Depends(get_current_member),
):
    if req.member_id != current_member:
        raise HTTPException(
            status_code=403, detail="Cannot view another member's dashboard"
        )
    dashboard = db.get_member_dashboard(req.member_id)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Member not found")
    return dashboard
