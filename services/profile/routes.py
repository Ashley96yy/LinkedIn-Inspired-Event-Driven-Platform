"""
FastAPI route handlers for the Profile Service.
All endpoints use POST as specified in the project API contract.
"""

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from services.profile import db
from services.profile.auth import create_access_token, get_current_member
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

router = APIRouter()


# ── Public endpoints ──────────────────────────────────────────────────────


@router.post("/members/create", response_model=MemberResponse, status_code=201)
def create_member(req: CreateMemberRequest):
    try:
        member = db.create_member(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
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
    member = db.get_member(req.member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    # Record profile view event in MongoDB (fire-and-forget)
    if req.member_id != current_member:
        try:
            mongo_db = db._get_mongo_db()
            mongo_db.events.insert_one(
                {
                    "event_type": "profile.viewed",
                    "trace_id": str(uuid.uuid4()),
                    "timestamp": datetime.now(timezone.utc),
                    "actor_id": current_member,
                    "entity": {
                        "entity_type": "member",
                        "entity_id": req.member_id,
                    },
                    "payload": {"source": "profile_service"},
                    "idempotency_key": str(uuid.uuid4()),
                }
            )
        except Exception:
            logger.warning("Failed to record profile view event", exc_info=True)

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
