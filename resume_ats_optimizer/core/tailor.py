"""Deterministic resume tailoring with strict source traceability and zero fabrication."""

from __future__ import annotations

import re
from typing import List, Set, Tuple

from core.schemas import (
    JDRequirements,
    ScoreBreakdown,
    StudentProfile,
    TailoredExperience,
    TailoredProject,
    TailoredResume,
    TraceableBullet,
)
from core.taxonomy import extract_canonical_skills, normalize_skill, tokenize_content

# Conservative filler prefixes that can be stripped safely without altering facts
_FILLER_PREFIX_RE = re.compile(
    r"^(was\s+responsible\s+for|responsible\s+for|helped\s+with|worked\s+on\s+the\s+task\s+of)\s+",
    re.IGNORECASE,
)


def _clean_bullet_conservatively(raw_text: str) -> str:
    """
    Improve bullet clarity conservatively without adding any new skills, claims, or metrics.
    Only normalizes whitespace, trims weak passive lead-ins, and ensures crisp capitalization/punctuation.
    """
    text = re.sub(r"\s+", " ", raw_text.strip())
    text = _FILLER_PREFIX_RE.sub("", text).strip()
    if text:
        text = text[0].upper() + text[1:]
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _score_bullet(
    bullet_text: str,
    context_text: str,
    jd_tokens: Set[str],
    jd_skills: Set[str],
) -> Tuple[float, List[str]]:
    """Score a single profile bullet's relevance to the JD using binary token/skill overlap."""
    combined = f"{context_text} {bullet_text}"
    b_tokens = tokenize_content(combined)
    b_skills = extract_canonical_skills(combined)

    matched_skills = sorted(b_skills & jd_skills)
    matched_tokens = sorted(b_tokens & jd_tokens)

    # Skill overlap is weighted higher than generic token overlap; both use unique sets
    skill_part = (len(matched_skills) / max(len(jd_skills), 1)) * 0.65
    token_part = (len(matched_tokens) / max(len(jd_tokens), 1)) * 0.35
    score = round(min(skill_part + token_part, 1.0), 4)

    # Show canonical matched skills first, then top content tokens
    matched_keywords = matched_skills + [t for t in matched_tokens if t not in {s.lower() for s in matched_skills}][:5]
    return score, matched_keywords


def _order_profile_skills(profile_skills: List[str], jd: JDRequirements) -> List[str]:
    """
    Order ONLY the student's existing skills so JD-matched skills appear first.
    Never introduces any skill that is not already in profile.skills.
    """
    req_set = {s.lower() for s in jd.required_skills}
    pref_set = {s.lower() for s in jd.preferred_skills}

    seen = set()
    tier_req: List[str] = []
    tier_pref: List[str] = []
    tier_other: List[str] = []

    for skill in profile_skills:
        cleaned = skill.strip()
        if not cleaned:
            continue
        norm = normalize_skill(cleaned)
        dedup_key = norm.lower()
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        if dedup_key in req_set:
            tier_req.append(cleaned)
        elif dedup_key in pref_set:
            tier_pref.append(cleaned)
        else:
            tier_other.append(cleaned)

    return tier_req + tier_pref + tier_other


def tailor_resume(
    profile: StudentProfile,
    jd: JDRequirements,
    breakdown: ScoreBreakdown,
    max_bullets_per_entry: int = 3,
    max_projects: int = 3,
    max_experiences: int = 3,
) -> TailoredResume:
    """
    Build a tailored one-page-ready resume strictly from the student's profile.
    Every output bullet is traceable to a profile source_id, and gap skills are never added.
    """
    jd_tokens = tokenize_content(jd.raw_text)
    jd_skills = set(jd.required_skills) | set(jd.preferred_skills)
    forbidden_gaps = {s.lower() for s in (breakdown.missing_required_skills + breakdown.missing_preferred_skills)}

    valid_source_ids: Set[str] = set()
    for exp in profile.experience:
        valid_source_ids.add(exp.source_id)
        for b in exp.bullets:
            valid_source_ids.add(b.source_id)
    for proj in profile.projects:
        valid_source_ids.add(proj.source_id)
        for b in proj.bullets:
            valid_source_ids.add(b.source_id)

    # 1. Rank experiences and their bullets
    scored_experiences: List[Tuple[float, TailoredExperience]] = []
    for exp in profile.experience:
        context = f"{exp.role} {exp.organization}"
        scored_bullets: List[TraceableBullet] = []
        for b in exp.bullets:
            rel, matched_kw = _score_bullet(b.text, context, jd_tokens, jd_skills)
            cleaned = _clean_bullet_conservatively(b.text)
            scored_bullets.append(
                TraceableBullet(
                    bullet_text=cleaned,
                    source_id=b.source_id,
                    source_section="experience",
                    source_title=f"{exp.role} at {exp.organization}",
                    source_text=b.text,
                    relevance_score=rel,
                    matched_keywords=matched_kw,
                )
            )
        # Sort deterministically by (-relevance_score, source_id)
        scored_bullets.sort(key=lambda item: (-item.relevance_score, item.source_id))
        top_bullets = scored_bullets[:max_bullets_per_entry]
        entry_score = max((b.relevance_score for b in top_bullets), default=0.0)
        scored_experiences.append(
            (
                entry_score,
                TailoredExperience(
                    source_id=exp.source_id,
                    role=exp.role,
                    organization=exp.organization,
                    location=exp.location,
                    start_date=exp.start_date,
                    end_date=exp.end_date,
                    bullets=top_bullets,
                ),
            )
        )

    scored_experiences.sort(key=lambda pair: (-pair[0], pair[1].source_id))
    tailored_experiences = [pair[1] for pair in scored_experiences[:max_experiences]]

    # 2. Rank projects and their bullets
    scored_projects: List[Tuple[float, TailoredProject]] = []
    for proj in profile.projects:
        context = f"{proj.name} {' '.join(proj.tech_stack)}"
        scored_bullets = []
        for b in proj.bullets:
            rel, matched_kw = _score_bullet(b.text, context, jd_tokens, jd_skills)
            cleaned = _clean_bullet_conservatively(b.text)
            scored_bullets.append(
                TraceableBullet(
                    bullet_text=cleaned,
                    source_id=b.source_id,
                    source_section="projects",
                    source_title=proj.name,
                    source_text=b.text,
                    relevance_score=rel,
                    matched_keywords=matched_kw,
                )
            )
        scored_bullets.sort(key=lambda item: (-item.relevance_score, item.source_id))
        top_bullets = scored_bullets[:max_bullets_per_entry]
        entry_score = max((b.relevance_score for b in top_bullets), default=0.0)
        scored_projects.append(
            (
                entry_score,
                TailoredProject(
                    source_id=proj.source_id,
                    name=proj.name,
                    tech_stack=proj.tech_stack,
                    link=proj.link,
                    date=proj.date,
                    bullets=top_bullets,
                ),
            )
        )

    scored_projects.sort(key=lambda pair: (-pair[0], pair[1].source_id))
    tailored_projects = [pair[1] for pair in scored_projects[:max_projects]]

    # 3. Order existing skills (never adding gap skills)
    ordered_skills = _order_profile_skills(profile.skills, jd)

    # 4. Build full traceability log & assert invariants
    traceability_log: List[TraceableBullet] = []
    for exp in tailored_experiences:
        traceability_log.extend(exp.bullets)
    for proj in tailored_projects:
        traceability_log.extend(proj.bullets)

    for tb in traceability_log:
        if tb.source_id not in valid_source_ids:
            raise RuntimeError(f"Traceability violation: unknown source_id '{tb.source_id}'")
        bullet_skills = {s.lower() for s in extract_canonical_skills(tb.bullet_text)}
        leaked = bullet_skills & forbidden_gaps
        if leaked:
            raise RuntimeError(f"Gap leakage violation in bullet '{tb.source_id}': {sorted(leaked)}")

    return TailoredResume(
        name=profile.name,
        contact=profile.contact,
        summary=profile.summary.strip(),
        skills=ordered_skills,
        education=profile.education,
        experience=tailored_experiences,
        projects=tailored_projects,
        certifications=profile.certifications,
        traceability_log=traceability_log,
    )
