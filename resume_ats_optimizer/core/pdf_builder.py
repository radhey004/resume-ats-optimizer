"""Single-column, ATS-friendly one-page PDF generator using ReportLab."""

from __future__ import annotations

import io
from pathlib import Path
from typing import List, Tuple
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from core.schemas import TailoredResume


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    ink = colors.HexColor("#111827")
    muted = colors.HexColor("#374151")
    accent = colors.HexColor("#1E3A5F")

    return {
        "name": ParagraphStyle(
            "ResumeName",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=19,
            textColor=ink,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),
        "contact": ParagraphStyle(
            "ResumeContact",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=12,
            textColor=muted,
            spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "ResumeSection",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=13,
            textColor=accent,
            spaceBefore=7,
            spaceAfter=2,
        ),
        "entry_title": ParagraphStyle(
            "EntryTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.8,
            leading=12.5,
            textColor=ink,
            spaceBefore=4,
            spaceAfter=1,
        ),
        "entry_meta": ParagraphStyle(
            "EntryMeta",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=9.0,
            leading=11.5,
            textColor=muted,
            spaceAfter=2,
        ),
        "body": ParagraphStyle(
            "ResumeBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.4,
            leading=12.2,
            textColor=ink,
            spaceAfter=2,
        ),
        "bullet": ParagraphStyle(
            "ResumeBullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.3,
            leading=12.0,
            leftIndent=12,
            firstLineIndent=-8,
            textColor=ink,
            spaceAfter=1.8,
        ),
    }


def _render_pdf_bytes(resume: TailoredResume) -> bytes:
    """Render a TailoredResume to a clean single-column PDF in memory."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
        title=f"{resume.name} - Tailored Resume",
        author=resume.name,
    )

    styles = _build_styles()
    story = []
    rule_color = colors.HexColor("#CBD5E1")

    def add_section_header(title: str) -> None:
        story.append(Paragraph(escape(title.upper()), styles["section"]))
        story.append(HRFlowable(width="100%", thickness=0.6, color=rule_color, spaceBefore=0, spaceAfter=4))

    # Header: Name & single-line contact bar
    story.append(Paragraph(escape(resume.name), styles["name"]))

    contact_parts: List[str] = []
    if resume.contact.email:
        contact_parts.append(resume.contact.email)
    if resume.contact.phone:
        contact_parts.append(resume.contact.phone)
    if resume.contact.location:
        contact_parts.append(resume.contact.location)
    if resume.contact.github:
        contact_parts.append(resume.contact.github)
    if resume.contact.linkedin:
        contact_parts.append(resume.contact.linkedin)
    if resume.contact.portfolio:
        contact_parts.append(resume.contact.portfolio)

    if contact_parts:
        story.append(Paragraph(escape(" | ".join(contact_parts)), styles["contact"]))

    # Summary
    if resume.summary:
        add_section_header("Summary")
        story.append(Paragraph(escape(resume.summary), styles["body"]))

    # Skills
    if resume.skills:
        add_section_header("Skills")
        story.append(Paragraph(escape(", ".join(resume.skills)), styles["body"]))

    # Experience
    if resume.experience:
        add_section_header("Experience")
        for exp in resume.experience:
            date_range = " - ".join(p for p in [exp.start_date, exp.end_date] if p)
            header_parts = [f"{exp.role} - {exp.organization}" if exp.organization else exp.role]
            if exp.location:
                header_parts.append(exp.location)
            if date_range:
                header_parts.append(date_range)
            story.append(Paragraph(escape(" | ".join(header_parts)), styles["entry_title"]))
            for bullet in exp.bullets:
                story.append(Paragraph(f"- {escape(bullet.bullet_text)}", styles["bullet"]))

    # Projects
    if resume.projects:
        add_section_header("Projects")
        for proj in resume.projects:
            header_parts = [proj.name]
            if proj.tech_stack:
                header_parts.append(f"({', '.join(proj.tech_stack)})")
            if proj.date:
                header_parts.append(proj.date)
            story.append(Paragraph(escape(" ".join(header_parts)), styles["entry_title"]))
            if proj.link:
                story.append(Paragraph(escape(proj.link), styles["entry_meta"]))
            for bullet in proj.bullets:
                story.append(Paragraph(f"- {escape(bullet.bullet_text)}", styles["bullet"]))

    # Education
    if resume.education:
        add_section_header("Education")
        for edu in resume.education:
            degree_line = edu.degree + (f" in {edu.field_of_study}" if edu.field_of_study else "")
            date_range = " - ".join(p for p in [edu.start_date, edu.end_date] if p)
            meta_parts = [edu.institution, degree_line]
            if date_range:
                meta_parts.append(date_range)
            if edu.gpa:
                meta_parts.append(f"GPA: {edu.gpa}")
            story.append(Paragraph(escape(" | ".join(p for p in meta_parts if p)), styles["entry_title"]))
            if edu.coursework:
                story.append(
                    Paragraph(
                        escape("Relevant Coursework: " + ", ".join(edu.coursework)),
                        styles["body"],
                    )
                )

    # Certifications
    if resume.certifications:
        add_section_header("Certifications")
        for cert in resume.certifications:
            story.append(Paragraph(f"- {escape(cert)}", styles["bullet"]))

    story.append(Spacer(1, 2))
    doc.build(story)
    return buffer.getvalue()


def _count_pdf_pages(pdf_bytes: bytes) -> int:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return len(reader.pages)


def _trim_lowest_relevance_bullet(resume: TailoredResume) -> bool:
    """Drop the single lowest-relevance bullet to fit within 1 page. Returns True if trimmed."""
    candidates: List[Tuple[float, str, int, int]] = []

    for e_idx, exp in enumerate(resume.experience):
        if len(exp.bullets) > 1:
            for b_idx, b in enumerate(exp.bullets):
                candidates.append((b.relevance_score, "exp", e_idx, b_idx))

    for p_idx, proj in enumerate(resume.projects):
        if len(proj.bullets) > 1:
            for b_idx, b in enumerate(proj.bullets):
                candidates.append((b.relevance_score, "proj", p_idx, b_idx))

    if not candidates:
        return False

    candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    _, kind, entry_idx, bullet_idx = candidates[0]

    if kind == "exp":
        removed = resume.experience[entry_idx].bullets.pop(bullet_idx)
    else:
        removed = resume.projects[entry_idx].bullets.pop(bullet_idx)

    resume.traceability_log = [
        tb for tb in resume.traceability_log if tb.source_id != removed.source_id
    ]
    return True


def build_one_page_pdf(
    resume: TailoredResume, output_path: Path | str | None = None
) -> Tuple[bytes, TailoredResume]:
    """
    Generate a single-column, selectable-text one-page PDF.
    If the initial render exceeds 1 page, deterministically trims the lowest-relevance
    bullets until it fits cleanly on 1 page.
    """
    working = resume.model_copy(deep=True)
    pdf_bytes = _render_pdf_bytes(working)

    while _count_pdf_pages(pdf_bytes) > 1:
        trimmed = _trim_lowest_relevance_bullet(working)
        if not trimmed:
            # Final fallback: drop certifications if still > 1 page
            if working.certifications:
                working.certifications = []
            else:
                break
        pdf_bytes = _render_pdf_bytes(working)

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(pdf_bytes)

    return pdf_bytes, working
