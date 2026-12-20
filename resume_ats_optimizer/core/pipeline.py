"""End-to-end deterministic resume optimization pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

from core.parser import assign_source_ids, parse_job_description
from core.pdf_builder import build_one_page_pdf
from core.schemas import OptimizationResult, StudentProfile
from core.scorer import score_profile_against_jd
from core.tailor import tailor_resume
from core.verifier import verify_generated_pdf


def run_optimization_pipeline(
    profile: StudentProfile,
    jd_text: str,
    output_pdf_path: Path | str | None = None,
) -> Tuple[OptimizationResult, bytes]:
    """
    Execute the complete deterministic pipeline:
    1. Assign stable source IDs to the student's profile.
    2. Parse the job description into structured requirements.
    3. Compute the deterministic 0-100 match score + gaps.
    4. Tailor the resume strictly from existing profile entries with traceability links.
    5. Build a single-column one-page PDF with selectable text.
    6. Extract text from the PDF and verify name, contact details, sections, and zero gap leakage.
    """
    normalized_profile = assign_source_ids(profile)
    jd_req = parse_job_description(jd_text)
    breakdown, gaps = score_profile_against_jd(normalized_profile, jd_req)
    tailored = tailor_resume(normalized_profile, jd_req, breakdown)
    pdf_bytes, final_tailored = build_one_page_pdf(tailored, output_path=output_pdf_path)
    verification = verify_generated_pdf(pdf_bytes, final_tailored, breakdown)

    result = OptimizationResult(
        jd_requirements=jd_req,
        score_breakdown=breakdown,
        gaps=gaps,
        tailored_resume=final_tailored,
        pdf_verification=verification,
        pdf_path=str(output_pdf_path) if output_pdf_path else None,
    )
    return result, pdf_bytes
