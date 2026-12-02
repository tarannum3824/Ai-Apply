from io import BytesIO
from pathlib import Path
import unittest

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
import pymupdf
from streamlit.testing.v1 import AppTest

from modules.matching_engine import match_resume
from modules.resume_parser import ResumeError, extract_resume
from modules.resume_review import create_review_document, group_missing_suggestions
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
    def test_review_copy_appends_highlighted_suggestions_without_changing_original(self):
        analysis = match_resume("Python", "Technical Skills: Python, Rust\nTools: Docker")
        original_resume = (
            "Experience\nAcme | Jan 2020 - Present\n"
            "Education\nState University | 2015 - 2019\n"
            "Projects\nResume Matcher | Mar 2022 - Jun 2022"
        )
        original = docx_resume(original_resume)
        filename, updated = create_review_document("resume.docx", original, analysis)

        self.assertEqual(filename, "resume_reviewed.docx")
        self.assertEqual(extract_resume("resume.docx", original), original_resume)
        updated_text = extract_resume(filename, updated)
        for date in ("Jan 2020 - Present", "2015 - 2019", "Mar 2022 - Jun 2022"):
            self.assertIn(date, updated_text)
        self.assertEqual(
            group_missing_suggestions(analysis),
            {"Technical Skills": ["Rust"], "Tools & Technologies": ["Docker"]},
        )
        updated_document = Document(BytesIO(updated))
        self.assertIn("Suggested additions to verify", [paragraph.text for paragraph in updated_document.paragraphs])
        highlighted = [
            run for paragraph in updated_document.paragraphs for run in paragraph.runs
            if run.text in {"Rust", "Docker"}
        ]
        self.assertEqual(len(highlighted), 2)
        self.assertTrue(all(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in highlighted))

    def test_review_pdf_appends_suggestions_and_no_missing_items_preserve_bytes(self):
        analysis = match_resume("Python", "Skills: Python, Rust")
        original = pdf_resume("Python")
        filename, updated = create_review_document("resume.pdf", original, analysis)

        self.assertEqual(filename, "resume_reviewed.pdf")
        with pymupdf.open(stream=original, filetype="pdf") as source:
            self.assertEqual(len(source), 1)
            self.assertEqual(source[0].get_text().strip(), "Python")
        with pymupdf.open(stream=updated, filetype="pdf") as reviewed:
            self.assertEqual(len(reviewed), 2)
            self.assertIn("Suggested additions to verify", reviewed[1].get_text())
            self.assertIn("Rust", reviewed[1].get_text())

        no_missing = match_resume("Python", "Skills: Python")
        same_filename, same_data = create_review_document("resume.pdf", original, no_missing)
        self.assertEqual(same_filename, "resume_reviewed.pdf")
        self.assertEqual(same_data, original)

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

    def test_review_resume_only_appears_after_analysis_and_opens_on_click(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
        self.assertFalse(app.exception)
        self.assertNotIn("Review Resume", [button.label for button in app.button])

        app.file_uploader[0].set_value(("resume.pdf", pdf_resume(RESUME), "application/pdf"))
        app.text_area[0].set_value("Technical Skills: Python, Rust").run()
        analyze_button = next(button for button in app.button if button.label == "Analyze Resume Match")
        analyze_button.click().run()
        self.assertFalse(app.exception)
        self.assertIn("Review Resume", [button.label for button in app.button])
        self.assertNotIn("Download updated resume", [button.label for button in app.get("download_button")])

        review_button = next(button for button in app.button if button.label == "Review Resume")
        review_button.click().run()
        self.assertFalse(app.exception)
        self.assertIn("Download updated resume", [button.label for button in app.get("download_button")])
        self.assertIn("Close review", [button.label for button in app.button])
        self.assertEqual(len(app.image), 3)
        next(button for button in app.button if button.label == "Close review").click().run()
        self.assertFalse(app.exception)
        self.assertNotIn("Download updated resume", [button.label for button in app.get("download_button")])
