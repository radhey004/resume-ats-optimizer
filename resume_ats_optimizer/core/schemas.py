"""Pydantic data models for profiles, job descriptions, scoring, and traceability."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ContactInfo(BaseModel):
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""


class EducationEntry(BaseModel):
    source_id: str = ""
    institution: str
    degree: str
    field_of_study: str = ""
    start_date: str = ""
    end_date: str = ""
    gpa: str = ""
    coursework: List[str] = Field(default_factory=list)


class BulletItem(BaseModel):
    source_id: str = ""
    text: str


class ExperienceEntry(BaseModel):
    source_id: str = ""
    role: str
    organization: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: List[BulletItem] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    source_id: str = ""
    name: str
    tech_stack: List[str] = Field(default_factory=list)
    link: str = ""
    date: str = ""
    bullets: List[BulletItem] = Field(default_factory=list)


class StudentProfile(BaseModel):
    name: str
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""
    skills: List[str] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    projects: List[ProjectEntry] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)


class JDRequirements(BaseModel):
    title: str = "Target Role"
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    responsibilities: List[str] = Field(default_factory=list)
    education_keywords: List[str] = Field(default_factory=list)
    raw_text: str = ""


class ScoreComponent(BaseModel):
    name: str
    score: float
    max_score: float
    details: str


class ScoreBreakdown(BaseModel):
    total_score: float
    components: List[ScoreComponent]
    matched_required_skills: List[str] = Field(default_factory=list)
    matched_preferred_skills: List[str] = Field(default_factory=list)
    missing_required_skills: List[str] = Field(default_factory=list)
    missing_preferred_skills: List[str] = Field(default_factory=list)


class TraceableBullet(BaseModel):
    bullet_text: str
    source_id: str
    source_section: str
    source_title: str
    source_text: str
    relevance_score: float
    matched_keywords: List[str] = Field(default_factory=list)


class TailoredExperience(BaseModel):
    source_id: str
    role: str
    organization: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: List[TraceableBullet] = Field(default_factory=list)


class TailoredProject(BaseModel):
    source_id: str
    name: str
    tech_stack: List[str] = Field(default_factory=list)
    link: str = ""
    date: str = ""
    bullets: List[TraceableBullet] = Field(default_factory=list)


class TailoredResume(BaseModel):
    name: str
    contact: ContactInfo
    summary: str = ""
    skills: List[str] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    experience: List[TailoredExperience] = Field(default_factory=list)
    projects: List[TailoredProject] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    traceability_log: List[TraceableBullet] = Field(default_factory=list)


class PDFVerificationReport(BaseModel):
    page_count: int
    is_single_page: bool
    text_selectable: bool
    extracted_char_count: int
    name_found: bool
    contact_checks: Dict[str, bool]
    sections_found: Dict[str, bool]
    sections_in_order: bool
    no_gaps_leaked: bool
    leaked_gaps: List[str] = Field(default_factory=list)
    all_passed: bool
    extracted_text_preview: str = ""


class OptimizationResult(BaseModel):
    jd_requirements: JDRequirements
    score_breakdown: ScoreBreakdown
    gaps: List[str]
    tailored_resume: TailoredResume
    pdf_verification: Optional[PDFVerificationReport] = None
    pdf_path: Optional[str] = None
