"""
Pydantic request/response models for the AI Service.
Follows the style used across other services (Profile, Job, Application).
"""

from typing import Any, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Skill: Resume Parser
# ---------------------------------------------------------------------------


class ParseResumeRequest(BaseModel):
    """Either provide raw resume_text OR a member_id to fetch from MongoDB."""

    member_id: Optional[str] = Field(None, min_length=1)
    resume_text: Optional[str] = Field(None, min_length=1, max_length=50_000)


class ParseResumeResponse(BaseModel):
    member_id: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    years_experience: Optional[int] = None
    education: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Skill: Job-Candidate Matcher
# ---------------------------------------------------------------------------


class JobRequirements(BaseModel):
    skills_required: list[str] = Field(default_factory=list)
    location: Optional[str] = None
    seniority_level: Optional[str] = None


class CandidateProfile(BaseModel):
    member_id: str
    skills: list[str] = Field(default_factory=list)
    location: Optional[str] = None
    years_experience: Optional[int] = None
    headline: Optional[str] = None


class MatchCandidatesRequest(BaseModel):
    job_id: Optional[str] = None
    job_requirements: JobRequirements
    candidate_profiles: list[CandidateProfile]
    top_n: int = Field(10, ge=1, le=100)


class RankedCandidate(BaseModel):
    member_id: str
    match_score: float
    reasons: list[str]


class MatchCandidatesResponse(BaseModel):
    ranked_candidates: list[RankedCandidate]


# ---------------------------------------------------------------------------
# Multi-step AI tasks (Hiring Assistant workflow)
# ---------------------------------------------------------------------------


class TaskSubmitRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    recruiter_id: str = Field(..., min_length=1)
    task_type: str = Field(..., min_length=1)  # e.g. "candidate_shortlist_outreach"
    constraints: dict[str, Any] = Field(default_factory=dict)


class TaskSubmitResponse(BaseModel):
    task_id: str
    status: str  # "queued"
    trace_id: str


class TaskStatusRequest(BaseModel):
    task_id: str = Field(..., min_length=1)


class TaskStatusResponse(BaseModel):
    task_id: str
    trace_id: str
    status: str
    current_step: Optional[str] = None
    step_results: list[dict[str, Any]] = Field(default_factory=list)


class TaskApproveRequest(BaseModel):
    task_id: str = Field(..., min_length=1)
    reviewer_id: str = Field(..., min_length=1)
    decision: str = Field(..., pattern="^(approved|rejected)$")
    edited_output: Optional[str] = None


class TaskApproveResponse(BaseModel):
    task_id: str
    status: str
    approval_state: str


class TaskResultRequest(BaseModel):
    task_id: str = Field(..., min_length=1)


class TaskResultResponse(BaseModel):
    task_id: str
    status: str
    shortlist: list[dict[str, Any]] = Field(default_factory=list)
    outreach_draft: Optional[str] = None


class TasksByRecruiterRequest(BaseModel):
    recruiter_id: str = Field(..., min_length=1)
    limit: int = Field(50, ge=1, le=200)


class TaskListItemResponse(BaseModel):
    task_id: str
    task_type: str
    job_id: str
    status: str
    current_step: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Metrics Dashboard (Task 32)
# ---------------------------------------------------------------------------


class DashboardRequest(BaseModel):
    """
    Empty request body reserved for future filters (date range, recruiter_id).

    Kept as POST per team API convention even with no required fields today.
    """

    # Future-proof fields — not enforced yet:
    recruiter_id: Optional[str] = None


class OverviewMetricsResponse(BaseModel):
    total_tasks: int
    tasks_last_24h: int
    approval_rate_percentage: float
    avg_top_match_score: float


class ApprovalMetricsResponse(BaseModel):
    total_approvals: int
    total_rejections: int
    total_decisions: int
    approval_rate_percentage: float
    decisions_by_status: dict[str, int]


class QualityMetricsResponse(BaseModel):
    tasks_measured: int
    avg_top_score: float
    avg_match_count: float
    score_distribution: dict[str, int]


class WorkflowMetricsResponse(BaseModel):
    tasks_by_status: dict[str, int]
    avg_workflow_duration_ms: float
    tasks_last_24h: int


class DashboardResponse(BaseModel):
    overview: OverviewMetricsResponse
    approval: ApprovalMetricsResponse
    quality: QualityMetricsResponse
    workflow: WorkflowMetricsResponse
