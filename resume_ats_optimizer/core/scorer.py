"""Deterministic, anti-keyword-stuffing ATS match scorer and gap detector."""

from __future__ import annotations

from typing import List, Set, Tuple

from core.schemas import JDRequirements, ScoreBreakdown, ScoreComponent, StudentProfile
from core.taxonomy import (
    extract_canonical_skills,
    extract_education_keywords,
    normalize_skill,
    tokenize_content,
)

# Fixed point weights summing to 100.0
WEIGHT_REQUIRED_SKILLS = 45.0
WEIGHT_PREFERRED_SKILLS = 15.0
WEIGHT_EXPERIENCE_RELEVANCE = 30.0
WEIGHT_EDUCATION_ALIGNMENT = 10.0


def collect_profile_skills(profile: StudentProfile) -> Set[str]:
    """Collect the unique set of canonical skills evidenced anywhere in the profile."""
    skills: Set[str] = set()

    for raw in profile.skills:
        norm = normalize_skill(raw)
        if norm:
            skills.add(norm)
        skills.update(extract_canonical_skills(raw))

    skills.update(extract_canonical_skills(profile.summary))

    for exp in profile.experience:
        skills.update(extract_canonical_skills(exp.role))
        for b in exp.bullets:
            skills.update(extract_canonical_skills(b.text))

    for proj in profile.projects:
        for tech in proj.tech_stack:
            norm = normalize_skill(tech)
            if norm:
                skills.add(norm)
            skills.update(extract_canonical_skills(tech))
        for b in proj.bullets:
            skills.update(extract_canonical_skills(b.text))

    for edu in profile.education:
        for course in edu.coursework:
            skills.update(extract_canonical_skills(course))

    for cert in profile.certifications:
        skills.update(extract_canonical_skills(cert))

    return skills


def collect_profile_bullet_texts(profile: StudentProfile) -> List[str]:
    """Return all experience and project bullet strings (enriched with their entry title/stack)."""
    bullets: List[str] = []
    for exp in profile.experience:
        context = f"{exp.role} {exp.organization}"
        for b in exp.bullets:
            bullets.append(f"{context} {b.text}")
    for proj in profile.projects:
        context = f"{proj.name} {' '.join(proj.tech_stack)}"
        for b in proj.bullets:
            bullets.append(f"{context} {b.text}")
    return bullets


def compute_statement_coverage(jd_statement: str, bullet_token_sets: List[Set[str]]) -> float:
    """
    Compute bounded token-set recall of a JD statement against the best-matching profile bullet.

    Anti-stuffing guarantee:
    - Each bullet is converted to a unique token SET (binary presence), so repeating a keyword
      inside a bullet cannot increase overlap.
    - Max-pooling across bullets means duplicating bullets cannot increase the score.
    - Dividing by |T_jd| (not |T_bullet|) prevents a 1-word stuffed bullet from outscoring a
      substantive multi-word bullet.
    """
    jd_tokens = tokenize_content(jd_statement)
    if not jd_tokens or not bullet_token_sets:
        return 0.0

    best_coverage = 0.0
    for b_tokens in bullet_token_sets:
        overlap = len(jd_tokens & b_tokens)
        coverage = overlap / len(jd_tokens)
        if coverage > best_coverage:
            best_coverage = coverage

    return min(best_coverage, 1.0)


def score_profile_against_jd(
    profile: StudentProfile, jd: JDRequirements
) -> Tuple[ScoreBreakdown, List[str]]:
    """
    Compute a deterministic 0-100 ATS match score, breakdown, and list of missing gaps.
    """
    profile_skills = collect_profile_skills(profile)
    profile_skills_lower = {s.lower() for s in profile_skills}

    # 1. Required Skills Coverage (45 pts) - Binary set membership
    req_skills = jd.required_skills
    matched_req = [s for s in req_skills if s.lower() in profile_skills_lower]
    missing_req = [s for s in req_skills if s.lower() not in profile_skills_lower]

    if req_skills:
        req_score = (len(matched_req) / len(req_skills)) * WEIGHT_REQUIRED_SKILLS
        req_detail = f"Matched {len(matched_req)}/{len(req_skills)} required skills."
    else:
        req_score = WEIGHT_REQUIRED_SKILLS
        req_detail = "No specific required skills detected in JD."

    # 2. Preferred Skills Coverage (15 pts) - Binary set membership
    pref_skills = jd.preferred_skills
    matched_pref = [s for s in pref_skills if s.lower() in profile_skills_lower]
    missing_pref = [s for s in pref_skills if s.lower() not in profile_skills_lower]

    if pref_skills:
        pref_score = (len(matched_pref) / len(pref_skills)) * WEIGHT_PREFERRED_SKILLS
        pref_detail = f"Matched {len(matched_pref)}/{len(pref_skills)} preferred skills."
    else:
        # Redistribute neutral baseline if JD has no preferred skills section
        pref_score = WEIGHT_PREFERRED_SKILLS * (len(matched_req) / len(req_skills)) if req_skills else WEIGHT_PREFERRED_SKILLS
        pref_detail = "No separate preferred skills section in JD; scaled from required coverage."

    # 3. Experience & Project Relevance (30 pts) - Max-pooled binary-set recall per JD statement
    bullet_texts = collect_profile_bullet_texts(profile)
    bullet_token_sets = [tokenize_content(b) for b in bullet_texts]

    if jd.responsibilities and bullet_token_sets:
        coverages = [
            compute_statement_coverage(stmt, bullet_token_sets)
            for stmt in jd.responsibilities
        ]
        # Rescale realistic token recall (0.50+ token overlap on a full sentence is strong)
        # capped at 1.0 per statement so stuffing can never exceed 1.0
        scaled_coverages = [min(c / 0.55, 1.0) for c in coverages]
        avg_rel = sum(scaled_coverages) / len(scaled_coverages)
        exp_score = avg_rel * WEIGHT_EXPERIENCE_RELEVANCE
        exp_detail = (
            f"Evaluated {len(jd.responsibilities)} JD requirements against "
            f"{len(bullet_token_sets)} profile bullets (avg alignment {avg_rel * 100:.1f}%)."
        )
    else:
        exp_score = 0.0
        exp_detail = "No experience/project bullets or JD responsibilities available."

    # 4. Education & Degree Alignment (10 pts)
    edu_text = " ".join(
        f"{e.degree} {e.field_of_study} {' '.join(e.coursework)}"
        for e in profile.education
    )
    profile_edu_kw = extract_education_keywords(edu_text)
    jd_edu_kw = set(jd.education_keywords)

    if jd_edu_kw:
        matched_edu = profile_edu_kw & jd_edu_kw
        edu_ratio = len(matched_edu) / len(jd_edu_kw)
        edu_score = min(edu_ratio, 1.0) * WEIGHT_EDUCATION_ALIGNMENT
        edu_detail = f"Matched {len(matched_edu)}/{len(jd_edu_kw)} education criteria ({', '.join(sorted(matched_edu)) or 'none'})."
    else:
        edu_score = WEIGHT_EDUCATION_ALIGNMENT if profile.education else 0.0
        edu_detail = "Education present in profile (no strict degree filter in JD)."

    total = round(min(req_score + pref_score + exp_score + edu_score, 100.0), 2)

    breakdown = ScoreBreakdown(
        total_score=total,
        components=[
            ScoreComponent(
                name="Required Skills Coverage",
                score=round(req_score, 2),
                max_score=WEIGHT_REQUIRED_SKILLS,
                details=req_detail,
            ),
            ScoreComponent(
                name="Preferred Skills Coverage",
                score=round(pref_score, 2),
                max_score=WEIGHT_PREFERRED_SKILLS,
                details=pref_detail,
            ),
            ScoreComponent(
                name="Experience & Project Relevance",
                score=round(exp_score, 2),
                max_score=WEIGHT_EXPERIENCE_RELEVANCE,
                details=exp_detail,
            ),
            ScoreComponent(
                name="Education Alignment",
                score=round(edu_score, 2),
                max_score=WEIGHT_EDUCATION_ALIGNMENT,
                details=edu_detail,
            ),
        ],
        matched_required_skills=matched_req,
        matched_preferred_skills=matched_pref,
        missing_required_skills=missing_req,
        missing_preferred_skills=missing_pref,
    )

    gaps = [f"[Required] {s}" for s in missing_req] + [f"[Preferred] {s}" for s in missing_pref]
    return breakdown, gaps
