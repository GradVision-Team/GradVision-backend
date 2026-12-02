"""Unit tests for graded profile match scoring."""

from types import SimpleNamespace

from app.models.models import DegreeType
from app.services.program_matching import calculate_match_score


def _program(**overrides):
    defaults = {
        "program_name": "AI Masters",
        "field": "Computer Science",
        "description": "",
        "program_content": [],
        "degree_type": DegreeType.masters,
        "funding_available": False,
        "university": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _user(**overrides):
    defaults = {
        "research_interests": [],
        "program_interests": [],
        "career_goals": [],
        "past_education": [],
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _professor(**overrides):
    defaults = {
        "department": None,
        "research_interests": [],
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _education(major: str):
    return SimpleNamespace(major=major)


class TestEmptyProfile:
    def test_returns_none_when_no_usable_signals(self):
        score = calculate_match_score(_program(), _user(), professors=[])
        assert score is None

    def test_ignores_other_and_not_sure(self):
        score = calculate_match_score(
            _program(),
            _user(
                research_interests=["Other"],
                program_interests=["Not sure"],
                career_goals=["Location", "Career outcomes"],
            ),
            professors=[],
        )
        assert score is None


class TestResearchInterests:
    def test_zero_when_no_interest_hits(self):
        score = calculate_match_score(
            _program(field="Biology", program_name="Bio Masters", program_content=[]),
            _user(research_interests=["Computer Science"]),
            professors=[],
        )
        assert score == 0

    def test_partial_credit_for_one_of_two_interests(self):
        score = calculate_match_score(
            _program(
                field="Computer Science",
                program_name="CS Masters",
                program_content=[],
            ),
            _user(
                research_interests=["Computer Science", "Biomedical Engineering"]
            ),
            professors=[],
        )
        # 1 of 2 interests → raw 50, display bump 1.5 → 75
        assert score == 75

    def test_full_credit_via_professor_interests(self):
        score = calculate_match_score(
            _program(
                field="Engineering",
                program_name="Grad Program",
                program_content=[],
                description="",
            ),
            _user(research_interests=["Machine Learning", "Data Science"]),
            professors=[
                _professor(
                    department="EE",
                    research_interests=["machine learning", "data science"],
                )
            ],
        )
        assert score == 100


class TestDegreePreference:
    def test_masters_alias_matches(self):
        score = calculate_match_score(
            _program(degree_type=DegreeType.masters),
            _user(program_interests=["Master's"]),
            professors=[],
        )
        assert score == 100

    def test_degree_mismatch_is_zero(self):
        score = calculate_match_score(
            _program(degree_type=DegreeType.phd),
            _user(program_interests=["Master's"]),
            professors=[],
        )
        assert score == 0


class TestMajorFit:
    def test_exact_major_field_match(self):
        score = calculate_match_score(
            _program(field="Computer Science", program_name="CS Masters"),
            _user(past_education=[_education("Computer Science")]),
            professors=[],
        )
        assert score == 100

    def test_partial_token_overlap(self):
        score = calculate_match_score(
            _program(
                field="Computer Engineering",
                program_name="CE Masters",
                program_content=[],
                description="",
            ),
            _user(past_education=[_education("Computer Science")]),
            professors=[],
        )
        # tokens: {computer, science} vs program text tokens including computer, engineering, ...
        # Jaccard of major tokens vs program tokens is partial, not 0 or 100
        assert 0 < score < 100


class TestCareerGoals:
    def test_funding_available(self):
        score = calculate_match_score(
            _program(funding_available=True),
            _user(career_goals=["Funding"]),
            professors=[],
        )
        assert score == 100

    def test_funding_unavailable(self):
        score = calculate_match_score(
            _program(funding_available=False),
            _user(career_goals=["Funding"]),
            professors=[],
        )
        assert score == 0

    def test_research_opportunities_with_professor_interests(self):
        score = calculate_match_score(
            _program(),
            _user(career_goals=["Research opportunities"]),
            professors=[_professor(research_interests=["nlp"])],
        )
        assert score == 100

    def test_research_opportunities_without_professors(self):
        score = calculate_match_score(
            _program(),
            _user(career_goals=["Research opportunities"]),
            professors=[],
        )
        assert score == 0


class TestMixedCriteria:
    def test_mid_range_score_not_only_zero_or_hundred(self):
        # Research 50: 1/2 hit → 25 earned
        # Degree 20: Masters match → 20 earned
        # Career 15: Funding false → 0 earned
        # possible = 85 → raw ~52.94, bump 1.5 → ~79
        score = calculate_match_score(
            _program(
                field="Computer Science",
                program_name="CS Masters",
                degree_type=DegreeType.masters,
                funding_available=False,
                program_content=[],
            ),
            _user(
                research_interests=["Computer Science", "Mechanical Engineering"],
                program_interests=["Master's"],
                career_goals=["Funding"],
            ),
            professors=[],
        )
        assert score == 79
        assert 0 < score < 100

    def test_uses_professors_from_program_university_when_omitted(self):
        program = _program(
            field="Engineering",
            program_name="Grad Program",
            program_content=[],
            university=SimpleNamespace(
                professors=[
                    _professor(research_interests=["computer science"]),
                ]
            ),
        )
        score = calculate_match_score(
            program,
            _user(research_interests=["Computer Science"]),
        )
        assert score == 100
