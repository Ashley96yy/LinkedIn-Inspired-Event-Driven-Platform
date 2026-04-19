"""
Job-Candidate Matching Skill.

Uses TF-IDF + cosine similarity on the union of job-required skills and
candidate skills to rank candidates. No embeddings, no LLMs — simple, fast,
and interpretable (which is what the professor asked for).
"""

from __future__ import annotations

import logging
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)


def _skills_to_doc(skills: list[str]) -> str:
    """Convert a list of skills into a single whitespace-joined lowercased string."""
    if not skills:
        return ""
    return " ".join(s.lower().strip() for s in skills if s and s.strip())


def _reasons_for_match(
    job_skills: list[str],
    candidate_skills: list[str],
    job_location: Optional[str],
    candidate_location: Optional[str],
    job_seniority: Optional[str],
    candidate_years: Optional[int],
) -> list[str]:
    """Generate human-readable reasons for the match score."""
    reasons: list[str] = []

    # Skill overlap
    job_lc = {s.lower().strip() for s in job_skills}
    cand_lc = {s.lower().strip() for s in candidate_skills}
    overlap = job_lc & cand_lc
    if overlap:
        # Show up to 3 overlapping skills
        sample = sorted(overlap)[:3]
        reasons.append(f"Skills overlap: {', '.join(sample)}")
    elif cand_lc and job_lc:
        reasons.append("Partial skills match")

    # Location
    if job_location and candidate_location:
        if (
            job_location.lower() in candidate_location.lower()
            or candidate_location.lower() in job_location.lower()
        ):
            reasons.append("Location match")

    # Seniority
    if job_seniority and candidate_years is not None:
        seniority_min_years = {
            "entry": 0,
            "mid": 2,
            "senior": 5,
            "staff": 8,
            "principal": 10,
        }
        min_years = seniority_min_years.get(job_seniority.lower())
        if min_years is not None and candidate_years >= min_years:
            reasons.append(f"Experience level matches {job_seniority}")

    if not reasons:
        reasons.append("Base profile considered")

    return reasons


def rank_candidates(
    job_requirements: dict,
    candidate_profiles: list[dict],
    top_n: int = 10,
) -> list[dict]:
    """
    Rank candidates against job requirements using TF-IDF cosine similarity.

    Args:
        job_requirements: dict with 'skills_required', 'location', 'seniority_level'
        candidate_profiles: list of dicts with 'member_id', 'skills', 'location',
                            'years_experience', 'headline'
        top_n: maximum number of ranked candidates to return

    Returns a list of dicts: [{"member_id", "match_score" (0-1), "reasons"}, ...]
    sorted descending by match_score. Always returns a list, never raises.
    """
    if not candidate_profiles:
        return []

    job_skills = job_requirements.get("skills_required", []) or []
    job_doc = _skills_to_doc(job_skills)

    if not job_doc:
        # No skills to compare against — return everyone with score 0
        return [
            {
                "member_id": c["member_id"],
                "match_score": 0.0,
                "reasons": ["No job skills specified"],
            }
            for c in candidate_profiles[:top_n]
        ]

    # Build candidate skill docs
    candidate_docs = [_skills_to_doc(c.get("skills", [])) for c in candidate_profiles]

    # Replace empty docs with a space so the vectorizer doesn't crash
    candidate_docs = [d if d else " " for d in candidate_docs]

    # Vectorize: fit on ALL docs (job + candidates) for a shared vocabulary
    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            lowercase=True,
            token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z+#\.\-]+\b",
        )
        all_docs = [job_doc] + candidate_docs
        tfidf = vectorizer.fit_transform(all_docs)

        job_vec = tfidf[0:1]
        cand_matrix = tfidf[1:]

        scores = cosine_similarity(job_vec, cand_matrix)[0]  # shape: (n_candidates,)
    except Exception as e:  # noqa: BLE001
        logger.warning("TF-IDF scoring failed: %s. Falling back to zero scores.", e)
        scores = [0.0] * len(candidate_profiles)

    # Build ranked list
    ranked = []
    for candidate, score in zip(candidate_profiles, scores):
        reasons = _reasons_for_match(
            job_skills=job_skills,
            candidate_skills=candidate.get("skills", []) or [],
            job_location=job_requirements.get("location"),
            candidate_location=candidate.get("location"),
            job_seniority=job_requirements.get("seniority_level"),
            candidate_years=candidate.get("years_experience"),
        )
        ranked.append(
            {
                "member_id": candidate["member_id"],
                "match_score": round(float(score), 4),
                "reasons": reasons,
            }
        )

    # Sort descending by score, then return top N
    ranked.sort(key=lambda x: x["match_score"], reverse=True)
    return ranked[:top_n]
