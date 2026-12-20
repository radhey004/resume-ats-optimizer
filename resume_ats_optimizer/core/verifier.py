"""Extract text from generated PDF and verify name, contacts, sections, and zero gap leakage."""

from __future__ import annotations

import io
import re
from typing import Dict, List

from pypdf import PdfReader

from core.schemas import PDFVerificationReport, ScoreBreakdown, TailoredResume
from core.taxonomy import extract_canonical_skills


def verify_generated_pdf(
    pdf_bytes: bytes,
    resume: TailoredResume,
    breakdown: ScoreBreakdown,
) -> PDFVerificationReport:
    """
    Extract text from the generated PDF using pypdf and verify:
    1. Exactly 1 page with selectable text.
    2. Candidate name is present.
    3. Provided contact details (email, phone, github, linkedin, location) are readable.
    4. Rendered section headers are readable as standalone headings and appear in expected order.
    5. Zero missing gap skills leaked into the PDF text.
    """
    reader = PdfReader(io.BytesIO(pdf_bytes))
    page_count = len(reader.pages)
    extracted_text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    lower_text = extracted_text.lower()

    text_selectable = len(extracted_text) > 50
    name_found = resume.name.lower() in lower_text

    # Verify every non-empty contact field appears in the extracted PDF text
    contact_checks: Dict[str, bool] = {}
    contact_fields = {
        "email": resume.contact.email,
        "phone": resume.contact.phone,
        "location": resume.contact.location,
        "github": resume.contact.github,
        "linkedin": resume.contact.linkedin,
        "portfolio": resume.contact.portfolio,
    }
    for field_name, value in contact_fields.items():
        if value:
            contact_checks[field_name] = value.lower() in lower_text

    # Expected section headers in rendering order (matched as standalone heading lines)
    expected_sections: List[str] = []
    if resume.summary:
        expected_sections.append("SUMMARY")
    if resume.skills:
        expected_sections.append("SKILLS")
    if resume.experience:
        expected_sections.append("EXPERIENCE")
    if resume.projects:
        expected_sections.append("PROJECTS")
    if resume.education:
        expected_sections.append("EDUCATION")
    if resume.certifications:
        expected_sections.append("CERTIFICATIONS")

    sections_found: Dict[str, bool] = {}
    positions: List[int] = []
    for sec in expected_sections:
        match = re.search(rf"^\s*{re.escape(sec)}\s*$", extracted_text, flags=re.MULTILINE)
        found = match is not None
        sections_found[sec] = found
        if match is not None:
            positions.append(match.start())

    sections_in_order = (len(positions) == len(expected_sections)) and (positions == sorted(positions))

    # Check zero gap leakage in the final rendered PDF text
    pdf_skills_lower = {s.lower() for s in extract_canonical_skills(extracted_text)}
    missing_skills = breakdown.missing_required_skills + breakdown.missing_preferred_skills
    leaked_gaps = [s for s in missing_skills if s.lower() in pdf_skills_lower]
    no_gaps_leaked = len(leaked_gaps) == 0

    all_passed = (
        page_count == 1
        and text_selectable
        and name_found
        and all(contact_checks.values())
        and all(sections_found.values())
        and sections_in_order
        and no_gaps_leaked
    )

    return PDFVerificationReport(
        page_count=page_count,
        is_single_page=(page_count == 1),
        text_selectable=text_selectable,
        extracted_char_count=len(extracted_text),
        name_found=name_found,
        contact_checks=contact_checks,
        sections_found=sections_found,
        sections_in_order=sections_in_order,
        no_gaps_leaked=no_gaps_leaked,
        leaked_gaps=leaked_gaps,
        all_passed=all_passed,
        extracted_text_preview=extracted_text[:600],
    )
