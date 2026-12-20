"""FastAPI backend and built-in single-page UI for the Resume Builder & ATS Optimizer."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from core.parser import parse_profile_file, parse_profile_json
from core.pipeline import run_optimization_pipeline

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

app = FastAPI(
    title="Resume Builder & ATS Optimizer (Deterministic / No-LLM)",
    version="1.0.0",
)


@app.get("/api/sample")
def get_sample_data() -> JSONResponse:
    """Return the synthetic sample profile JSON and sample job description."""
    profile_text = (DATA_DIR / "sample_profile.json").read_text(encoding="utf-8")
    jd_text = (DATA_DIR / "sample_jd.txt").read_text(encoding="utf-8")
    return JSONResponse({"profile_json": profile_text, "job_description": jd_text})


@app.post("/api/optimize")
async def optimize_endpoint(
    job_description: str = Form(...),
    profile_json: Optional[str] = Form(None),
    profile_file: Optional[UploadFile] = File(None),
) -> JSONResponse:
    """
    Accept either a JSON profile string or an uploaded JSON/PDF/DOCX file plus a job description.
    Returns score breakdown, gaps, traceability links, PDF verification report, and base64 PDF.
    """
    if not job_description.strip():
        raise HTTPException(status_code=400, detail="Job description cannot be empty.")

    try:
        if profile_file is not None and profile_file.filename:
            raw_bytes = await profile_file.read()
            profile = parse_profile_file(profile_file.filename, raw_bytes)
        elif profile_json and profile_json.strip():
            profile = parse_profile_json(profile_json)
        else:
            raise HTTPException(
                status_code=400,
                detail="Provide either a profile JSON string or an uploaded JSON/PDF/DOCX file.",
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse profile: {exc}") from exc

    result, pdf_bytes = run_optimization_pipeline(profile, job_description)
    payload = result.model_dump()
    payload["pdf_base64"] = base64.b64encode(pdf_bytes).decode("ascii")
    payload["pdf_filename"] = f"{profile.name.lower().replace(' ', '_')}_tailored_resume.pdf"
    return JSONResponse(payload)


@app.get("/", response_class=HTMLResponse)
def index_page() -> str:
    """Serve a lightweight, self-contained HTML interface for interactive testing."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Resume Builder & ATS Optimizer (No-LLM)</title>
  <style>
    :root { --bg:#f8fafc; --card:#ffffff; --ink:#0f172a; --muted:#475569; --accent:#1e3a5f; --ok:#15803d; --warn:#b91c1c; --border:#e2e8f0; }
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { margin: 0; background: var(--bg); color: var(--ink); padding: 24px; }
    .container { max-width: 1100px; margin: 0 auto; }
    h1 { margin: 0 0 6px; font-size: 24px; color: var(--accent); }
    .sub { color: var(--muted); margin-bottom: 20px; font-size: 14px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
    label { display: block; font-weight: 600; font-size: 13px; margin-bottom: 6px; }
    textarea { width: 100%; min-height: 220px; padding: 10px; border: 1px solid var(--border); border-radius: 6px; font-family: monospace; font-size: 12px; }
    input[type=file] { margin-bottom: 10px; }
    .actions { display: flex; gap: 10px; margin: 12px 0 20px; }
    button { padding: 10px 16px; border-radius: 6px; border: none; cursor: pointer; font-weight: 600; font-size: 14px; }
    .primary { background: var(--accent); color: #fff; }
    .secondary { background: #e2e8f0; color: var(--ink); }
    .score-big { font-size: 38px; font-weight: 800; color: var(--accent); }
    .pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 12px; margin: 3px 4px 3px 0; }
    .pill-gap { background: #fee2e2; color: var(--warn); }
    .pill-ok { background: #dcfce7; color: var(--ok); }
    table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { background: #f1f5f9; font-weight: 600; }
    .hidden { display: none; }
    .badge-pass { color: var(--ok); font-weight: 700; }
    .badge-fail { color: var(--warn); font-weight: 700; }
    @media (max-width: 800px) { .grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <div class="container">
    <h1>Resume Builder &amp; ATS Optimizer</h1>
    <div class="sub">100% deterministic, zero-LLM pipeline — never invents skills, traces every bullet to your profile, and verifies the generated 1-page PDF.</div>

    <div class="actions">
      <button class="secondary" onclick="loadSample()">Load Synthetic Sample</button>
      <button class="primary" onclick="runOptimize()">Optimize &amp; Generate 1-Page PDF</button>
    </div>

    <div class="grid">
      <div class="card">
        <label>Student Profile — Upload JSON, PDF, or DOCX (optional)</label>
        <input type="file" id="profileFile" accept=".json,.pdf,.docx" />
        <label>Or Paste Profile JSON</label>
        <textarea id="profileJson" placeholder="Paste student profile JSON or click 'Load Synthetic Sample'..."></textarea>
      </div>
      <div class="card">
        <label>Target Job Description</label>
        <textarea id="jdText" placeholder="Paste the job description here..."></textarea>
      </div>
    </div>

    <div id="errorBox" class="card hidden" style="border-color:#fca5a5; color:#991b1b;"></div>

    <div id="results" class="hidden">
      <div class="grid">
        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
              <div style="font-size:13px; color:var(--muted);">ATS Match Score</div>
              <div class="score-big" id="totalScore">0 / 100</div>
            </div>
            <a id="downloadLink" class="primary" style="text-decoration:none; padding:10px 14px; border-radius:6px; color:#fff; font-weight:600;" download="tailored_resume.pdf">Download 1-Page PDF</a>
          </div>
          <table>
            <thead><tr><th>Component</th><th>Score</th><th>Details</th></tr></thead>
            <tbody id="scoreRows"></tbody>
          </table>
        </div>

        <div class="card">
          <h3 style="margin-top:0;">Missing Requirements (Gaps — Never Added)</h3>
          <div id="gapsBox"></div>
          <h3>PDF Parse Verification (pypdf)</h3>
          <div id="verifyBox" style="font-size:13px;"></div>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Bullet Traceability (Resume Bullet &rarr; Profile Source)</h3>
        <table>
          <thead><tr><th>Source ID</th><th>Resume Bullet</th><th>Original Profile Source</th><th>Matched Keywords</th></tr></thead>
          <tbody id="traceRows"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    async function loadSample() {
      const res = await fetch('/api/sample');
      const data = await res.json();
      document.getElementById('profileJson').value = data.profile_json;
      document.getElementById('jdText').value = data.job_description;
      document.getElementById('profileFile').value = '';
    }

    async function runOptimize() {
      const errBox = document.getElementById('errorBox');
      errBox.classList.add('hidden');

      const fd = new FormData();
      fd.append('job_description', document.getElementById('jdText').value);
      const fileInput = document.getElementById('profileFile');
      if (fileInput.files.length > 0) {
        fd.append('profile_file', fileInput.files[0]);
      } else {
        fd.append('profile_json', document.getElementById('profileJson').value);
      }

      const res = await fetch('/api/optimize', { method: 'POST', body: fd });
      const data = await res.json();
      if (!res.ok) {
        errBox.textContent = data.detail || 'Optimization failed.';
        errBox.classList.remove('hidden');
        return;
      }

      document.getElementById('results').classList.remove('hidden');
      document.getElementById('totalScore').textContent = `${data.score_breakdown.total_score} / 100`;

      const dl = document.getElementById('downloadLink');
      dl.href = `data:application/pdf;base64,${data.pdf_base64}`;
      dl.download = data.pdf_filename;

      document.getElementById('scoreRows').innerHTML = data.score_breakdown.components.map(c =>
        `<tr><td><strong>${c.name}</strong></td><td>${c.score} / ${c.max_score}</td><td>${c.details}</td></tr>`
      ).join('');

      document.getElementById('gapsBox').innerHTML = data.gaps.length
        ? data.gaps.map(g => `<span class="pill pill-gap">${g}</span>`).join('')
        : '<span class="pill pill-ok">No skill gaps detected</span>';

      const v = data.pdf_verification;
      document.getElementById('verifyBox').innerHTML = `
        <div>Overall: <span class="${v.all_passed ? 'badge-pass' : 'badge-fail'}">${v.all_passed ? 'ALL CHECKS PASSED' : 'FAILED'}</span></div>
        <div>Pages: <strong>${v.page_count}</strong> | Selectable Text: <strong>${v.text_selectable}</strong> (${v.extracted_char_count} chars)</div>
        <div>Name Found: <strong>${v.name_found}</strong> | Sections In Order: <strong>${v.sections_in_order}</strong> | Zero Gap Leakage: <strong>${v.no_gaps_leaked}</strong></div>
        <div>Contacts: ${Object.entries(v.contact_checks).map(([k, ok]) => `${k}: ${ok ? 'OK' : 'MISSING'}`).join(', ')}</div>
      `;

      document.getElementById('traceRows').innerHTML = data.tailored_resume.traceability_log.map(b => `
        <tr>
          <td><code>${b.source_id}</code><br/><small style="color:var(--muted)">${b.source_section}</small></td>
          <td>${b.bullet_text}</td>
          <td style="color:var(--muted)">${b.source_text}</td>
          <td>${b.matched_keywords.join(', ') || '—'}</td>
        </tr>
      `).join('');
    }
  </script>
</body>
</html>"""
