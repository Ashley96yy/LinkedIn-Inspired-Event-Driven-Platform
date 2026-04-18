"""Unit tests for the Resume Parser skill. No DB required."""

from services.ai.resume_parser import parse_resume

SAMPLE_HR_RESUME = """
         HR ADMINISTRATOR/MARKETING ASSOCIATE

HR ADMINISTRATOR       Summary     Dedicated Customer Service Manager with 15+ years of experience in Hospitality and Customer Service Management.

Experience      HR Administrator/Marketing Associate    Dec 2013   to   Current      Company Name

Education      Business Administration   1999     Jefferson College

Skills     Accounting, ads, advertising, analytical skills, benefits, billing, budgeting, Customer Service, data analysis, employee relations, Human Resources, Marketing, medical billing, medical terminology, payroll, public relations, reporting, statistics
"""


def test_parse_resume_returns_dict_with_expected_keys():
    result = parse_resume(SAMPLE_HR_RESUME)
    assert isinstance(result, dict)
    assert set(result.keys()) == {"skills", "years_experience", "education", "titles"}


def test_parse_resume_extracts_years_experience():
    result = parse_resume(SAMPLE_HR_RESUME)
    assert result["years_experience"] == 15


def test_parse_resume_extracts_skills_from_skills_section():
    result = parse_resume(SAMPLE_HR_RESUME)
    skills = [s.lower() for s in result["skills"]]
    # Should find at least a few of these
    expected_sample = ["accounting", "marketing", "customer service", "payroll"]
    found = [s for s in expected_sample if s in skills]
    assert len(found) >= 3, f"Expected at least 3 skills, found: {found}"


def test_parse_resume_extracts_education():
    result = parse_resume(SAMPLE_HR_RESUME)
    edu_lower = [e.lower() for e in result["education"]]
    # Should find at least one of: Bachelor, Business Administration, Jefferson
    has_edu_signal = any(
        kw in " ".join(edu_lower)
        for kw in ["bachelor", "business", "jefferson", "college", "high school"]
    )
    assert has_edu_signal, f"No education signal in: {result['education']}"


def test_parse_resume_handles_empty_text():
    result = parse_resume("")
    assert result == {
        "skills": [],
        "years_experience": None,
        "education": [],
        "titles": [],
    }


def test_parse_resume_handles_none_gracefully():
    result = parse_resume(None)  # type: ignore[arg-type]
    assert result["skills"] == []
    assert result["years_experience"] is None


def test_parse_resume_handles_text_without_skills_section():
    text = "Just a random blurb about someone with 5 years experience. No sections."
    result = parse_resume(text)
    assert result["years_experience"] == 5
    assert result["skills"] == []


def test_parse_resume_numbers_in_skills_filter():
    """Make sure filler sentences don't end up in the skills list."""
    result = parse_resume(SAMPLE_HR_RESUME)
    for skill in result["skills"]:
        assert len(skill) <= 60
        # Should not contain "the", "is", "was" etc.
        assert " is " not in skill.lower()
