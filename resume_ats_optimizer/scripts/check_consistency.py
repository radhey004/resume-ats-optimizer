"""
Automated consistency, anti-stuffing, traceability, gap-leakage, and PDF parse verification script.

Checks required by Task 2:
1. Run the same profile and JD 10 times -> scores must stay within 3 points.
2. Repeat a keyword many times -> must NOT raise the score.
3. Verify zero gap skills leak into the tailored resume or generated PDF.
4. Verify every bullet in the tailored resume maps to a valid source_id in the profile.
5. Extract text from the generated PDF and verify name, contact details, sections, and 1-page layout.
"""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.parser import parse_profile_file
from core.pipeline import run_optimization_pipeline
from core.schemas import BulletItem


def main() -> None:
    profile_path = ROOT_DIR / "data" / "sample_profile.json"
    jd_path = ROOT_DIR / "data" / "sample_jd.txt"
    out_pdf = ROOT_DIR / "output" / "consistency_check_resume.pdf"

    base_profile = parse_profile_file(profile_path.name, profile_path)
    jd_text = jd_path.read_text(encoding="utf-8")

    # ------------------------------------------------------------------
    # CHECK 1: 10 repeated runs (no caching) must be within 3 points
    # ------------------------------------------------------------------
    print("=" * 72)
    print("CHECK 1: 10-RUN SCORE CONSISTENCY (MAX SPREAD <= 3.0 POINTS)")
    print("=" * 72)
    print(f"{'Run':<6} {'Total':>8} {'Req(45)':>10} {'Pref(15)':>10} {'Exp(30)':>10} {'Edu(10)':>10}")
    print("-" * 72)

    scores = []
    last_result = None
    for run_idx in range(1, 11):
        # Fresh parse each run so nothing is cached in memory
        fresh_profile = parse_profile_file(profile_path.name, profile_path)
        result, _ = run_optimization_pipeline(
            fresh_profile, jd_text, output_pdf_path=out_pdf if run_idx == 1 else None
        )
        sb = result.score_breakdown
        comps = {c.name: c.score for c in sb.components}
        scores.append(sb.total_score)
        last_result = result
        print(
            f"{run_idx:<6} {sb.total_score:>8.2f} "
            f"{comps['Required Skills Coverage']:>10.2f} "
            f"{comps['Preferred Skills Coverage']:>10.2f} "
            f"{comps['Experience & Project Relevance']:>10.2f} "
            f"{comps['Education Alignment']:>10.2f}"
        )

    min_s, max_s, mean_s = min(scores), max(scores), statistics.mean(scores)
    spread = round(max_s - min_s, 4)
    print("-" * 72)
    print(f"Summary -> Mean: {mean_s:.2f} | Lowest: {min_s:.2f} | Highest: {max_s:.2f} | Spread: {spread:.2f}")
    assert spread <= 3.0, f"Consistency check failed: spread {spread} > 3.0"
    print("RESULT: PASS (spread <= 3.0 points)\n")

    # ------------------------------------------------------------------
    # CHECK 2: Keyword stuffing must NOT raise the score
    # ------------------------------------------------------------------
    print("=" * 72)
    print("CHECK 2: ANTI-KEYWORD-STUFFING CHECK")
    print("=" * 72)

    baseline_score = scores[0]

    # Scenario A: Repeat a matched skill 50 times in skills list & summary
    stuffed_a = base_profile.model_copy(deep=True)
    stuffed_a.skills.extend(["Python"] * 50)
    stuffed_a.summary += " " + " ".join(["Python FastAPI PyTorch"] * 30)
    res_a, _ = run_optimization_pipeline(stuffed_a, jd_text)

    # Scenario B: Add a keyword-stuffed bullet repeating "Python" 100 times
    stuffed_b = base_profile.model_copy(deep=True)
    stuffed_b.projects[0].bullets.append(BulletItem(text=" ".join(["Python"] * 100)))
    res_b, _ = run_optimization_pipeline(stuffed_b, jd_text)

    # Scenario C: Duplicate an entire high-scoring experience entry 5 times
    stuffed_c = base_profile.model_copy(deep=True)
    for _ in range(5):
        stuffed_c.experience.append(base_profile.experience[0].model_copy(deep=True))
    res_c, _ = run_optimization_pipeline(stuffed_c, jd_text)

    print(f"Baseline score                          : {baseline_score:.2f}")
    print(f"Stuffed A (50x skills + 30x summary)    : {res_a.score_breakdown.total_score:.2f} (delta={res_a.score_breakdown.total_score - baseline_score:+.2f})")
    print(f"Stuffed B (100x 'Python' bullet)        : {res_b.score_breakdown.total_score:.2f} (delta={res_b.score_breakdown.total_score - baseline_score:+.2f})")
    print(f"Stuffed C (5x duplicated experience)    : {res_c.score_breakdown.total_score:.2f} (delta={res_c.score_breakdown.total_score - baseline_score:+.2f})")

    assert res_a.score_breakdown.total_score <= baseline_score, "Keyword stuffing A raised score!"
    assert res_b.score_breakdown.total_score <= baseline_score, "Keyword stuffing B raised score!"
    assert res_c.score_breakdown.total_score <= baseline_score, "Duplicate experience C raised score!"
    print("RESULT: PASS (keyword stuffing did not raise the score)\n")

    # ------------------------------------------------------------------
    # CHECK 3: Traceability, Gaps, and PDF Parse Verification
    # ------------------------------------------------------------------
    print("=" * 72)
    print("CHECK 3: TRACEABILITY, GAP ISOLATION & PDF PARSE VERIFICATION")
    print("=" * 72)
    assert last_result is not None
    v = last_result.pdf_verification
    assert v is not None

    valid_ids = {b.source_id for e in base_profile.experience for b in e.bullets} | {
        b.source_id for p in base_profile.projects for b in p.bullets
    }
    traced_ids = [tb.source_id for tb in last_result.tailored_resume.traceability_log]
    assert len(traced_ids) > 0, "No bullets in tailored resume!"
    assert all(sid in valid_ids for sid in traced_ids), "Found untraceable bullet!"

    print(f"Bullets traced to profile : {len(traced_ids)} / {len(traced_ids)} (100%)")
    print(f"Detected gaps (not added) : {', '.join(last_result.gaps)}")
    print(f"PDF page count            : {v.page_count} (single_page={v.is_single_page})")
    print(f"PDF selectable text chars : {v.extracted_char_count}")
    print(f"Name extracted cleanly    : {v.name_found}")
    print(f"Contacts extracted        : {v.contact_checks}")
    print(f"Sections in order         : {v.sections_in_order} ({v.sections_found})")
    print(f"Zero gap leakage in PDF   : {v.no_gaps_leaked}")
    assert v.all_passed, f"PDF verification failed: {v.model_dump()}"
    print("RESULT: PASS (all traceability, gap, and PDF parse checks passed)\n")
    print("ALL CHECKS PASSED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
