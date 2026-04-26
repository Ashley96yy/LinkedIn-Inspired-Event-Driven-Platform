"""
Pydantic request/response models for the Application Service.
Maps to the `applications` MySQL table (schema.sql + alter_schema.sql).
"""

from typing import Any, Optional
from enum import Enum

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class ApplicationStatus(str, Enum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    SHORTLISTED = "shortlisted"
    REJECTED = "rejected"
    HIRED = "hired"


class SubmitApplicationRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    member_id: str = Field(..., min_length=1)
    resume_ref: Optional[str] = Field(None, max_length=512)
    resume_text: Optional[str] = None
    cover_letter: Optional[str] = None
    answers: Optional[dict[str, Any]] = None
    idempotency_key: Optional[str] = Field(
        None,
        min_length=1,
        max_length=255,
    )


class GetApplicationRequest(BaseModel):
    application_id: str = Field(..., min_length=1)


class ApplicationsByJobRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class ApplicationsByMemberRequest(BaseModel):
    member_id: str = Field(..., min_length=1)
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class UpdateApplicationStatusRequest(BaseModel):
    application_id: str = Field(..., min_length=1)
    status: ApplicationStatus
    updated_by: str = Field(..., min_length=1)
    reason: Optional[str] = None


class AddApplicationNoteRequest(BaseModel):
    application_id: str = Field(..., min_length=1)
    recruiter_id: str = Field(..., min_length=1)
    note: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class ApplicationResponse(BaseModel):
    application_id: str
    job_id: str
    member_id: str
    status: str
    resume_ref: Optional[str] = None
    resume_text: Optional[str] = None
    cover_letter: Optional[str] = None
    answers: Optional[dict[str, Any]] = None
    application_datetime: Optional[str] = None
    updated_at: Optional[str] = None


class SubmitApplicationResponse(BaseModel):
    application_id: str
    status: str


class PaginatedApplicationsResponse(BaseModel):
    items: list[ApplicationResponse]
    page: int
    page_size: int
    total: int


class UpdateStatusResponse(BaseModel):
    application_id: str
    old_status: str
    new_status: str
    updated: bool = True


class AddNoteResponse(BaseModel):
    application_id: str
    note_added: bool = True
