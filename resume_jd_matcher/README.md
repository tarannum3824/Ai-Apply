# Resume Match

A local Streamlit app that compares a PDF or DOCX resume against a pasted job description and shows the resume evidence behind each assessment.

## Run locally

From the repository root, enter the project directory and create a virtual environment with Python 3.12 or newer.

```powershell
cd resume_jd_matcher
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`. Open the local URL printed by Streamlit. On Windows, you can also run `.\.venv\Scripts\python.exe -m streamlit run app.py` from the project directory without activating the environment.

Upload a text-based PDF or DOCX up to 10 MB, paste a job description, and select **Analyze Resume Match**. You can preview extracted text, replace the resume, edit the JD and run another comparison, or clear the result while keeping both inputs. Uploads and results live in memory for the current session. Matching makes no external requests and Streamlit usage statistics are disabled.

After analysis, select **Review Resume** to open a large, side-by-side preview overlay with downloads for the original and a separate copy. Close it with the top-right X or **Close review**. The copy preserves the original and appends a page of highlighted, category-grouped suggestions from missing requirements. Suggestions are not verified claims; include them in your resume only if they are accurate. PDF previews retain the document layout. DOCX previews show readable extracted text, while the downloadable DOCX retains the original document and adds the suggestion page.

## Scoring

| Category | Base weight |
| --- | ---: |
| Technical Skills | 30% |
| Tools & Technologies | 20% |
| Qualifications | 10% |
| Experience | 20% |
| Education | 10% |
| Responsibilities | 10% |

Each identified requirement earns 1 for a match, 0.5 for partial evidence, or 0 for missing evidence. Preferred requirements contribute half the weight of required ones. Each category score is the weighted mean of its requirements, expressed as a percentage. The overall score averages the category scores using the base weights, rescaled across categories present in the JD. Keywords are shown for reference and carry no additional weight.

Exact matches and recognized aliases can establish an explicit skill. A related skill can earn partial credit when the resume provides a specific supporting term. Longer statements are compared with local TF-IDF cosine similarity and a small paraphrase vocabulary. The comparison checks which meaningful terms appear together in a resume passage and shows that passage alongside the result. Numeric experience requirements check an explicitly stated duration in the same passage as the relevant scope. Education checks degree level and the stated field where available.

The score estimates resume coverage and does not predict hiring outcomes. Scanned PDFs without a text layer require a text-based copy. The local rules work best with English and clearly structured JDs. The app does not infer years from employment date ranges, validate credentials, or use a downloadable semantic model.

## Tests

From the project directory, run `python -m unittest discover -s tests -v`. The suite generates PDF and DOCX examples in memory and checks extraction, invalid files, matching, weighted scoring, and the Streamlit workflow.
