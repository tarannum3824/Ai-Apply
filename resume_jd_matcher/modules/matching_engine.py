"""Score requirements with explicit resume evidence and conservative partial credit."""

from dataclasses import dataclass
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from modules.jd_analyzer import DEGREES, KEYWORD_IGNORE, SKILLS, TOOLS, YEARS, Requirement, analyze_jd, mentions
from utils.text_processing import affirmative_passages, contains, normalize, passages

PARAPHRASES = {
    "design": r"design(?:s|ed|ing)?|architect(?:s|ed|ing)?",
    "build": r"build(?:s|ing)?|built|develop(?:s|ed|ing)?|creat(?:e|es|ed|ing)",
    "lead": r"lead(?:s|ing)?|led|manag(?:e|es|ed|ing)|supervis(?:e|es|ed|ing)",
    "deploy": r"deploy(?:s|ed|ing|ment)?|roll(?:s|ed|ing)? out",
    "maintain": r"maintain(?:s|ed|ing)?|maintained",
    "collaborate": r"collaborat(?:e|es|ed|ing|ion)|partner(?:s|ed|ing)?",
    "analyze": r"analy[sz](?:e|es|ed|ing)|analysis",
    "monitor": r"monitor(?:s|ed|ing)?|track(?:s|ed|ing)?",
    "optimize": r"optimi[sz](?:e|es|ed|ing|ation)|improv(?:e|es|ed|ing)",
    "certificate": r"certification|certificate",
}
STOP = ENGLISH_STOP_WORDS | KEYWORD_IGNORE | {
    "must", "have", "use", "junior", "senior", "hands", "demonstrated", "professional",
    "equivalent", "relevant", "demonstrable", "plus", "desired", "proficient", "expertise",
}
RELATED = {
    "Software testing": ("Unit testing",), "Machine learning": ("Deep learning",),
    "SQL": ("PostgreSQL", "MySQL", "SQLite", "SQL Server"),
}


@dataclass(frozen=True)
class Match:
    requirement: Requirement
    status: str
    method: str
    evidence: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Analysis:
    matches: list[Match]
    matched_keywords: list[str]
    missing_keywords: list[str]


def canonical(text: str) -> str:
    raw = normalize(text).replace("\u2013", "-").replace("\u2014", "-")
    for label, aliases in (SKILLS | TOOLS).items():
        for alias in sorted(aliases, key=len, reverse=True):
            raw = re.sub(r"(?<![\w+#])" + re.escape(alias) + r"(?![\w+#])", normalize(label), raw)
    for label, pattern in PARAPHRASES.items():
        raw = re.sub(r"\b(?:" + pattern + r")\b", label, raw)
    return raw


def terms(text: str) -> list[str]:
    tokens = re.findall(r"[a-z][a-z0-9+#]*(?:[.-][a-z0-9+#]+)*", canonical(text))
    return [
        token[:-1] if len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is", "ics")) else token
        for token in tokens if token not in STOP and len(token) > 1
    ]


def similarity(query: str, evidence: list[str]):
    if not terms(query) or not evidence:
        return []
    matrix = TfidfVectorizer(analyzer=terms).fit_transform([query, *evidence])
    scores = cosine_similarity(matrix[0], matrix[1:]).ravel()
    return sorted(zip(scores, evidence), reverse=True)


def compare(requirement: Requirement, evidence: list[str]) -> Match:
    target = normalize(requirement.label)
    kind = requirement.kind

    if kind == "entity":
        for passage in evidence:
            if contains(normalize(passage), target):
                return Match(requirement, "Matched", "Exact", passage)
        for passage in evidence:
            if any(contains(normalize(passage), normalize(alias)) for alias in requirement.aliases):
                return Match(requirement, "Matched", "Alias", passage)
        for passage in evidence:
            for label in RELATED.get(requirement.label, ()):
                if mentions(normalize(passage), {label: (SKILLS | TOOLS)[label]}):
                    return Match(requirement, "Partial", "Related evidence", passage,
                                 f"Mentions {label}. Direct evidence of {requirement.label} is missing.")
        return Match(requirement, "Missing", "No evidence")

    query = target
    duration = YEARS.search(target) if kind == "experience" else None
    degrees = mentions(target, DEGREES) if kind == "education" else []
    if degrees:
        for label in degrees:
            for alias in (label, *DEGREES[label]):
                query = re.sub(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", " ", query, flags=re.I)
    if duration:
        query = YEARS.sub("", normalize(query))
    needed = set(terms(query))
    rank = list(DEGREES)
    partial = None

    for score, passage in similarity(query, evidence) if needed else [(0, entry) for entry in evidence]:
        normalized = normalize(passage)
        overlap = needed.intersection(terms(passage))
        coverage = len(overlap) / len(needed) if needed else 1
        method = "Exact" if contains(normalized, target) else "Semantic"

        if kind == "education":
            credentials = mentions(normalized, DEGREES)
            if degrees and not credentials:
                continue
            if degrees and max(map(rank.index, credentials)) < min(map(rank.index, degrees)):
                if coverage == 1:
                    partial = partial or Match(requirement, "Partial", "Education evidence", passage,
                                               "The listed degree is below the stated level.")
                continue

        if kind == "experience" and duration:
            if coverage < 1:
                continue
            claimed = YEARS.search(normalized)
            if claimed and float(claimed[1]) >= float(duration[1]):
                return Match(requirement, "Matched", "Duration and scope", passage)
            detail = (
                f"States {claimed[1]} years. The requirement asks for at least {duration[1]}."
                if claimed else "Relevant evidence appears, with no explicit duration in the same passage."
            )
            partial = partial or Match(requirement, "Partial", "Experience evidence", passage, detail)
            continue

        numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", query))
        supported_numbers = numbers.issubset(re.findall(r"\b\d+(?:\.\d+)?\b", normalized))
        if supported_numbers and (contains(normalized, target) or (coverage == 1 and (score >= 0.45 or not needed))):
            return Match(requirement, "Matched", method, passage)
        if coverage >= 0.6 and len(overlap) >= 2 and score >= 0.22:
            partial = partial or Match(requirement, "Partial", "Semantic", passage,
                                       "The passage supports part of the requirement.")
    return partial or Match(requirement, "Missing", "No evidence")


def match_resume(resume: str, jd: str) -> Analysis:
    evidence = [chunk.strip() for line in passages(resume) for chunk in affirmative_passages(line)]
    requirements = analyze_jd(jd)
    matches = [compare(requirement, evidence) for requirement in requirements]

    evidence_text = " ".join(evidence)
    resume_terms = set(terms(evidence_text))
    catalog = SKILLS | TOOLS
    catalog_terms = set(terms(" ".join(catalog)))
    keyword_hits = {m.requirement.label for m in matches if m.requirement.kind == "entity" and m.status == "Matched"}
    keyword_gaps = {m.requirement.label for m in matches if m.requirement.kind == "entity" and m.status == "Missing"}
    for requirement in requirements:
        if requirement.kind != "entity":
            for token in set(terms(requirement.source)) - catalog_terms:
                (keyword_hits if token in resume_terms else keyword_gaps).add(token)
    return Analysis(matches, sorted(keyword_hits, key=str.casefold), sorted(keyword_gaps, key=str.casefold))
