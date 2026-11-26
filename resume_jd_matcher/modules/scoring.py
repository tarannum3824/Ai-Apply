"""Aggregate evidence scores with explicit, inspectable weights."""

from dataclasses import dataclass

from modules.matching_engine import Match

WEIGHTS = {
    "Technical Skills": 30,
    "Tools & Technologies": 20,
    "Qualifications": 10,
    "Experience": 20,
    "Education": 10,
    "Responsibilities": 10,
}
CREDIT = {"Matched": 1.0, "Partial": 0.5, "Missing": 0.0}


@dataclass(frozen=True)
class CategoryScore:
    percent: float | None
    effective_weight: float
    requirements: int


@dataclass(frozen=True)
class Score:
    overall: float | None
    categories: dict[str, CategoryScore]


def calculate_score(matches: list[Match]) -> Score:
    grouped = {category: [] for category in WEIGHTS}
    for match in matches:
        grouped[match.requirement.category].append(match)
    active_weight = sum(weight for category, weight in WEIGHTS.items() if grouped[category])
    categories = {}
    overall = 0.0

    for category, nominal_weight in WEIGHTS.items():
        entries = grouped[category]
        if not entries:
            categories[category] = CategoryScore(None, 0, 0)
            continue
        priorities = [0.5 if entry.requirement.preferred else 1.0 for entry in entries]
        percent = 100 * sum(CREDIT[entry.status] * priority for entry, priority in zip(entries, priorities)) / sum(priorities)
        effective_weight = nominal_weight / active_weight
        categories[category] = CategoryScore(percent, effective_weight * 100, len(entries))
        overall += percent * effective_weight

    return Score(overall if active_weight else None, categories)
