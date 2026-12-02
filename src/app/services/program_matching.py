import re
from collections.abc import Iterable, Sequence

from ..models.models import PastEducation, Professor, Program, User

WEIGHT_RESEARCH = 50
WEIGHT_DEGREE = 20
WEIGHT_MAJOR = 15
WEIGHT_CAREER = 15

# Display bump so mid-range fits read warmer without changing relative order.
SCORE_DISPLAY_BUMP = 1.5

DEGREE_ALIASES = {
    "master s": "Masters",
    "masters": "Masters",
    "master": "Masters",
    "m s": "Masters",
    "ms": "Masters",
    "phd": "PhD",
    "ph d": "PhD",
    "combined": "Combined",
    "combined degree": "Combined",
}

# Career goals that can be scored against program/professor data.
# "location" and "career outcomes" are skipped (no comparable fields yet).
SCORABLE_CAREER_GOALS = frozenset({"funding", "research opportunities"})


def normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _phrase_in_corpus(phrase: str, corpus: str) -> bool:
    if not phrase or not corpus:
        return False
    return f" {phrase} " in f" {corpus} "


def _program_text(program: Program) -> str:
    return normalize(
        " ".join(
            [
                program.program_name or "",
                program.field or "",
                program.description or "",
                *(program.program_content or []),
            ]
        )
    )


def _professor_corpus(professors: Sequence[Professor] | None) -> str:
    if not professors:
        return ""

    parts: list[str] = []
    for professor in professors:
        if professor.department:
            parts.append(professor.department)
        parts.extend(professor.research_interests or [])
    return normalize(" ".join(parts))


def _match_corpus(program: Program, professors: Sequence[Professor] | None) -> str:
    return normalize(
        " ".join(
            part
            for part in (_program_text(program), _professor_corpus(professors))
            if part
        )
    )


def _research_interest_fraction(
    interests: Sequence[str],
    corpus: str,
) -> float | None:
    """Fraction of user interests that appear in the program+professor corpus."""
    if not interests:
        return None
    if not corpus:
        return 0.0

    hits = sum(1 for interest in interests if _phrase_in_corpus(interest, corpus))
    return hits / len(interests)


def _preferred_degrees(user: User) -> set[str]:
    return {
        DEGREE_ALIASES[normalized]
        for preference in (user.program_interests or [])
        if (normalized := normalize(preference)) in DEGREE_ALIASES
    }


def _degree_fraction(program: Program, preferred: set[str]) -> float | None:
    if not preferred:
        return None
    return 1.0 if program.degree_type.value in preferred else 0.0


def _token_overlap(a: str, b: str) -> float:
    """Jaccard overlap of token sets; 1.0 if either is a whole-phrase substring."""
    if not a or not b:
        return 0.0
    if _phrase_in_corpus(a, b) or _phrase_in_corpus(b, a):
        return 1.0

    tokens_a = set(a.split())
    tokens_b = set(b.split())
    if not tokens_a or not tokens_b:
        return 0.0

    overlap = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(overlap) / len(union)


def _major_fraction(program: Program, education: Iterable[PastEducation] | None) -> float | None:
    majors = [
        normalize(entry.major)
        for entry in (education or [])
        if entry.major and normalize(entry.major)
    ]
    if not majors:
        return None

    target = _program_text(program)
    if not target:
        return 0.0

    scores = [_token_overlap(major, target) for major in majors]
    return sum(scores) / len(scores)


def _career_fraction(
    program: Program,
    user: User,
    professors: Sequence[Professor] | None,
) -> float | None:
    priorities = {
        normalize(priority)
        for priority in (user.career_goals or [])
        if normalize(priority) in SCORABLE_CAREER_GOALS
    }
    if not priorities:
        return None

    scores: list[float] = []

    if "funding" in priorities:
        scores.append(1.0 if program.funding_available else 0.0)

    if "research opportunities" in priorities:
        has_research = any(
            bool(professor.research_interests)
            for professor in (professors or [])
        )
        scores.append(1.0 if has_research else 0.0)

    if not scores:
        return None

    return sum(scores) / len(scores)


def calculate_match_score(
    program: Program,
    user: User,
    professors: Sequence[Professor] | None = None,
) -> int | None:
    """Graded profile similarity (0–100), or None when the profile has no usable signals.

    Weights apply only for criteria the user has filled in:
    - research interests (50): fraction that hit program text or professor interests
    - degree preference (20): preferred degree matches program.degree_type
    - education major (15): major token/phrase overlap with program field/name/content
    - career goals (15): Funding / Research opportunities only
    """
    if professors is None:
        university = getattr(program, "university", None)
        professors = getattr(university, "professors", None) if university else None

    earned = 0.0
    possible = 0.0

    interests = [
        normalize(interest)
        for interest in (user.research_interests or [])
        if normalize(interest) not in {"", "other"}
    ]
    corpus = _match_corpus(program, professors)
    research = _research_interest_fraction(interests, corpus)
    if research is not None:
        possible += WEIGHT_RESEARCH
        earned += WEIGHT_RESEARCH * research

    degree = _degree_fraction(program, _preferred_degrees(user))
    if degree is not None:
        possible += WEIGHT_DEGREE
        earned += WEIGHT_DEGREE * degree

    major = _major_fraction(program, getattr(user, "past_education", None))
    if major is not None:
        possible += WEIGHT_MAJOR
        earned += WEIGHT_MAJOR * major

    career = _career_fraction(program, user, professors)
    if career is not None:
        possible += WEIGHT_CAREER
        earned += WEIGHT_CAREER * career

    if possible == 0:
        return None

    raw = 100 * earned / possible
    return round(min(100, raw * SCORE_DISPLAY_BUMP))
