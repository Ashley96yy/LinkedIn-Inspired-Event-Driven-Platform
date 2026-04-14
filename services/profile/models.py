"""
Pydantic request/response models for the Profile Service.
Maps to the `members` MySQL table (schema.sql + alter_schema.sql).
"""

from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class CreateMemberRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    phone: Optional[str] = Field(None, max_length=30)
    location: Optional[str] = Field(None, max_length=255)
    headline: Optional[str] = Field(None, max_length=255)
    about: Optional[str] = None
    experience: Optional[list[dict[str, Any]]] = None
    education: Optional[list[dict[str, Any]]] = None
    skills: Optional[list[str]] = None
    profile_photo_url: Optional[str] = Field(None, max_length=512)
    resume_text: Optional[str] = None


class GetMemberRequest(BaseModel):
    member_id: str = Field(..., min_length=1)


class UpdateMemberRequest(BaseModel):
    member_id: str = Field(..., min_length=1)
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=30)
    location: Optional[str] = Field(None, max_length=255)
    headline: Optional[str] = Field(None, max_length=255)
    about: Optional[str] = None
    experience: Optional[list[dict[str, Any]]] = None
    education: Optional[list[dict[str, Any]]] = None
    skills: Optional[list[str]] = None
    profile_photo_url: Optional[str] = Field(None, max_length=512)
    resume_text: Optional[str] = None


class DeleteMemberRequest(BaseModel):
    member_id: str = Field(..., min_length=1)


class SearchMemberRequest(BaseModel):
    skill: Optional[str] = None
    location: Optional[str] = None
    keyword: Optional[str] = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class MemberDashboardRequest(BaseModel):
    member_id: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    member_id: str


class MemberResponse(BaseModel):
    member_id: str
    first_name: str
    last_name: str
    email: str
    phone: Optional[str] = None
    location: Optional[str] = None
    headline: Optional[str] = None
    about: Optional[str] = None
    experience: Optional[list[dict[str, Any]]] = None
    education: Optional[list[dict[str, Any]]] = None
    skills: Optional[list[str]] = None
    profile_photo_url: Optional[str] = None
    resume_text: Optional[str] = None
    connections_count: int = 0
    profile_views: int = 0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ApplicationStatusCount(BaseModel):
    status: str
    count: int


class MemberDashboardResponse(BaseModel):
    member_id: str
    profile_views_last_30_days: int
    application_status_breakdown: list[ApplicationStatusCount]
