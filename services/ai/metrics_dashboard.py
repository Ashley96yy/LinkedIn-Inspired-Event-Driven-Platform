"""
Metrics dashboard aggregation logic for the AI Service.

Reads from MongoDB collections:
  - ai_task_traces (task-level workflow state)
  - ai_metrics     (per-task match-quality and approval events)

All aggregation runs at query time — no pre-computed rollups, which keeps the
dashboard responsive to freshly-approved or newly-completed tasks.

Each public function returns a plain dict that the FastAPI routes wrap in the
appropriate Pydantic response model.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from services.ai.config import (
    COLL_AI_METRICS,
    COLL_AI_TASK_TRACES,
)
from services.ai.db import _get_db

logger = logging.getLogger(__name__)


# ── Helpers ──────────────────────────────────────────────────────────────────


def _count(collection_name: str, query: dict | None = None) -> int:
    """Count documents matching an optional query."""
    db = _get_db()
    return db[collection_name].count_documents(query or {})


def _score_bucket(score: float) -> str:
    """Categorize a match score into a discretized bucket."""
    if score >= 0.7:
        return "high"
    elif score >= 0.4:
        return "medium"
    else:
        return "low"


# ── Per-section metric builders ──────────────────────────────────────────────


def get_approval_metrics() -> dict[str, Any]:
    """
    Approval stats for the Hiring Assistant.

    Data source: ai_metrics collection, filtered to metric_type='approval'.
    Each document has a 'decision' field (approved|rejected).
    """
    db = _get_db()
    approval_coll = db[COLL_AI_METRICS]

    total_approvals = approval_coll.count_documents(
        {"metric_type": "approval", "decision": "approved"}
    )
    total_rejections = approval_coll.count_documents(
        {"metric_type": "approval", "decision": "rejected"}
    )
    total_decisions = total_approvals + total_rejections

    approval_rate_percentage = (
        round((total_approvals / total_decisions) * 100, 2)
        if total_decisions > 0
        else 0.0
    )

    # Decision breakdown (useful if we add more decision types later)
    decisions_by_status: dict[str, int] = {
        "approved": total_approvals,
        "rejected": total_rejections,
    }

    return {
        "total_approvals": total_approvals,
        "total_rejections": total_rejections,
        "total_decisions": total_decisions,
        "approval_rate_percentage": approval_rate_percentage,
        "decisions_by_status": decisions_by_status,
    }


def get_quality_metrics() -> dict[str, Any]:
    """
    Match-quality stats for the Hiring Assistant.

    Data source: ai_metrics collection, filtered to metric_type='match_quality'.
    Each document has 'top_scores' (list of floats) and 'match_count' (int).
    """
    db = _get_db()
    cursor = db[COLL_AI_METRICS].find(
        {"metric_type": "match_quality"},
        projection={"top_scores": 1, "match_count": 1, "_id": 0},
    )

    total_top_score = 0.0
    task_count = 0
    total_match_count = 0
    score_distribution: dict[str, int] = {"high": 0, "medium": 0, "low": 0}

    for doc in cursor:
        top_scores = doc.get("top_scores") or []
        if top_scores:
            # Use the top (first) score for averaging "top match score per task"
            top = float(top_scores[0])
            total_top_score += top
            task_count += 1
            # Categorize each candidate's score in the distribution
            for s in top_scores:
                score_distribution[_score_bucket(float(s))] += 1

        total_match_count += int(doc.get("match_count", 0))

    avg_top_score = round(total_top_score / task_count, 4) if task_count > 0 else 0.0
    avg_match_count = (
        round(total_match_count / task_count, 2) if task_count > 0 else 0.0
    )

    return {
        "tasks_measured": task_count,
        "avg_top_score": avg_top_score,
        "avg_match_count": avg_match_count,
        "score_distribution": score_distribution,
    }


def get_workflow_metrics() -> dict[str, Any]:
    """
    Workflow-level stats for the Hiring Assistant.

    Data source: ai_task_traces collection.
    Computes tasks-by-status breakdown, average duration (from created_at to
    latest step result timestamp), and count of tasks in the last 24 hours.
    """
    db = _get_db()
    traces_coll = db[COLL_AI_TASK_TRACES]

    # Status breakdown via MongoDB aggregation
    status_pipeline = [
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]
    tasks_by_status: dict[str, int] = {}
    for row in traces_coll.aggregate(status_pipeline):
        key = row["_id"] or "unknown"
        tasks_by_status[key] = row["count"]

    # Last 24-hour count
    twenty_four_hours_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    tasks_last_24h = traces_coll.count_documents(
        {"created_at": {"$gte": twenty_four_hours_ago}}
    )

    # Average duration (from created_at to updated_at, for tasks that have finished)
    duration_pipeline = [
        {
            "$match": {
                "status": {"$in": ["completed", "awaiting_approval", "rejected"]},
                "created_at": {"$exists": True},
                "updated_at": {"$exists": True},
            }
        },
        {"$project": {"duration_ms": {"$subtract": ["$updated_at", "$created_at"]}}},
        {"$group": {"_id": None, "avg_duration_ms": {"$avg": "$duration_ms"}}},
    ]
    avg_duration_ms = 0.0
    for row in traces_coll.aggregate(duration_pipeline):
        raw = row.get("avg_duration_ms") or 0
        avg_duration_ms = round(float(raw), 2)

    return {
        "tasks_by_status": tasks_by_status,
        "avg_workflow_duration_ms": avg_duration_ms,
        "tasks_last_24h": tasks_last_24h,
    }


def get_overview_metrics() -> dict[str, Any]:
    """
    High-level summary combining key metrics across all sections.

    Useful for a single dashboard widget that renders a quick health check.
    """
    total_tasks = _count(COLL_AI_TASK_TRACES)

    # Approval rate from the approval metrics
    approval = get_approval_metrics()
    approval_rate_percentage = approval["approval_rate_percentage"]

    # Quality summary
    quality = get_quality_metrics()
    avg_top_score = quality["avg_top_score"]

    # Workflow summary
    workflow = get_workflow_metrics()
    tasks_last_24h = workflow["tasks_last_24h"]

    return {
        "total_tasks": total_tasks,
        "tasks_last_24h": tasks_last_24h,
        "approval_rate_percentage": approval_rate_percentage,
        "avg_top_match_score": avg_top_score,
    }


def get_full_dashboard() -> dict[str, Any]:
    """
    Bundle all sections into one response for the dashboard landing page.

    Frontend can render sections from this single response, or hit individual
    endpoints for drill-down views.
    """
    return {
        "overview": get_overview_metrics(),
        "approval": get_approval_metrics(),
        "quality": get_quality_metrics(),
        "workflow": get_workflow_metrics(),
    }
