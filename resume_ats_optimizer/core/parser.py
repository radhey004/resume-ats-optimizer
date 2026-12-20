"""Deterministic parsers for student profiles (JSON, PDF, DOCX) and job descriptions."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import List, Tuple, Union

from docx import Document as DocxDocument
from pypdf import PdfReader

from core.schemas import (
    BulletItem,
    ContactInfo,
    EducationEntry,
    ExperienceEntry,
    JDRequirements,
    ProjectEntry,
    StudentProfile,
)
from core.taxonomy import (
    extract_canonical_skills,
    extract_education_keywords,
)

# Common bullet prefixes emitted by pypdf / Word / LaTeX templates
_BULLET_PREFIX_RE = re.compile(r"^(?:[•●○▪▫▸►\-–—*\x7f\u2022\u25cf\u25aa])\s+")

# Date range patterns like "Feb 2026 - Apr 2026", "July 2024 – June 2027", "May 2025 - Present"
_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_DATE_RANGE_RE = re.compile(
    rf"((?:{_MONTH}\s+)?20\d{{2}}\s*[-–—to]+\s*(?:(?:{_MONTH}\s+)?20\d{{2}}|Present|Current))",
    re.IGNORECASE,
)


def assign_source_ids(profile: StudentProfile) -> StudentProfile:
    """Ensure every education, experience, project, and bullet has a stable source_id."""
    profile_copy = profile.model_copy(deep=True)

    for idx, edu in enumerate(profile_copy.education, start=1):
        if not edu.source_id:
            edu.source_id = f"edu_{idx}"

    for idx, exp in enumerate(profile_copy.experience, start=1):
        if not exp.source_id:
            exp.source_id = f"exp_{idx}"
        for b_idx, bullet in enumerate(exp.bullets, start=1):
            if not bullet.source_id:
                bullet.source_id = f"{exp.source_id}_b{b_idx}"

    for idx, proj in enumerate(profile_copy.projects, start=1):
        if not proj.source_id:
            proj.source_id = f"proj_{idx}"
        for b_idx, bullet in enumerate(proj.bullets, start=1):
            if not bullet.source_id:
                bullet.source_id = f"{proj.source_id}_b{b_idx}"

    return profile_copy


def parse_profile_json(raw_json: Union[str, dict]) -> StudentProfile:
    """Parse a JSON string or dict into a validated StudentProfile with source_ids."""
    data = json.loads(raw_json) if isinstance(raw_json, str) else raw_json

    for section in ("experience", "projects"):
        for entry in data.get(section, []):
            normalized_bullets = []
            for b in entry.get("bullets", []):
                if isinstance(b, str):
                    normalized_bullets.append({"text": b})
                else:
                    normalized_bullets.append(b)
            entry["bullets"] = normalized_bullets

    profile = StudentProfile.model_validate(data)
    return assign_source_ids(profile)


def _extract_text_from_pdf(source: Union[bytes, Path, str]) -> str:
    if isinstance(source, bytes):
        reader = PdfReader(io.BytesIO(source))
    else:
        reader = PdfReader(str(source))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _extract_text_from_docx(source: Union[bytes, Path, str]) -> str:
    if isinstance(source, bytes):
        doc = DocxDocument(io.BytesIO(source))
    else:
        doc = DocxDocument(str(source))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _is_bullet_line(line: str) -> bool:
    return bool(_BULLET_PREFIX_RE.match(line))


def _strip_bullet_marker(line: str) -> str:
    return _BULLET_PREFIX_RE.sub("", line).strip()


def _looks_like_entry_header(line: str, is_project: bool) -> bool:
    """Heuristic to decide if a non-bullet line starts a new Experience/Project heading."""
    if not line or _is_bullet_line(line):
        return False
    # Wrapped continuations almost always start with lowercase or punctuation
    if line[0].islower() or line[0] in ",;:)":
        return False
    # Explicit date range strongly indicates an entry heading
    if _DATE_RANGE_RE.search(line):
        return True
    # Project link markers (e.g., "Database AI Agent GitHub | Live Demo")
    if is_project and re.search(r"\b(github|live\s*demo|demo|link|vercel|hugging\s*face)\b|\|", line, re.I):
        return True
    # Sentences ending with a period are usually wrapped bullet continuations, not headings
    if line.endswith("."):
        return False
    # Short, capitalized title-like line (e.g. company/role or project title)
    words = line.split()
    if len(words) <= 10 and len(line) <= 75:
        return True
    return False


def _split_date_range(text: str) -> Tuple[str, str, str]:
    """Extract (cleaned_text, start_date, end_date) from a header line if a date range is present."""
    match = _DATE_RANGE_RE.search(text)
    if not match:
        return text.strip(" |-–—"), "", ""
    date_str = match.group(1).strip()
    cleaned = (text[: match.start()] + " " + text[match.end() :]).strip(" |-–—")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    parts = re.split(r"\s*[-–—]\s*|\s+to\s+", date_str, maxsplit=1, flags=re.I)
    start_date = parts[0].strip() if parts else ""
    end_date = parts[1].strip() if len(parts) > 1 else ""
    return cleaned, start_date, end_date


def _merge_wrapped_lines(sec_lines: List[str], is_project: bool) -> List[Tuple[str, str]]:
    """
    Merge multi-line wrapped PDF bullets back into single logical lines.
    Returns a list of (kind, text) where kind is 'bullet' or 'header'.
    """
    items: List[Tuple[str, str]] = []
    for raw in sec_lines:
        line = re.sub(r"\s+", " ", raw.strip())
        if not line:
            continue

        if _is_bullet_line(line):
            items.append(("bullet", _strip_bullet_marker(line)))
            continue

        # Decide whether this non-bullet line is a wrapped continuation of the previous bullet
        if items and items[-1][0] == "bullet":
            prev_text = items[-1][1]
            prev_incomplete = prev_text[-1] not in ".!?"
            starts_continuation = line[0].islower() or line[0] in ",;:)"
            if starts_continuation or (prev_incomplete and not _looks_like_entry_header(line, is_project)):
                items[-1] = ("bullet", f"{prev_text} {line}")
                continue
            if not _looks_like_entry_header(line, is_project):
                items[-1] = ("bullet", f"{prev_text} {line}")
                continue

        items.append(("header", line))

    return items


def _group_entries(sec_lines: List[str], is_project: bool):
    """Group logical header + bullet lines into ExperienceEntry or ProjectEntry objects."""
    logical_items = _merge_wrapped_lines(sec_lines, is_project=is_project)
    entries = []
    header_lines: List[str] = []
    current_bullets: List[BulletItem] = []

    def flush():
        nonlocal header_lines, current_bullets
        if not header_lines and not current_bullets:
            return

        if is_project:
            primary = header_lines[0] if header_lines else "Project"
            extra = " ".join(header_lines[1:]) if len(header_lines) > 1 else ""
            cleaned_title, start_d, end_d = _split_date_range(primary)
            date_val = " - ".join(p for p in [start_d, end_d] if p)

            # Separate trailing "GitHub | Live Demo" from project name if present
            link_val = ""
            link_match = re.search(r"\b(GitHub(?:\s*\|\s*Live\s*Demo)?|Live\s*Demo)\s*$", cleaned_title, re.I)
            if link_match:
                link_val = link_match.group(1).strip()
                cleaned_title = cleaned_title[: link_match.start()].strip(" |-–—")

            all_text = f"{cleaned_title} {extra} " + " ".join(b.text for b in current_bullets)
            entries.append(
                ProjectEntry(
                    name=cleaned_title or primary,
                    tech_stack=sorted(extract_canonical_skills(all_text)),
                    link=link_val,
                    date=date_val,
                    bullets=current_bullets,
                )
            )
        else:
            primary = header_lines[0] if header_lines else "Experience"
            secondary = header_lines[1] if len(header_lines) > 1 else ""
            cleaned_primary, start_d, end_d = _split_date_range(primary)
            if not start_d and secondary:
                secondary, start_d, end_d = _split_date_range(secondary)

            if secondary:
                role = cleaned_primary
                org = secondary
            else:
                parts = [p.strip() for p in re.split(r"\s[-–—|@]\s", cleaned_primary, maxsplit=1)]
                role = parts[0]
                org = parts[1] if len(parts) > 1 else ""

            entries.append(
                ExperienceEntry(
                    role=role,
                    organization=org,
                    start_date=start_d,
                    end_date=end_d,
                    bullets=current_bullets,
                )
            )

        header_lines = []
        current_bullets = []

    for kind, text in logical_items:
        if kind == "bullet":
            current_bullets.append(BulletItem(text=text))
        else:
            if current_bullets:
                flush()
            # Keep up to 2 header lines per entry (e.g., Role+Date on line 1, Org on line 2)
            if len(header_lines) < 2:
                header_lines.append(text)
            else:
                current_bullets.append(BulletItem(text=text))

    flush()
    return entries


def parse_profile_from_text(raw_text: str) -> StudentProfile:
    """Deterministically parse a plain-text resume (extracted from PDF or DOCX)."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Uploaded file contains no readable text.")

    name = lines[0]
    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw_text)
    phone_match = re.search(r"(\+?\d[\d\s\-()]{8,}\d)", raw_text)
    linkedin_match = re.search(r"(https?://)?(www\.)?linkedin\.com/in/[\w-]+", raw_text, re.I)
    github_match = re.search(r"(https?://)?(www\.)?github\.com/[\w-]+", raw_text, re.I)

    contact = ContactInfo(
        email=email_match.group(0) if email_match else "",
        phone=phone_match.group(0).strip() if phone_match else "",
        linkedin=linkedin_match.group(0) if linkedin_match else "",
        github=github_match.group(0) if github_match else "",
    )

    section_headers = {
        "summary": {"summary", "objective", "profile", "about", "professional summary"},
        "education": {"education", "academics", "academic background"},
        "experience": {"experience", "work experience", "internships", "employment", "professional experience"},
        "projects": {"projects", "academic projects", "personal projects", "key projects", "selected projects"},
        "skills": {"skills", "technical skills", "technologies", "core competencies", "skills & tools"},
        "certifications": {"certifications", "certificates", "awards", "achievements", "honors"},
    }

    buckets: dict[str, List[str]] = {k: [] for k in section_headers}
    current_section: str | None = None

    for line in lines[1:]:
        normalized_header = re.sub(r"[^a-z\s&]", "", line.lower()).strip()
        matched_section = None
        if len(line) <= 45 and not _is_bullet_line(line):
            for sec, aliases in section_headers.items():
                if normalized_header in aliases:
                    matched_section = sec
                    break
        if matched_section:
            current_section = matched_section
            continue
        if current_section:
            buckets[current_section].append(line)

    # Parse skills: join wrapped skill lines before splitting on commas/pipes/semicolons
    skills_joined = ""
    for line in buckets["skills"]:
        cleaned = re.sub(r"^[A-Za-z\s&/]+:\s*", "", line).strip()
        if not cleaned:
            continue
        if skills_joined and not skills_joined.endswith((",", "|", ";")):
            skills_joined += ", " + cleaned
        else:
            skills_joined += (" " if skills_joined else "") + cleaned

    skills_list: List[str] = []
    for item in re.split(r"[,|•;]", skills_joined):
        item = item.strip(" -•")
        if item and len(item) <= 45:
            skills_list.append(item)
    if not skills_list:
        skills_list = sorted(extract_canonical_skills(raw_text))

    # Parse education cleanly
    education: List[EducationEntry] = []
    if buckets["education"]:
        edu_joined = " | ".join(buckets["education"])
        cleaned_edu, edu_start, edu_end = _split_date_range(edu_joined)
        gpa_match = re.search(r"(?:CGPA|GPA)\s*[:\-]?\s*([0-9.]+(?:\s*/\s*[0-9.]+)?)", cleaned_edu, re.I)
        gpa_val = gpa_match.group(1).strip() if gpa_match else ""
        if gpa_match:
            cleaned_edu = (cleaned_edu[: gpa_match.start()] + " " + cleaned_edu[gpa_match.end() :]).strip(" |-–—")

        edu_parts = [p.strip() for p in re.split(r"\s*\|\s*", cleaned_edu) if p.strip()]
        # Heuristic: identify institution (contains University/Institute/College/School) vs degree
        inst_idx = next(
            (i for i, p in enumerate(edu_parts) if re.search(r"\b(university|institute|college|school|academy)\b", p, re.I)),
            0,
        )
        institution = edu_parts[inst_idx] if edu_parts else buckets["education"][0]
        remaining = [p for i, p in enumerate(edu_parts) if i != inst_idx]
        degree = " | ".join(remaining) if remaining else ""
        education.append(
            EducationEntry(
                institution=institution,
                degree=degree,
                start_date=edu_start,
                end_date=edu_end,
                gpa=gpa_val,
            )
        )

    experience = _group_entries(buckets["experience"], is_project=False)
    projects = _group_entries(buckets["projects"], is_project=True)

    profile = StudentProfile(
        name=name,
        contact=contact,
        summary=" ".join(buckets["summary"]),
        skills=skills_list,
        education=education,
        experience=experience,
        projects=projects,
        certifications=buckets["certifications"],
    )
    return assign_source_ids(profile)


def parse_profile_file(filename: str, content: Union[bytes, Path, str]) -> StudentProfile:
    """Route JSON, PDF, or DOCX profile uploads to the appropriate parser."""
    ext = Path(filename).suffix.lower()
    if ext == ".json":
        text = content.decode("utf-8") if isinstance(content, bytes) else Path(content).read_text(encoding="utf-8")
        return parse_profile_json(text)
    if ext == ".pdf":
        return parse_profile_from_text(_extract_text_from_pdf(content))
    if ext == ".docx":
        return parse_profile_from_text(_extract_text_from_docx(content))
    raise ValueError(f"Unsupported profile format '{ext}'. Please upload JSON, PDF, or DOCX.")


def parse_job_description(jd_text: str) -> JDRequirements:
    """Deterministically parse a job description into required/preferred skills and responsibilities."""
    lines = [line.strip() for line in jd_text.splitlines() if line.strip()]
    title = lines[0][:80] if lines else "Target Role"
    title = re.sub(r"^(job\s*title|role|position)\s*:\s*", "", title, flags=re.I).strip()

    preferred_header_re = re.compile(
        r"(nice\s*to\s*have|preferred|bonus|good\s*to\s*have|plus|optional)", re.I
    )
    required_header_re = re.compile(
        r"(requirements|required|qualifications|must\s*have|what\s*you\s*bring|skills)", re.I
    )
    resp_header_re = re.compile(
        r"(responsibilities|what\s*you['’]?ll\s*do|about\s*the\s*role|your\s*impact|duties)", re.I
    )

    mode = "general"
    required_lines: List[str] = []
    preferred_lines: List[str] = []
    resp_lines: List[str] = []

    for line in lines[1:]:
        clean_line = re.sub(r"^[•\-*▪–\d.)]+\s*", "", line).strip()
        is_heading = len(line) <= 55 and not line.endswith(".")

        if is_heading and preferred_header_re.search(line):
            mode = "preferred"
            continue
        if is_heading and required_header_re.search(line):
            mode = "required"
            continue
        if is_heading and resp_header_re.search(line):
            mode = "responsibilities"
            continue

        if preferred_header_re.search(clean_line) and mode != "preferred":
            preferred_lines.append(clean_line)
            continue

        if mode == "preferred":
            preferred_lines.append(clean_line)
        elif mode == "responsibilities":
            resp_lines.append(clean_line)
            required_lines.append(clean_line)
        else:
            required_lines.append(clean_line)

    req_skills = extract_canonical_skills("\n".join(required_lines))
    pref_skills = extract_canonical_skills("\n".join(preferred_lines))

    if not req_skills and not pref_skills:
        req_skills = extract_canonical_skills(jd_text)

    pref_skills = pref_skills - req_skills

    candidate_statements = resp_lines if resp_lines else required_lines
    responsibilities: List[str] = []
    seen_stmt = set()
    for stmt in candidate_statements:
        if len(stmt.split()) >= 4:
            key = stmt.lower()
            if key not in seen_stmt:
                seen_stmt.add(key)
                responsibilities.append(stmt)

    edu_keywords = sorted(extract_education_keywords(jd_text))

    return JDRequirements(
        title=title,
        required_skills=sorted(req_skills),
        preferred_skills=sorted(pref_skills),
        responsibilities=responsibilities,
        education_keywords=edu_keywords,
        raw_text=jd_text,
    )
