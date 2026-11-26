"""Read supported resume formats without writing uploads to disk."""

from io import BytesIO
from pathlib import PurePath

import pymupdf
from docx import Document

MAX_BYTES = 10 * 1024 * 1024


class ResumeError(ValueError):
    """An upload could not be used as a resume."""


def extract_resume(filename: str, data: bytes) -> str:
    extension = PurePath(filename).suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise ResumeError("Upload a PDF or DOCX file.")
    if not data:
        raise ResumeError("The uploaded file is empty.")
    if len(data) > MAX_BYTES:
        raise ResumeError("Upload a file no larger than 10 MB.")

    try:
        if extension == ".pdf":
            with pymupdf.open(stream=data, filetype="pdf") as document:
                if not document.is_pdf:
                    raise ResumeError("The uploaded file is not a PDF.")
                if document.needs_pass:
                    raise ResumeError("Upload a PDF without password protection.")
                lines = [page.get_text(sort=True) for page in document]
        else:
            document = Document(BytesIO(data))
            lines = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    lines.append(" | ".join(cell.text for cell in row.cells))
    except ResumeError:
        raise
    except Exception as error:
        raise ResumeError("The file could not be read. Upload a valid PDF or DOCX.") from error

    resume = "\n".join(line.strip() for line in lines if line.strip())
    if not any(character.isalpha() for character in resume):
        raise ResumeError("No readable text was found. For a scanned PDF, upload a text-based copy.")
    return resume
