"""
FastAPI route handlers for the AI Service.

Endpoints:
  POST /ai/parse-resume            Run Resume Parser skill
  POST /ai/match-candidates        Run Matcher skill
  POST /ai/tasks/submit            Queue a multi-step AI task
  POST /ai/tasks/status            Check task status
  POST /ai/tasks/approve           Human-in-the-loop approval
  POST /ai/tasks/result            Fetch final completed result
  GET  /ai/ws/{task_id}            WebSocket for live progress
"""

from __future__ import annotations

import logging
import uuid

from fastapi import (
    APIRouter,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    Depends,
    Query,
    status,
)

from services.ai import db
from services.ai.auth import get_current_recruiter, SECRET_KEY, ALGORITHM
from jose import jwt, JWTError
from services.ai.config import AI_REQUESTS_TOPIC
from services.ai.matching import rank_candidates
from services.ai.metrics_dashboard import (
    get_approval_metrics,
    get_full_dashboard,
    get_quality_metrics,
    get_workflow_metrics,
)
from services.ai.models import (
    ApprovalMetricsResponse,
    DashboardRequest,
    DashboardResponse,
    QualityMetricsResponse,
    WorkflowMetricsResponse,
    MatchCandidatesRequest,
    MatchCandidatesResponse,
    ParseResumeRequest,
    ParseResumeResponse,
    TaskApproveRequest,
    TaskApproveResponse,
    TaskResultRequest,
    TaskResultResponse,
    TaskStatusRequest,
    TaskStatusResponse,
    TaskSubmitRequest,
    TaskSubmitResponse,
    TaskListItemResponse,
    TasksByRecruiterRequest,
)
from services.ai.resume_parser import parse_resume
from services.ai.websocket_manager import forward_redis_to_ws
from shared.events.event_types import EntityType, EventType
from shared.kafka.producer import KafkaProducer

logger = logging.getLogger(__name__)
router = APIRouter()

# Shared producer instance for task submission
_producer: KafkaProducer | None = None


def _get_producer() -> KafkaProducer:
    global _producer
    if _producer is None:
        _producer = KafkaProducer()
    return _producer


# ---------------------------------------------------------------------------
# Skill endpoints
# ---------------------------------------------------------------------------


@router.post("/ai/parse-resume", response_model=ParseResumeResponse)
def parse_resume_endpoint(
    req: ParseResumeRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Parse a resume by member_id (from MongoDB) or raw resume_text."""
    if not req.member_id and not req.resume_text:
        raise HTTPException(
            status_code=422, detail="Provide either member_id or resume_text"
        )

    text = req.resume_text
    if not text:
        text = db.get_resume_text(req.member_id)
        if not text:
            raise HTTPException(
                status_code=404, detail=f"No resume found for member_id={req.member_id}"
            )

    result = parse_resume(text)
    return ParseResumeResponse(member_id=req.member_id, **result)


@router.post("/ai/match-candidates", response_model=MatchCandidatesResponse)
def match_candidates_endpoint(
    req: MatchCandidatesRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Rank candidates against job requirements using TF-IDF similarity."""
    ranked = rank_candidates(
        job_requirements=req.job_requirements.model_dump(),
        candidate_profiles=[c.model_dump() for c in req.candidate_profiles],
        top_n=req.top_n,
    )
    return MatchCandidatesResponse(ranked_candidates=ranked)


# ---------------------------------------------------------------------------
# Multi-step task endpoints
# ---------------------------------------------------------------------------


@router.post("/ai/tasks/submit", response_model=TaskSubmitResponse, status_code=201)
def submit_task(
    req: TaskSubmitRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """
    Queue a multi-step AI task. Publishes an ai.requested event on Kafka;
    the worker consumes it and runs the supervisor.
    """
    task_id = str(uuid.uuid4())
    trace_id = str(uuid.uuid4())

    # Persist task trace first — so status/result queries work immediately
    db.create_task_trace(
        task_id=task_id,
        trace_id=trace_id,
        job_id=req.job_id,
        recruiter_id=req.recruiter_id,
        task_type=req.task_type,
        constraints=req.constraints,
    )

    # Publish ai.requested — supervisor will pick it up via Kafka
    try:
        _get_producer().produce_event(
            topic=AI_REQUESTS_TOPIC,
            event_type=EventType.AI_REQUESTED,
            actor_id=req.recruiter_id,
            entity_type=EntityType.AI_TASK,
            entity_id=task_id,
            payload={
                "task_type": req.task_type,
                "job_id": req.job_id,
                "constraints": req.constraints,
            },
            trace_id=trace_id,
        )
    except Exception as e:  # noqa: BLE001
        logger.error("Failed to publish ai.requested: %s", e)
        raise HTTPException(
            status_code=503,
            detail={"code": "KAFKA_PUBLISH_FAILED", "message": str(e)},
        )

    return TaskSubmitResponse(task_id=task_id, status="queued", trace_id=trace_id)


@router.post("/ai/tasks/status", response_model=TaskStatusResponse)
def task_status(
    req: TaskStatusRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Get the current status + step history of a task."""
    trace = db.get_task_trace(req.task_id)
    if not trace:
        raise HTTPException(status_code=404, detail="Task not found")

    # Normalize step_results — strip raw timestamp objects for JSON
    steps = []
    for s in trace.get("step_results", []):
        steps.append(
            {
                "step": s.get("step"),
                "result": s.get("result"),
                "timestamp": str(s.get("timestamp")) if s.get("timestamp") else None,
            }
        )

    return TaskStatusResponse(
        task_id=trace["task_id"],
        trace_id=trace["trace_id"],
        status=trace["status"],
        current_step=trace.get("current_step"),
        step_results=steps,
    )


@router.post("/ai/tasks/approve", response_model=TaskApproveResponse)
def approve_task(
    req: TaskApproveRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Human-in-the-loop: recruiter approves or rejects the generated output."""
    trace = db.get_task_trace(req.task_id)
    if not trace:
        raise HTTPException(status_code=404, detail="Task not found")

    if trace["status"] != "awaiting_approval":
        raise HTTPException(
            status_code=409,
            detail=f"Task not in awaiting_approval state (current: {trace['status']})",
        )

    db.record_approval(
        task_id=req.task_id,
        reviewer_id=req.reviewer_id,
        decision=req.decision,
        edited_output=req.edited_output,
    )
    db.record_approval_metric(task_id=req.task_id, decision=req.decision)

    new_status = "completed" if req.decision == "approved" else "rejected"
    return TaskApproveResponse(
        task_id=req.task_id, status=new_status, approval_state="completed"
    )


@router.post("/ai/tasks/result", response_model=TaskResultResponse)
def task_result(
    req: TaskResultRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Fetch the final result of a completed task."""
    trace = db.get_task_trace(req.task_id)
    if not trace:
        raise HTTPException(status_code=404, detail="Task not found")

    TERMINAL_STATES = {"completed", "awaiting_approval", "failed", "cancelled"}
    if trace["status"] not in TERMINAL_STATES:
        raise HTTPException(
            status_code=409,
            detail=f"Task is not yet complete. Current status: {trace['status']}",
        )

    final = trace.get("final_result") or {}

    # If reviewer edited the outreach, use that instead of the original draft
    outreach = final.get("outreach_draft")
    approval = trace.get("approval") or {}
    if approval.get("edited_output"):
        outreach = approval["edited_output"]

    return TaskResultResponse(
        task_id=trace["task_id"],
        status=trace["status"],
        shortlist=final.get("shortlist", []),
        outreach_draft=outreach,
    )


@router.post("/ai/tasks/byRecruiter", response_model=list[TaskListItemResponse])
def tasks_by_recruiter(
    req: TasksByRecruiterRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    if req.recruiter_id != current_recruiter:
        raise HTTPException(
            status_code=403, detail="Cannot list another recruiter's tasks"
        )
    return db.list_tasks_by_recruiter(req.recruiter_id, req.limit)


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------


@router.websocket("/ai/ws/{task_id}")
async def websocket_endpoint(
    ws: WebSocket,
    task_id: str,
    token: str = Query(..., description="JWT access token"),
):
    """
    Stream live progress updates for a task. Requires token.
    """
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws.accept()
    try:
        await forward_redis_to_ws(task_id, ws)
    except WebSocketDisconnect:
        pass


# ---------------------------------------------------------------------------
# Metrics Dashboard endpoints (Task 32)
# ---------------------------------------------------------------------------


@router.post("/ai/metrics/dashboard", response_model=DashboardResponse)
def metrics_dashboard(
    req: DashboardRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """
    Full dashboard overview — bundles all sections in one response.

    Intended for the main dashboard landing page; frontends can also hit
    individual /approval, /quality, /workflow endpoints for drill-down views.
    """
    # req.recruiter_id reserved for future filtering; unused for MVP
    return get_full_dashboard()


@router.post("/ai/metrics/dashboard/approval", response_model=ApprovalMetricsResponse)
def metrics_dashboard_approval(
    req: DashboardRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Approval stats — approvals vs rejections, approval rate."""
    return get_approval_metrics()


@router.post("/ai/metrics/dashboard/quality", response_model=QualityMetricsResponse)
def metrics_dashboard_quality(
    req: DashboardRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Match-quality stats — avg top score, score distribution."""
    return get_quality_metrics()


@router.post("/ai/metrics/dashboard/workflow", response_model=WorkflowMetricsResponse)
def metrics_dashboard_workflow(
    req: DashboardRequest,
    current_recruiter: str = Depends(get_current_recruiter),
):
    """Workflow stats — tasks by status, avg duration, 24h activity."""
    return get_workflow_metrics()
