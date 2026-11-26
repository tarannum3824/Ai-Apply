"""Shared text normalization and evidence boundaries."""

import re
import unicodedata


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip()


def passages(text: str) -> list[str]:
    return [
        part.strip(" \t•*-")
        for part in re.split(r"\n+|;\s*|(?<=[.!?])\s+(?=[A-Z])", text)
        if part.strip(" \t•*-")
    ]


def contains(text: str, phrase: str) -> bool:
    return bool(re.search(r"(?<![\w+#])" + re.escape(phrase) + r"(?![\w+#])", text))


def affirmative_passages(text: str) -> list[str]:
    chunks = re.split(r"\bbut\b|\bhowever\b|\balthough\b", text)
    excluded = (
        r"\b(?:no\s+|not\s+(?!only\b)|never\b|without\b|lack(?:s|ing)?\b|"
        r"(?:currently )?learning (?!management\b)|interested in\b|familiarizing\b|"
        r"planned\b|aspiring\b|in progress\b|incomplete\b)"
    )
    return [chunk for chunk in chunks if chunk.strip() and not re.search(excluded, chunk, re.I)]
