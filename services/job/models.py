"""
Pydantic request/response models for the Job Service.
Maps to the `jobs` MySQL table (schema.sql + alter_schema.sql).
"""

from typing import List, Optional

from pydantic import BaseModel, Field, EmailStr


class FunnelRequest(BaseModel):
    """Request the view→save→apply conversion funnel for a single job."""

    job_id: str = Field(..., min_length=1)
    window_days: int = Field(30, ge=1, le=365)


class FunnelResponse(BaseModel):
    """
    Conversion funnel metrics for a job over the requested window.
    Percentages are None when the denominator is zero (avoids division-by-zero).
    """

    job_id: str
    window_days: int
    views: int
    saves: int
    applications: int
    pipeline_healthy: bool = True
    view_to_save_pct: Optional[float] = None
    save_to_apply_pct: Optional[float] = None
    view_to_apply_pct: Optional[float] = None


# ---------------------------------------------------------------------------
# Recruiter auth models
# ---------------------------------------------------------------------------


class RecruiterLoginRequest(BaseModel):
    """Credentials for authenticating an existing recruiter account."""

    email: EmailStr
    password: str


class RecruiterCreateRequest(BaseModel):
    """
    Payload for registering a new recruiter account.
    Required: email, password, first/last name, company_name.
    All company detail fields are optional — can be filled in later.
    """

    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    company_name: str = Field(..., min_length=1, max_length=255)
    phone: Optional[str] = Field(None, max_length=30)
    company_website: Optional[str] = Field(None, max_length=255)
    company_industry: Optional[str] = Field(None, max_length=100)
    company_size: Optional[str] = Field(
        None,
        max_length=50,
        description="e.g. 1-10 | 11-50 | 51-200 | 201-500 | 1000+",
    )


class RecruiterResponse(BaseModel):
    """
    Public recruiter profile returned after create or login.
    Never includes password_hash.
    """

    recruiter_id: str
    email: str
    first_name: str
    last_name: str
    phone: Optional[str] = None
    company_name: str
    company_website: Optional[str] = None
    company_industry: Optional[str] = None
    company_size: Optional[str] = None
    role: str = "recruiter"


class TokenResponse(BaseModel):
    """JWT response returned on login or account creation."""

    access_token: str
    token_type: str = "bearer"
    recruiter_id: str


# ---------------------------------------------------------------------------
# Job request models
# ---------------------------------------------------------------------------


class CreateJobRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    seniority_level: Optional[str] = Field(
        None,
        description="entry / mid / director / executive",
    )
    employment_type: str = Field(
        "full_time",
        description="full_time | part_time | contract | internship | temporary",
    )
    location: str = Field(..., min_length=1, max_length=255)
    work_mode: Optional[str] = Field(None, description="remote | hybrid | onsite")
    industry: Optional[str] = Field(None, max_length=100)
    skills_required: Optional[List[str]] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: str = "USD"


class GetJobRequest(BaseModel):
    job_id: str = Field(..., min_length=1)


class UpdateJobRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, min_length=1)
    seniority_level: Optional[str] = None
    employment_type: Optional[str] = None
    location: Optional[str] = Field(None, max_length=255)
    work_mode: Optional[str] = None
    industry: Optional[str] = Field(None, max_length=100)
    skills_required: Optional[List[str]] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    status: Optional[str] = Field(None, description="open | closed | draft")


class CloseJobRequest(BaseModel):
    job_id: str = Field(..., min_length=1)


class SearchJobRequest(BaseModel):
    keyword: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    industry: Optional[str] = None
    work_mode: Optional[str] = Field(None, description="remote | hybrid | onsite")
    seniority_level: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class JobsByRecruiterRequest(BaseModel):
    recruiter_id: str = Field(..., min_length=1)
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class SaveJobRequest(BaseModel):
    job_id: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Analytics / Dashboard request models
# ---------------------------------------------------------------------------


class RecruiterDashboardRequest(BaseModel):
    recruiter_id: str = Field(..., min_length=1)
    window_days: int = Field(30, ge=1, le=365, description="Lookback window in days")


class TopJobsRequest(BaseModel):
    metric: str = Field("applications", description="applications | views | saves")
    limit: int = Field(10, ge=1, le=50)
    window_days: int = Field(30, ge=1, le=365)


class GeoAnalyticsRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    window_days: int = Field(30, ge=1, le=365)


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class JobResponse(BaseModel):
    job_id: str
    company_id: Optional[str] = None
    recruiter_id: str
    title: str
    description: str
    seniority_level: Optional[str] = None
    employment_type: str
    location: str
    work_mode: Optional[str] = None
    industry: Optional[str] = None
    skills_required: Optional[List[str]] = None
    status: str
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: str = "USD"
    views_count: int = 0
    applicants_count: int = 0
    posted_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class JobSummary(BaseModel):
    """Lightweight job model used in dashboard lists."""

    job_id: str
    title: str
    location: Optional[str] = None
    posted_at: Optional[str] = None
    applicants_count: int = 0
    views_count: int = 0


class TopJobEntry(BaseModel):
    job_id: str
    title: str
    applications: int


class CityEntry(BaseModel):
    city: str
    state: str = ""
    applications: int


class ClickEntry(BaseModel):
    job_id: str
    title: str
    clicks: int


class SavesByDayEntry(BaseModel):
    date: str
    saves: int


class RecruiterDashboardResponse(BaseModel):
    recruiter_id: str
    window_days: int
    top_jobs_by_applications: List[TopJobEntry]
    low_traction_jobs: List[TopJobEntry]
    city_distribution: List[CityEntry]
    clicks_per_job: List[ClickEntry]
    saves_per_day: List[SavesByDayEntry]
