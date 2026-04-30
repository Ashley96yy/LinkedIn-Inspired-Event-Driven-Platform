"""
Hiring Assistant Supervisor — orchestrates the multi-step AI workflow.

Steps (for task_type='candidate_shortlist_outreach'):
  1. Load job requirements (from MySQL via Job Service or direct query)
  2. Load candidate profiles (from MySQL members + MongoDB resume_texts)
  3. Run Resume Parser on each candidate (extract skills/experience)
  4. Run Matcher to rank candidates by TF-IDF similarity
  5. Generate outreach draft (templated — no LLM required for MVP)
  6. Persist final result with status 'awaiting_approval'
  7. Publish ai.completed event on Kafka
  8. Broadcast final progress to WebSocket

Each step writes to ai_task_traces in MongoDB for observability.
"""

from __future__ import annotations

import logging
from typing import Any

import mysql.connector

from services.ai import db
from services.ai.config import (
    DEFAULT_SHORTLIST_SIZE,
    MAX_CANDIDATES_TO_MATCH,
    MYSQL_CONFIG,
)
from services.ai.matching import rank_candidates
from services.ai.resume_parser import parse_resume
from services.ai.websocket_manager import broadcast_sync

logger = logging.getLogger(__name__)


def _ws_push(task_id: str, status: str, step: str, progress: int, **extra: Any) -> None:
    """Helper: best-effort WebSocket push with standard envelope."""
    broadcast_sync(
        task_id,
        {
            "task_id": task_id,
            "status": status,
            "step": step,
            "progress": progress,
            **extra,
        },
    )


def _load_job(job_id: str) -> dict[str, Any]:
    """Read job row from MySQL. Returns a dict of job_requirements."""
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT job_id, title, description, seniority_level,
                   work_mode, location, industry, skills_required
            FROM jobs
            WHERE job_id = %s
            """,
            (job_id,),
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise ValueError(f"Job not found: {job_id}")

        # skills_required is JSON in MySQL — may come back as a string
        skills = row.get("skills_required")
        if isinstance(skills, str):
            import json

            try:
                skills = json.loads(skills)
            except json.JSONDecodeError:
                skills = []
        if not isinstance(skills, list):
            skills = []

        return {
            "job_id": row["job_id"],
            "title": row.get("title"),
            "description": row.get("description"),
            "skills_required": skills,
            "location": row.get("location"),
            "seniority_level": row.get("seniority_level"),
            "work_mode": row.get("work_mode"),
            "industry": row.get("industry"),
        }
    finally:
        conn.close()


def _load_candidates(limit: int = MAX_CANDIDATES_TO_MATCH) -> list[dict[str, Any]]:
    """
    Load a pool of candidates from MySQL.

    For MVP we just grab the first N members. A production system would
    pre-filter by industry/location/skills before calling the Matcher.
    """
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT member_id, first_name, last_name, headline,
                   location, skills
            FROM members
            LIMIT %s
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        cursor.close()

        candidates = []
        import json

        for row in rows:
            skills = row.get("skills")
            if isinstance(skills, str):
                try:
                    skills = json.loads(skills)
                except json.JSONDecodeError:
                    skills = []
            if not isinstance(skills, list):
                skills = []

            candidates.append(
                {
                    "member_id": row["member_id"],
                    "headline": row.get("headline"),
                    "location": row.get("location"),
                    "skills": skills,
                    "years_experience": None,  # enriched by parser in step 3
                }
            )
        return candidates
    finally:
        conn.close()


def _enrich_with_parsed_resumes(candidates: list[dict]) -> list[dict]:
    """
    For each candidate, fetch resume_text from MongoDB and run the Parser.
    Merge parsed skills + years_experience into the candidate dict.
    """
    enriched = []
    for cand in candidates:
        resume_text = db.get_resume_text(cand["member_id"])
        if resume_text:
            parsed = parse_resume(resume_text)
            # Union of declared skills + parsed skills
            skills = list({*(cand.get("skills") or []), *parsed.get("skills", [])})
            cand = {
                **cand,
                "skills": skills,
                "years_experience": parsed.get("years_experience"),
                "education": parsed.get("education", []),
                "parsed_titles": parsed.get("titles", []),
            }
        enriched.append(cand)
    return enriched


def _generate_outreach_draft(job: dict, top_candidates: list[dict]) -> str:
    """
    Template-based outreach message. No LLM needed for MVP — the recruiter
    can edit this in the approval step.

    To upgrade later: swap this for a Gemini/Groq free-tier call.
    """
    title = job.get("title", "this role")
    top_names = ", ".join(
        str(c.get("member_id", "candidate"))[:8] for c in top_candidates[:3]
    )
    return (
        f"Hi,\n\n"
        f"I came across your profile while sourcing for our {title} opening. "
        f"Your background looks like a strong fit based on the skills listed. "
        f"Would you be open to a quick 15-minute call next week to discuss?\n\n"
        f"Best regards,\n"
        f"[Recruiter Name]\n\n"
        f"(Top candidates considered for this role: {top_names or 'TBD'})"
    )


# ── Main entry point ────────────────────────────────────────────────────────


def run_shortlist_workflow(
    task_id: str,
    trace_id: str,
    job_id: str,
    recruiter_id: str,
    constraints: dict[str, Any],
) -> dict[str, Any]:
    """
    Execute the full candidate-shortlist-outreach workflow.

    Returns the final_result dict. Caller (worker.py) is responsible for:
    - Publishing ai.completed to Kafka
    - The handler-raising contract for idempotency/retry

    Each step persists to ai_task_traces, broadcasts to WebSocket, and
    returns/raises normally so the caller can handle DLQ routing.
    """
    logger.info("Supervisor start: task=%s trace=%s job=%s", task_id, trace_id, job_id)

    # Step 1: Load job
    _ws_push(task_id, "running", "loading_job", 10)
    job = _load_job(job_id)
    db.append_step_result(task_id, "loading_job", {"job_title": job.get("title")})

    # Step 2: Load candidates
    _ws_push(task_id, "running", "loading_candidates", 25)
    shortlist_size = int(
        constraints.get("top_n")
        or constraints.get("target_candidate_count")
        or DEFAULT_SHORTLIST_SIZE
    )
    candidate_pool_size = min(MAX_CANDIDATES_TO_MATCH, shortlist_size * 10)
    candidates = _load_candidates(limit=candidate_pool_size)
    db.append_step_result(task_id, "loading_candidates", {"count": len(candidates)})

    # Step 3: Parse resumes
    _ws_push(task_id, "running", "resume_parser_running", 40)
    enriched = _enrich_with_parsed_resumes(candidates)
    db.append_step_result(
        task_id, "resume_parser_completed", {"parsed_count": len(enriched)}
    )

    # Step 4: Match
    _ws_push(task_id, "running", "matching_candidates", 65)
    ranked = rank_candidates(
        job_requirements={
            "skills_required": job.get("skills_required", []),
            "location": job.get("location"),
            "seniority_level": job.get("seniority_level"),
        },
        candidate_profiles=enriched,
        top_n=shortlist_size,
    )
    db.append_step_result(
        task_id,
        "matching_completed",
        {"top_scores": [c["match_score"] for c in ranked[:5]]},
    )
    db.record_match_metric(
        task_id=task_id,
        job_id=job_id,
        top_scores=[c["match_score"] for c in ranked],
        match_count=len(ranked),
    )

    # Step 5: Outreach draft
    _ws_push(task_id, "running", "outreach_draft_generating", 85)
    outreach_draft = _generate_outreach_draft(job, ranked)
    db.append_step_result(
        task_id, "outreach_draft_generated", {"draft_length": len(outreach_draft)}
    )

    # Step 6: Final result — awaiting approval
    final_result = {
        "shortlist": ranked,
        "outreach_draft": outreach_draft,
    }
    db.set_final_result(task_id, final_result)

    _ws_push(
        task_id,
        "awaiting_approval",
        "outreach_draft_generated",
        100,
        shortlist_size=len(ranked),
    )

    logger.info("Supervisor done: task=%s produced %d candidates", task_id, len(ranked))
    return final_result
