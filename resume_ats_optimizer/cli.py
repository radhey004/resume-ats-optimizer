"""Command-line entry point for tailoring a resume and verifying the generated PDF."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.parser import parse_profile_file
from core.pipeline import run_optimization_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic Resume Builder & ATS Optimizer (No-LLM)")
    parser.add_argument(
        "--profile",
        type=Path,
        default=Path("data/sample_profile.json"),
        help="Path to student profile (.json, .pdf, or .docx)",
    )
    parser.add_argument(
        "--jd",
        type=Path,
        default=Path("data/sample_jd.txt"),
        help="Path to job description text file",
    )
    parser.add_argument(
        "--output-pdf",
        type=Path,
        default=Path("output/tailored_resume.pdf"),
        help="Destination path for the tailored 1-page PDF",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("output/optimization_report.json"),
        help="Destination path for the full JSON report (score, gaps, traceability, PDF check)",
    )
    args = parser.parse_args()

    profile = parse_profile_file(args.profile.name, args.profile)
    jd_text = args.jd.read_text(encoding="utf-8")

    result, _ = run_optimization_pipeline(profile, jd_text, output_pdf_path=args.output_pdf)

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(result.model_dump(), indent=2),
        encoding="utf-8",
    )

    print(f"\nMatch Score: {result.score_breakdown.total_score:.2f} / 100")
    for comp in result.score_breakdown.components:
        print(f"  - {comp.name}: {comp.score:.2f} / {comp.max_score:.0f} ({comp.details})")

    print("\nMissing Requirements (Gaps — Never Added to Resume):")
    for gap in result.gaps:
        print(f"  - {gap}")

    print("\nBullet Traceability:")
    for tb in result.tailored_resume.traceability_log:
        print(f"  [{tb.source_id}] ({tb.source_section}) -> {tb.bullet_text}")

    v = result.pdf_verification
    print(f"\nPDF Output: {args.output_pdf}")
    print(f"PDF Verification Passed: {v.all_passed} (pages={v.page_count}, name={v.name_found}, sections_in_order={v.sections_in_order}, no_gaps_leaked={v.no_gaps_leaked})")


if __name__ == "__main__":
    main()
