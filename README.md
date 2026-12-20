# Resume Builder & ATS Optimizer (Task 2 — Deterministic / No-LLM)

A **Deterministic, zero-hallucination** Python backend and web app that tailors a student's resume to a target job description without inventing skills. It computes a transparent 0–100 ATS match score, isolates missing requirements as gaps, traces every resume bullet back to the profile, and verifies the generated one-page PDF via text extraction.

---

## Key Features

- **Multi-format Input:** Accepts structured JSON, uploaded PDF (`pypdf`), or uploaded DOCX (`python-docx`) plus a plain-text job description.
- **Zero-Hallucination Tailoring:** Only selects, reorders, and conservatively cleans existing profile bullets and skills. Missing JD requirements stay in `gaps` and never enter the resume.
- **Full Bullet Traceability:** Every tailored bullet includes `source_id`, `source_section`, `source_text`, and `matched_keywords`.
- **Strict 1-Page Single-Column PDF:** Built with `ReportLab` using selectable standard fonts and automatic overflow trimming.
- **Automated PDF Verification:** Re-reads the output PDF with `pypdf` to confirm 1 page, selectable text, name, contact details, section order, and zero gap leakage.
- **Deterministic & Anti-Stuffing:** No LLM randomness (`0.00` spread across 10 runs, no caching) and mathematically immune to keyword repetition.

---

## How It Works

```mermaid
flowchart LR
    A[Profile JSON/PDF/DOCX<br/>+ Job Description] --> B[Parser & ID Assigner<br/>core/parser.py]
    B --> C[Deterministic Scorer<br/>core/scorer.py]
    C --> D[Score 0-100 & Gaps]
    C --> E[Traceable Tailor<br/>core/tailor.py]
    E --> F[1-Page PDF Builder<br/>core/pdf_builder.py]
    F --> G[pypdf Verifier<br/>core/verifier.py]
    G --> H[Verified PDF & Report]
```

---

## Match Score Formula (0–100)

The total match score is computed deterministically in `core/scorer.py` as the sum of four bounded components:

$$\text{Total Score} = S_{\text{req}} + S_{\text{pref}} + S_{\text{exp}} + S_{\text{edu}}$$

| Component | Weight | Formula / Rule |
| :--- | :---: | :--- |
| **Required Skills** ($S_{\text{req}}$) | 45 pts | $45 \times \frac{\lvert P_{\text{skills}} \cap JD_{\text{req}}\rvert}{\lvert JD_{\text{req}}\rvert}$ using canonical skill aliases (`core/taxonomy.py`) |
| **Preferred Skills** ($S_{\text{pref}}$) | 15 pts | $15 \times \frac{\lvert P_{\text{skills}} \cap JD_{\text{pref}}\rvert}{\lvert JD_{\text{pref}}\rvert}$ (scales from required coverage if JD has no preferred section) |
| **Experience & Projects** ($S_{\text{exp}}$) | 30 pts | For each JD responsibility $R_i$, take max binary token-set recall across profile bullets: $\text{cov}(R_i) = \min\!\left(\frac{\max_j (\lvert T_{R_i} \cap T_{B_j}\rvert / \lvert T_{R_i}\rvert)}{0.55}, 1.0\right)$, averaged and scaled to 30 |
| **Education Alignment** ($S_{\text{edu}}$) | 10 pts | Matches canonical degree/field keywords from the JD against the student's education entries |

### Anti-Keyword-Stuffing Guarantees

- **Set-based skill matching:** Repeating `"Python"` 50 times still maps to one element in $P_{\text{skills}}$.
- **Binary token sets per bullet:** Each bullet is a Python `set` of unique content tokens, so repetition inside a bullet never increases overlap.
- **JD-normalized recall + max-pooling:** Dividing by $\lvert T_{R_i}\rvert$ prevents short stuffed bullets from beating real ones, and taking $\max_j$ means duplicating bullets yields a `0.00`-point change.

---

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 1. Run Consistency & Verification Checks

```bash
python3 scripts/check_consistency.py
```

Verifies:
1. **10-run consistency** (spread $\le 3.0$ points, no caching).
2. **3 keyword-stuffing & duplication attacks** (score delta $\le 0$).
3. **100% bullet traceability** and **zero gap leakage**.
4. **`pypdf` extraction checks** on the generated 1-page PDF.

### 2. Run via CLI

```bash
python3 cli.py \
  --profile data/sample_profile.json \
  --jd data/sample_jd.txt \
  --output-pdf output/tailored_resume.pdf
```

### 3. Run the Web App (FastAPI)

```bash
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000`, click **Load Synthetic Sample** (or upload a JSON/PDF/DOCX), and click **Optimize & Generate 1-Page PDF**.

---

## Project Structure

```text
resume_ats_optimizer/
├── app.py                        # FastAPI server + single-page web UI
├── cli.py                        # Command-line runner
├── core/
│   ├── schemas.py                # Pydantic data models
│   ├── taxonomy.py               # Skill taxonomy, aliases & tokenizer
│   ├── parser.py                 # JSON / PDF / DOCX profile & JD parsers
│   ├── scorer.py                 # Deterministic 0-100 scorer + gap detector
│   ├── tailor.py                 # Traceable bullet/skill selector + guardrails
│   ├── pdf_builder.py            # Single-column 1-page ReportLab PDF builder
│   ├── verifier.py               # pypdf extraction & section/contact verifier
│   └── pipeline.py               # End-to-end orchestrator
├── scripts/
│   └── check_consistency.py      # 10-run consistency + anti-stuffing checks
├── data/
│   ├── sample_profile.json       # Synthetic student profile (no real PII)
│   └── sample_jd.txt             # Sample AI/ML Intern JD
├── requirements.txt
└── README.md
```

---

## AI Coding Tools Used & Manual Verification

- **AI Tools Used:** Google Gemini (Project Structure and initial code generation).
- **What I Checked Myself:**
  - Ran `python3 scripts/check_consistency.py` and verified all 10 independent runs produce a `0.00`-point spread (within the 3.0-point limit) with zero score increase across all three keyword-stuffing and duplication tests.
  - Verified that the `pypdf` check confirms the generated output is strictly 1 page, single-column, has selectable text, and preserves the candidate name, contact details, and section order.
  - Inspected `output/consistency_check_resume.pdf` visually to verify layout readability and confirm that missing JD requirements (`AWS`, `Kubernetes`, `LangChain`, `RAG`, `Vector Databases`, `Apache Spark`, `CI/CD`) appear only in the `gaps` list and never in the generated resume.
  - Verified every bullet in the tailored resume links back to a valid `source_id` in the input profile and confirmed no real personal data or API keys are included in the repository.