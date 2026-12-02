import re

from ..models.models import Program, User


def normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def calculate_match_score(program: Program, user: User) -> int | None:
    earned = 0
    possible = 0

    program_text = normalize(
        " ".join([
            program.program_name or "",
            program.field or "",
            program.description or "",
            *(program.program_content or []),
        ])
    )

    interests = [
        normalize(interest)
        for interest in (user.research_interests or [])
        if normalize(interest) not in {"", "other"}
    ]

    if interests and program_text:
        possible += 60

        # Treat selected study areas as alternatives:
        # matching any one satisfies this criterion.
        if any(
            f" {interest} " in f" {program_text} "
            for interest in interests
        ):
            earned += 60

    degree_aliases = {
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

    preferred_degrees = {
        degree_aliases[normalized]
        for preference in (user.program_interests or [])
        if (normalized := normalize(preference)) in degree_aliases
    }

    if preferred_degrees:
        possible += 25
        if program.degree_type.value in preferred_degrees:
            earned += 25

    priorities = {
        normalize(priority)
        for priority in (user.career_goals or [])
    }

    if "funding" in priorities:
        possible += 15
        if program.funding_available:
            earned += 15

    if possible == 0:
        return None

    return round(100 * earned / possible)