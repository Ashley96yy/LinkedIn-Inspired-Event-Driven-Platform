"""Unit tests for the Job-Candidate Matcher. No DB required."""

from services.ai.matching import rank_candidates


def _mk_candidate(member_id: str, skills: list[str], **extra) -> dict:
    return {
        "member_id": member_id,
        "skills": skills,
        "location": extra.get("location"),
        "years_experience": extra.get("years_experience"),
        "headline": extra.get("headline"),
    }


def test_rank_empty_candidates_returns_empty():
    result = rank_candidates(
        job_requirements={"skills_required": ["Python"]},
        candidate_profiles=[],
        top_n=10,
    )
    assert result == []


def test_rank_returns_list_of_ranked_candidates():
    job = {"skills_required": ["Python", "SQL", "AWS"]}
    candidates = [
        _mk_candidate("m1", ["Python", "SQL", "AWS"]),
        _mk_candidate("m2", ["JavaScript", "React"]),
        _mk_candidate("m3", ["Python", "AWS"]),
    ]

    result = rank_candidates(
        job_requirements=job, candidate_profiles=candidates, top_n=3
    )

    assert len(result) == 3
    # Perfect overlap candidate should rank first
    assert result[0]["member_id"] == "m1"
    # Scores should be sorted descending
    scores = [r["match_score"] for r in result]
    assert scores == sorted(scores, reverse=True)


def test_rank_no_job_skills_returns_zero_scores():
    candidates = [_mk_candidate("m1", ["Python"])]
    result = rank_candidates(
        job_requirements={"skills_required": []},
        candidate_profiles=candidates,
        top_n=10,
    )
    assert len(result) == 1
    assert result[0]["match_score"] == 0.0


def test_rank_respects_top_n():
    candidates = [_mk_candidate(f"m{i}", ["Python"]) for i in range(20)]
    result = rank_candidates(
        job_requirements={"skills_required": ["Python"]},
        candidate_profiles=candidates,
        top_n=5,
    )
    assert len(result) == 5


def test_rank_includes_reasons():
    job = {"skills_required": ["Python"], "location": "San Jose"}
    candidates = [_mk_candidate("m1", ["Python"], location="San Jose, CA")]
    result = rank_candidates(
        job_requirements=job, candidate_profiles=candidates, top_n=1
    )
    assert result[0]["reasons"]
    # At least one reason should mention skills overlap
    reasons_text = " ".join(result[0]["reasons"]).lower()
    assert "skill" in reasons_text or "overlap" in reasons_text


def test_rank_candidates_with_no_skills():
    """Candidates with empty skills shouldn't crash the vectorizer."""
    candidates = [
        _mk_candidate("m1", []),
        _mk_candidate("m2", ["Python"]),
    ]
    result = rank_candidates(
        job_requirements={"skills_required": ["Python"]},
        candidate_profiles=candidates,
        top_n=10,
    )
    assert len(result) == 2
    # Candidate with Python should score higher
    by_id = {r["member_id"]: r["match_score"] for r in result}
    assert by_id["m2"] >= by_id["m1"]


def test_rank_match_scores_in_range():
    candidates = [_mk_candidate("m1", ["Python"])]
    result = rank_candidates(
        job_requirements={"skills_required": ["Python", "SQL"]},
        candidate_profiles=candidates,
        top_n=1,
    )
    assert 0.0 <= result[0]["match_score"] <= 1.0
