"""
MongoDB access helpers for the AI Service.

Three collections:
- resume_texts      (read): seeded resumes for parsing
- ai_task_traces    (read+write): per-task workflow state, step history
- ai_metrics        (write): match scores, approval decisions for dashboard
"""

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo import MongoClient

from services.ai.config import (
    COLL_AI_METRICS,
    COLL_AI_TASK_TRACES,
    COLL_RESUME_TEXTS,
    MONGO_DB,
    MONGO_URI,
)

logger = logging.getLogger(__name__)

_client: Optional[MongoClient] = None


def _get_db():
    """Lazy singleton — one MongoClient per process."""
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI)
    return _client[MONGO_DB]


# ── resume_texts (read-only) ─────────────────────────────────────────────────


def get_resume_text(member_id: str) -> Optional[str]:
    """Fetch the resume_text field for a given member_id. None if not found."""
    db = _get_db()
    doc = db[COLL_RESUME_TEXTS].find_one({"member_id": member_id})
    return doc.get("resume_text") if doc else None


# ── ai_task_traces (read+write) ──────────────────────────────────────────────


def create_task_trace(
    task_id: str,
    trace_id: str,
    job_id: str,
    recruiter_id: str,
    task_type: str,
    constraints: dict[str, Any],
) -> None:
    """Record a new AI task. Called at submit time."""
    db = _get_db()
    now = datetime.now(timezone.utc)
    db[COLL_AI_TASK_TRACES].insert_one(
        {
            "task_id": task_id,
            "trace_id": trace_id,
            "job_id": job_id,
            "recruiter_id": recruiter_id,
            "task_type": task_type,
            "constraints": constraints,
            "status": "queued",
            "current_step": None,
            "step_results": [],
            "final_result": None,
            "approval": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def append_step_result(
    task_id: str,
    step_name: str,
    result: dict[str, Any],
    status: str = "running",
) -> None:
    """Append a step result and update the task's current_step + status."""
    db = _get_db()
    db[COLL_AI_TASK_TRACES].update_one(
        {"task_id": task_id},
        {
            "$push": {
                "step_results": {
                    "step": step_name,
                    "result": result,
                    "timestamp": datetime.now(timezone.utc),
                }
            },
            "$set": {
                "current_step": step_name,
                "status": status,
                "updated_at": datetime.now(timezone.utc),
            },
        },
    )


def set_final_result(task_id: str, final_result: dict[str, Any]) -> None:
    """Mark task as awaiting_approval and store the final result payload."""
    db = _get_db()
    db[COLL_AI_TASK_TRACES].update_one(
        {"task_id": task_id},
        {
            "$set": {
                "status": "awaiting_approval",
                "final_result": final_result,
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )


def record_approval(
    task_id: str, reviewer_id: str, decision: str, edited_output: Optional[str]
) -> None:
    """Record the reviewer's approval decision. Called from /ai/tasks/approve."""
    db = _get_db()
    new_status = "completed" if decision == "approved" else "rejected"
    db[COLL_AI_TASK_TRACES].update_one(
        {"task_id": task_id},
        {
            "$set": {
                "status": new_status,
                "approval": {
                    "reviewer_id": reviewer_id,
                    "decision": decision,
                    "edited_output": edited_output,
                    "approved_at": datetime.now(timezone.utc),
                },
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )


def get_task_trace(task_id: str) -> Optional[dict[str, Any]]:
    """Fetch full task trace. None if not found."""
    db = _get_db()
    doc = db[COLL_AI_TASK_TRACES].find_one({"task_id": task_id})
    if doc:
        doc.pop("_id", None)  # strip ObjectId before returning
    return doc


def list_tasks_by_recruiter(recruiter_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """List lightweight task traces for a recruiter, newest first."""
    db = _get_db()
    cursor = (
        db[COLL_AI_TASK_TRACES]
        .find(
            {"recruiter_id": recruiter_id},
            {
                "_id": 0,
                "task_id": 1,
                "task_type": 1,
                "job_id": 1,
                "status": 1,
                "current_step": 1,
                "created_at": 1,
                "updated_at": 1,
            },
        )
        .sort([("updated_at", -1), ("created_at", -1)])
        .limit(limit)
    )
    items: list[dict[str, Any]] = []
    for doc in cursor:
        item = dict(doc)
        if item.get("created_at") is not None:
            item["created_at"] = str(item["created_at"])
        if item.get("updated_at") is not None:
            item["updated_at"] = str(item["updated_at"])
        items.append(item)
    return items


# ── ai_metrics (write-only) ──────────────────────────────────────────────────


def record_match_metric(
    task_id: str, job_id: str, top_scores: list[float], match_count: int
) -> None:
    """Record match quality metrics for the analytics dashboard."""
    db = _get_db()
    db[COLL_AI_METRICS].insert_one(
        {
            "task_id": task_id,
            "job_id": job_id,
            "metric_type": "match_quality",
            "top_scores": top_scores,
            "match_count": match_count,
            "recorded_at": datetime.now(timezone.utc),
        }
    )


def record_approval_metric(task_id: str, decision: str) -> None:
    """Record approval/rejection for approval-rate dashboard."""
    db = _get_db()
    db[COLL_AI_METRICS].insert_one(
        {
            "task_id": task_id,
            "metric_type": "approval",
            "decision": decision,
            "recorded_at": datetime.now(timezone.utc),
        }
    )
