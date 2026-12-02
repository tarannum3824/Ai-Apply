"""Build a separate resume copy with clearly marked suggestions to verify."""

from collections import defaultdict
from io import BytesIO
from pathlib import PurePath
import textwrap

import pymupdf
from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from modules.matching_engine import Analysis

SUGGESTIONS_TITLE = "Suggested additions to verify"
DISCLAIMER = (
    "These are suggestions based on the job description, not verified qualifications. "
    "Only include items that accurately reflect your experience."
)
CATEGORIES = (
    "Technical Skills",
    "Tools & Technologies",
    "Qualifications",
    "Experience",
    "Education",
    "Responsibilities",
)


def group_missing_suggestions(analysis: Analysis) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for match in analysis.matches:
        if match.status == "Missing" and match.requirement.label not in grouped[match.requirement.category]:
            grouped[match.requirement.category].append(match.requirement.label)
    return {
        category: grouped[category]
        for category in CATEGORIES
        if grouped[category]
    }


def _review_filename(filename: str) -> str:
    path = PurePath(filename)
    return f"{path.stem}_reviewed{path.suffix.lower()}"


def _append_pdf_suggestions(data: bytes, suggestions: dict[str, list[str]]) -> bytes:
    if not suggestions:
        return data

    document = pymupdf.open(stream=data, filetype="pdf")
    page_size = document[0].rect
    page = None
    y = 0
    margin = 48
    width = page_size.width - margin * 2

    def new_page(continued=False):
        nonlocal page, y
        page = document.new_page(width=page_size.width, height=page_size.height)
        title = f"{SUGGESTIONS_TITLE} (continued)" if continued else SUGGESTIONS_TITLE
        page.insert_text((margin, 42), title, fontname="hebo", fontsize=18, color=(0.09, 0.25, 0.22))
        page.insert_textbox(
            (margin, 54, page_size.width - margin, 88),
            DISCLAIMER,
            fontname="helv",
            fontsize=9,
            color=(0.28, 0.28, 0.28),
        )
        y = 112

    new_page()
    for category, items in suggestions.items():
        if y + 34 > page_size.height - margin:
            new_page(continued=True)
        page.insert_text((margin, y + 15), category, fontname="hebo", fontsize=12, color=(0.09, 0.25, 0.22))
        y += 24
        for item in items:
            lines = textwrap.wrap(f"- {item}", width=76) or ["-"]
            for line in lines:
                if y + 16 > page_size.height - margin:
                    new_page(continued=True)
                    page.insert_text(
                        (margin, y + 15), f"{category} (continued)",
                        fontname="hebo", fontsize=12, color=(0.09, 0.25, 0.22),
                    )
                    y += 24
                page.draw_rect(
                    pymupdf.Rect(margin - 4, y - 2, margin + width, y + 14),
                    color=None,
                    fill=(1, 0.94, 0.62),
                    overlay=True,
                )
                page.insert_text((margin, y + 11), line, fontname="helv", fontsize=10, color=(0.12, 0.12, 0.12))
                y += 16
            y += 8

    reviewed = document.tobytes()
    document.close()
    return reviewed


def _append_docx_suggestions(data: bytes, suggestions: dict[str, list[str]]) -> bytes:
    if not suggestions:
        return data

    document = Document(BytesIO(data))
    document.add_page_break()
    document.add_heading(SUGGESTIONS_TITLE, level=1)
    document.add_paragraph(DISCLAIMER)
    for category, items in suggestions.items():
        document.add_heading(category, level=2)
        for item in items:
            paragraph = document.add_paragraph(style="List Bullet")
            run = paragraph.add_run(item)
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def create_review_document(
    filename: str,
    data: bytes,
    analysis: Analysis,
) -> tuple[str, bytes]:
    extension = PurePath(filename).suffix.lower()
    suggestions = group_missing_suggestions(analysis)
    if extension == ".pdf":
        updated = _append_pdf_suggestions(data, suggestions)
    elif extension == ".docx":
        updated = _append_docx_suggestions(data, suggestions)
    else:
        raise ValueError("Review supports PDF and DOCX resumes.")
    return _review_filename(filename), updated
