"""Streamlit entry point for local resume and job description matching."""

from hashlib import sha256

import pandas as pd
import streamlit as st

from modules.matching_engine import match_resume
from modules.resume_parser import ResumeError, extract_resume
from modules.scoring import WEIGHTS, calculate_score

st.set_page_config(page_title="Resume Match", layout="centered")

st.markdown(
    """
    <style>
      .block-container { max-width: 58rem; padding-top: 3.1rem; padding-bottom: 4rem; }
      [data-testid="stHeading"] h1 { letter-spacing: -.045em; }
      [data-testid="stMetricValue"] { color: #165B50; font-weight: 700; }
      @media (max-width: 640px) { .block-container { padding-top: 1.6rem; } }
    </style>
    """,
    unsafe_allow_html=True,
)


def clear_analysis():
    st.session_state.pop("analysis", None)


def show_results(analysis):
    score = calculate_score(analysis.matches)
    if score.overall is None:
        st.warning("No assessable requirements were found. Paste the full job description and try again.")
        return

    st.header("Match results")
    st.metric("Resume Match", f"{score.overall:.1f}%")
    st.caption("Estimated compatibility based on the evidence in your resume. This score does not predict hiring outcomes.")

    with st.container(border=True):
        st.subheader("Category breakdown")
        for name, category in score.categories.items():
            if category.percent is None:
                st.caption(f"{name} · No requirement identified")
            else:
                st.progress(
                    category.percent / 100,
                    text=f"{name} · {category.percent:.1f}% · {category.effective_weight:.1f}% of overall score",
                )
        with st.expander("How scoring works"):
            st.write(
                "Base weights are applied to categories with identified requirements and scaled to total 100%. "
                "Within each category, a match earns full credit, a partial match earns half credit, "
                "and a missing requirement earns zero. Preferred requirements count half as much as required ones. "
                "The keyword summary is informational."
            )
            st.write("Base weights · " + " · ".join(f"{name} {weight}%" for name, weight in WEIGHTS.items()))

    st.subheader("Matching analysis")
    for status, heading, empty in (
        ("Matched", "Strongly covered", "No requirements had enough evidence for a full match."),
        ("Partial", "Partially matched", "No partial matches were identified."),
        ("Missing", "Missing evidence", "Every identified requirement has some supporting evidence."),
    ):
        entries = [match for match in analysis.matches if match.status == status]
        entries.sort(key=lambda match: match.requirement.preferred)
        with st.expander(f"{heading} ({len(entries)})", expanded=bool(entries)):
            if not entries:
                st.caption(empty)
                continue
            rows = pd.DataFrame(
                {
                    "Requirement": entry.requirement.label,
                    "Category": entry.requirement.category,
                    "Priority": "Preferred" if entry.requirement.preferred else "Required",
                    "Match method": entry.method,
                    "Resume evidence": entry.evidence,
                    "Assessment": entry.detail,
                }
                for entry in entries
            )
            st.dataframe(rows, hide_index=True, width="stretch")
            for entry in entries:
                if entry.evidence:
                    st.text(f"{entry.requirement.label} · {entry.method}\n{entry.evidence}")
                if entry.detail:
                    st.caption(entry.detail)

    with st.expander("Keywords"):
        st.markdown("**Found in the resume**")
        st.text(", ".join(analysis.matched_keywords) or "None identified.")
        st.markdown("**Missing from the resume**")
        st.text(", ".join(analysis.missing_keywords) or "None identified.")


st.title("Resume Match")
st.write("Compare your resume with a job description and see the evidence behind your match score.")

with st.container(border=True):
    st.subheader("Upload resume")
    upload = st.file_uploader("Resume file", type=["pdf", "docx"], label_visibility="collapsed")
    st.caption("PDF or DOCX, up to 10 MB. Your resume is processed locally in memory.")
    data = upload.getvalue() if upload else b""
    upload_id = (upload.name, sha256(data).digest()) if upload else None
    if upload_id != st.session_state.get("upload_id"):
        clear_analysis()
        st.session_state["upload_id"] = upload_id
        st.session_state["resume_text"] = ""
        st.session_state["resume_error"] = ""
        if upload:
            try:
                st.session_state["resume_text"] = extract_resume(upload.name, data)
            except ResumeError as error:
                st.session_state["resume_error"] = str(error)

    resume = st.session_state.get("resume_text", "")
    if error := st.session_state.get("resume_error"):
        st.error(error)
    if resume:
        with st.expander("Preview extracted resume"):
            st.text(resume)

with st.container(border=True):
    st.subheader("Job description")
    jd = st.text_area(
        "Job description text", height=230, max_chars=50_000,
        placeholder="Paste the full job description here, including requirements and responsibilities.",
        label_visibility="collapsed", key="jd", on_change=clear_analysis,
    ).strip()

if not jd:
    st.caption("Enter a job description to enable analysis.")

if st.button("Analyze Resume Match", type="primary", width="stretch", disabled=not (resume and jd)):
    with st.spinner("Comparing requirements with your resume…"):
        st.session_state["analysis"] = match_resume(resume, jd)

if "analysis" in st.session_state:
    st.button("Clear analysis", on_click=clear_analysis)
    show_results(st.session_state["analysis"])
