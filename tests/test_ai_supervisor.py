"""
Smoke test for Supervisor imports and pure helper functions.
Full integration tests (which need a seeded DB) live in services/ai/tests/.
"""

from services.ai.supervisor import _generate_outreach_draft


def test_outreach_draft_includes_job_title():
    job = {"title": "Senior Data Engineer"}
    candidates = [{"member_id": "m1"}, {"member_id": "m2"}]
    draft = _generate_outreach_draft(job, candidates)

    assert "Senior Data Engineer" in draft
    assert "recruiter" in draft.lower() or "Recruiter" in draft
    assert len(draft) > 100  # meaningful length


def test_outreach_draft_handles_missing_title():
    job = {}  # no title
    draft = _generate_outreach_draft(job, [])
    # Should not crash; should contain the fallback phrase
    assert "this role" in draft.lower()


def test_outreach_draft_handles_empty_candidates():
    job = {"title": "Data Analyst"}
    draft = _generate_outreach_draft(job, [])
    assert draft  # non-empty
    assert "Data Analyst" in draft
