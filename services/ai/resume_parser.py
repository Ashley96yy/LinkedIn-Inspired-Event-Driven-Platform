"""
Resume Parser Skill — extracts structured data from raw resume text.

Uses spaCy en_core_web_sm for entity extraction (organizations, education
institutions) and regex for structured fields (years of experience, skills
section, job titles).

Tuned for the Kaggle Resume.csv format (uppercase section headers, comma-
separated skills lists, "Month YYYY to Month YYYY" date ranges).
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Optional

import spacy

from services.ai.config import SPACY_MODEL

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _nlp():
    """Lazy-load spaCy model once per process."""
    return spacy.load(SPACY_MODEL)


# ── Regex patterns tuned for Kaggle Resume.csv format ────────────────────────

# Matches the Skills section and captures everything after it.
# Example match: "Skills     Accounting, ads, advertising, analytical skills, ..."
_SKILLS_SECTION = re.compile(
    r"(?is)\bSkills\b[\s:]*\n?(.{20,3000}?)(?:\Z|(?:\n\s*[A-Z][A-Z ]{3,}\s*\n))"
)

# Years of experience: "15+ years", "3 years of experience", "over 5 years"
_YEARS_EXP = re.compile(
    r"\b(\d{1,2})\+?\s*years?\s+(?:of\s+)?(?:professional\s+)?experience\b",
    re.IGNORECASE,
)

# Common degree keywords — matched case-insensitively inside Education section
_DEGREE_KEYWORDS = [
    "PhD",
    "Ph.D",
    "Doctorate",
    "Master",
    "MS ",
    "M.S.",
    "MBA",
    "MA ",
    "M.A.",
    "Bachelor",
    "BS ",
    "B.S.",
    "BA ",
    "B.A.",
    "B.Tech",
    "B.E.",
    "Associate",
    "Diploma",
    "High School Diploma",
]

# Uppercase job-title-ish lines (common in Kaggle resumes)
# Matches 2-6 words of CAPS possibly with slashes
_TITLE_LINE = re.compile(r"^[A-Z][A-Z /&]{3,60}$", re.MULTILINE)

# Educational section markers to narrow spaCy ORG extraction
_EDU_SECTION = re.compile(
    r"(?is)\bEducation\b[\s:]*\n?(.{10,2000}?)(?:\Z|(?:\n\s*[A-Z][A-Z ]{3,}\s*\n))"
)


def _extract_skills(text: str) -> list[str]:
    """Pull the Skills section and split on commas. Fallback: empty list."""
    m = _SKILLS_SECTION.search(text)
    if not m:
        return []

    raw = m.group(1)
    # Normalize whitespace, split on commas OR bullet-ish characters
    parts = re.split(r"[,•·\u2022]+", raw)

    skills = []
    for p in parts:
        s = p.strip().strip(".").strip()
        # Skip empty, too long (likely a sentence), or too short fragments
        if not s or len(s) > 60 or len(s) < 2:
            continue
        # Skip if it looks like a sentence (contains common filler verbs)
        if re.search(r"\b(is|are|was|were|have|has|the|and|of|to|in|for)\s", s, re.I):
            continue
        skills.append(s)

    # Dedupe while preserving order
    seen = set()
    unique = []
    for s in skills:
        key = s.lower()
        if key not in seen:
            seen.add(key)
            unique.append(s)

    return unique[:50]  # cap to keep output manageable


def _extract_years_experience(text: str) -> Optional[int]:
    """Extract 'N years experience' from resume text. None if not found."""
    m = _YEARS_EXP.search(text)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def _extract_education(text: str) -> list[str]:
    """
    Extract education entries (degrees + schools).

    Strategy: find the Education section, then pull out degree keywords and
    use spaCy ORG entities within that section for school names.
    """
    results: list[str] = []

    m = _EDU_SECTION.search(text)
    section = m.group(1) if m else text

    # 1. Match degree keywords
    for degree in _DEGREE_KEYWORDS:
        if re.search(rf"\b{re.escape(degree)}", section, re.IGNORECASE):
            results.append(degree.strip())

    # 2. spaCy ORG entities within the education section
    if m:
        doc = _nlp()(section)
        for ent in doc.ents:
            if ent.label_ == "ORG":
                school = ent.text.strip()
                if 3 < len(school) < 80 and school not in results:
                    results.append(school)

    # Dedupe while preserving order
    seen = set()
    unique = []
    for r in results:
        key = r.lower()
        if key not in seen:
            seen.add(key)
            unique.append(r)

    return unique[:10]


def _extract_titles(text: str) -> list[str]:
    """
    Extract job titles.

    Strategy: match uppercase-line titles (Kaggle format) + spaCy NER
    for title-like noun phrases.
    """
    titles = set()

    # 1. Kaggle-format uppercase lines
    for m in _TITLE_LINE.finditer(text):
        line = m.group(0).strip()
        # Skip all-caps section headers that aren't titles
        if line.upper() in {
            "SKILLS",
            "EDUCATION",
            "EXPERIENCE",
            "SUMMARY",
            "HIGHLIGHTS",
            "ACCOMPLISHMENTS",
            "PROFESSIONAL SUMMARY",
        }:
            continue
        if 5 < len(line) < 60:
            # Convert SCREAMING to Title Case for readability
            titles.add(line.title())

    # 2. Add a handful of common title keywords via regex (case-insensitive)
    title_kw_re = re.compile(
        r"\b(Manager|Engineer|Analyst|Developer|Designer|Consultant|"
        r"Director|Administrator|Specialist|Coordinator|Associate|"
        r"Architect|Lead|Scientist|Officer|Intern)\b",
        re.IGNORECASE,
    )
    for m in title_kw_re.finditer(text):
        # Take up to 3 words preceding the keyword + the keyword itself
        start = max(0, m.start() - 40)
        snippet = text[start : m.end()].strip().split("\n")[-1].strip()
        # Take the last 2-4 words
        words = snippet.split()[-4:]
        if 2 <= len(words) <= 4:
            title = " ".join(words).strip(",.")
            if 5 < len(title) < 60:
                titles.add(title.title())

    return list(titles)[:10]


def parse_resume(resume_text: str) -> dict:
    """
    Parse a raw resume string into structured fields.

    Returns a dict with keys: skills, years_experience, education, titles.
    Never raises — returns empty lists / None on failure.
    """
    if not resume_text or not isinstance(resume_text, str):
        return {"skills": [], "years_experience": None, "education": [], "titles": []}

    try:
        return {
            "skills": _extract_skills(resume_text),
            "years_experience": _extract_years_experience(resume_text),
            "education": _extract_education(resume_text),
            "titles": _extract_titles(resume_text),
        }
    except Exception as e:  # noqa: BLE001
        logger.warning("parse_resume failed: %s", e)
        return {"skills": [], "years_experience": None, "education": [], "titles": []}
