"""
shared/redis/keys.py
Centralized cache key schema for the LinkedIn Distributed System.

Every cache key used across all services is defined here — never hardcode
key strings in service code. This is the cache equivalent of
shared/events/event_types.py for Kafka topics.

Key format:  {entity}:{identifier}[:{qualifier}]
Examples:
    profile:abc-123
    job:def-456
    dashboard:member:abc-123
    job_search:a1b2c3d4         (hash of query params)
"""

import hashlib
import json
from typing import Any


class CacheKey:
    """Builder for namespaced, predictable cache keys."""

    # ── Entity lookups ────────────────────────────────────────────────
    @staticmethod
    def profile(member_id: str) -> str:
        return f"profile:{member_id}"

    @staticmethod
    def job(job_id: str) -> str:
        return f"job:{job_id}"

    @staticmethod
    def recruiter(recruiter_id: str) -> str:
        return f"recruiter:{recruiter_id}"

    # ── Dashboards ────────────────────────────────────────────────────
    @staticmethod
    def member_dashboard(member_id: str) -> str:
        return f"dashboard:member:{member_id}"

    @staticmethod
    def recruiter_dashboard(recruiter_id: str) -> str:
        return f"dashboard:recruiter:{recruiter_id}"

    # ── Search results ────────────────────────────────────────────────
    @staticmethod
    def _param_hash(params: dict) -> str:
        """Deterministic short hash of search params (sha256, FIPS-safe)."""
        stable = json.dumps(
            {k: v for k, v in sorted(params.items()) if v is not None},
            sort_keys=True,
        )
        return hashlib.sha256(stable.encode()).hexdigest()[:12]

    @staticmethod
    def job_search(**params: Any) -> str:
        """Deterministic key from search params. Same filters → same key."""
        return f"job_search:{CacheKey._param_hash(params)}"

    @staticmethod
    def member_search(**params: Any) -> str:
        return f"member_search:{CacheKey._param_hash(params)}"

    # ── Recruiter-scoped lists ────────────────────────────────────────
    @staticmethod
    def recruiter_jobs(recruiter_id: str) -> str:
        return f"recruiter_jobs:{recruiter_id}"

    # ── Invalidation patterns (for SCAN/delete) ──────────────────────
    PATTERN_ALL_JOB_SEARCHES = "job_search:*"
    PATTERN_ALL_MEMBER_SEARCHES = "member_search:*"

    @staticmethod
    def pattern_member(member_id: str) -> tuple[str, ...]:
        """All keys related to a member — scoped to avoid cross-domain collisions."""
        return (
            f"profile:{member_id}",
            f"dashboard:member:{member_id}",
        )

    @staticmethod
    def pattern_job(job_id: str) -> tuple[str, ...]:
        """All keys related to a job."""
        return (f"job:{job_id}",)
