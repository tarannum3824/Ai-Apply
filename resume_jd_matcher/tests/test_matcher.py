from io import BytesIO
from pathlib import Path
import unittest

from docx import Document
import pymupdf
from streamlit.testing.v1 import AppTest

from modules.matching_engine import match_resume
from modules.resume_parser import ResumeError, extract_resume
from modules.scoring import calculate_score


RESUME = """Python, SQL, PostgreSQL, Docker
5 years of experience with Python
Built RESTful APIs
Bachelor's degree in Computer Science
AWS Certified Cloud Practitioner
No experience with Kubernetes"""

STRONG_JD = """Technical Skills: Python, SQL
Tools: Docker, Postgres
Experience: 3+ years of experience with Python
Education: Bachelor's degree in Computer Science
Responsibilities: Develop REST APIs
Qualifications: AWS Certified Cloud Practitioner"""


def pdf_resume(text):
    with pymupdf.open() as document:
        page = document.new_page()
        if text:
            page.insert_text((50, 50), text)
        return document.tobytes()


def docx_resume(text):
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class ResumeMatcherTests(unittest.TestCase):
    def test_pdf_and_docx_strong_match(self):
        for filename, data in (("Test.PDF", pdf_resume(RESUME)), ("Test.docx", docx_resume(RESUME))):
            with self.subTest(filename=filename):
                resume = extract_resume(filename, data)
                result = match_resume(resume, STRONG_JD)
                score = calculate_score(result.matches)
                self.assertGreaterEqual(score.overall, 90)
                self.assertTrue(all(category.requirements for category in score.categories.values()))
                self.assertTrue(any(m.method == "Semantic" and m.status == "Matched" for m in result.matches))

    def test_low_match_and_absent_skills(self):
        result = match_resume(RESUME, "Skills: Python, Rust, Go\nTools: Kubernetes, Terraform, Spark")
        self.assertAlmostEqual(calculate_score(result.matches).overall, 20)
        missing = {match.requirement.label for match in result.matches if match.status == "Missing"}
        self.assertEqual(missing, {"Rust", "Go", "Kubernetes", "Terraform", "Spark"})

    def test_scoped_duration_and_partial_evidence(self):
        result = match_resume("10 years in retail\nDeveloped Python services\nPostgreSQL", "5 years of experience with Python\nSkills: SQL")
        experience = next(match for match in result.matches if match.requirement.category == "Experience")
        self.assertEqual(experience.status, "Partial")
        self.assertNotIn("retail", experience.evidence)
        skills = {match.requirement.label: match.status for match in result.matches}
        self.assertEqual(skills["SQL"], "Partial")

    def test_preferred_requirements_and_inactive_categories(self):
        result = match_resume("Python", "Skills: Python\nRust preferred")
        score = calculate_score(result.matches)
        self.assertAlmostEqual(score.overall, 100 / 1.5)
        self.assertIsNone(score.categories["Education"].percent)

    def test_negated_list_and_uncatalogued_requirement(self):
        result = match_resume(
            "No experience with Rust, Docker or Kubernetes\nWorked with Python",
            "Required skills: Python, Rust, Meditech\nTools: Docker, Kubernetes",
        )
        missing = {match.requirement.label for match in result.matches if match.status == "Missing"}
        self.assertEqual(missing, {"Rust", "Docker", "Kubernetes", "Meditech"})

    def test_invalid_and_empty_uploads(self):
        for filename, data in (
            ("resume.pdf", b""), ("resume.docx", b"broken"), ("resume.pdf", b"broken"),
            ("resume.pdf", pdf_resume("")), ("resume.docx", docx_resume("")),
            ("resume.txt", b"resume"), ("resume.pdf", docx_resume(RESUME)),
        ):
            with self.subTest(filename=filename, size=len(data)), self.assertRaises(ResumeError):
                extract_resume(filename, data)

    def test_streamlit_analysis_lifecycle(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button[0].disabled)
        app.file_uploader[0].set_value(("resume.pdf", pdf_resume(RESUME), "application/pdf"))
        app.text_area[0].set_value(STRONG_JD).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.button[0].disabled)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].label, "Resume Match")
        app.button[1].click().run()
        self.assertFalse(app.metric)
        app.text_area[0].set_value("Tools: Kubernetes").run()
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "0.0%")
        app.file_uploader[0].set_value(
            ("resume.docx", docx_resume("Kubernetes"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        ).run()
        self.assertFalse(app.metric)
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "100.0%")
        app.file_uploader[0].set_value(("invalid.pdf", b"broken", "application/pdf")).run()
        self.assertTrue(app.error)
        self.assertTrue(app.button[0].disabled)
        app.file_uploader[0].set_value(None).run()
        self.assertTrue(app.button[0].disabled)
        self.assertFalse(app.metric)
