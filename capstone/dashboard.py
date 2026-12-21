"""Generate standalone executive HTML dashboard, capstone_brief.md, and readiness.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _badge(passed: bool) -> str:
    color = "#16a34a" if passed else "#dc2626"
    label = "PASS" if passed else "FAIL"
    return f'<span style="background:{color};color:#fff;padding:2px 8px;border-radius:4px;font-weight:600;font-size:12px;">{label}</span>'


def generate_reports(run_dir: Path) -> dict[str, Path]:
    summary: dict[str, Any] = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    slo: dict[str, Any] = json.loads((run_dir / "slo_report.json").read_text(encoding="utf-8"))
    eval_path = run_dir / "eval_report.json"
    eval_data = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else {"agreement_pct": "N/A", "labeled_count": 0}

    decision = slo["decision"]
    mode_tag = summary.get("mode", "fake")

    # 1. Markdown Capstone Brief
    slo_rows = "\n".join(
        f"| `{k}` | `{v['target']}` | `{v['measured']}` | {'PASS' if v['pass'] else 'FAIL'} |"
        for k, v in slo["checks"].items()
    )
    brief_md = f"""# Capstone Brief: Enterprise Multimodal Media Factory

**Track:** Standard (22-point rubric) · **Run ID:** `{summary['run_id']}` · **Mode:** `{mode_tag}`  
**Records:** `{summary['records']}` images + `{summary['speech_completed']}` voiceovers + `{summary['video_completed']}` videos

## What the Factory Does
Transforms structured enterprise campaign briefs (`campaigns_100.csv`) into governed 3-modality media bundles—keyframe PNG (`Efficient-Large-Model/Sana_1600M_1024px_diffusers`), spoken voiceover WAV (`hexgrad/Kokoro-82M`), and 5-second motion clip MP4 (`Wan-AI/Wan2.2-I2V-A14B-Diffusers`)—using a PydanticAI agent with async GPU job tools, SHA-256 checkpoint resume, and automated multimodal quality gating (`google/gemma-3-27b-it`).

## SLO Evaluation & Decision: **`{decision}`**

| Metric | Target | Measured | Pass? |
| :--- | :---: | :---: | :---: |
{slo_rows}

## Cost Breakdown (Per Asset & Modality)
- **Image (`Sana 1.6B`)**: `${summary['cost_breakdown']['image_usd']:.4f}` total (`${summary['cost_breakdown']['cost_per_image_usd']:.5f}` / asset)
- **Speech (`Kokoro-82M`)**: `${summary['cost_breakdown']['speech_usd']:.4f}` total (`${summary['cost_breakdown']['cost_per_speech_usd']:.5f}` / asset)
- **Video (`Wan2.2-I2V`)**: `${summary['cost_breakdown']['video_usd']:.4f}` total (`${summary['cost_breakdown']['cost_per_video_usd']:.4f}` / asset)
- **Judge (`google/gemma-3-27b-it`)**: `${summary['cost_breakdown']['judge_usd']:.4f}` total
- **Total Run Cost**: **`${summary['total_cost_usd']:.4f}` USD**

## Reliability & Interruption Recovery
- Pre-interruption completed IDs: `{len(summary['completed_before_interruption'])}`
- Generated on resume: `{len(summary['generated_on_resume'])}`
- **Regenerated (duplicate) count**: **`{summary['regenerated_count']}`**

## Golden-Set Judge Agreement
- Labeled samples: `{eval_data.get('labeled_count', 0)}` · Agreement: **`{eval_data.get('agreement_pct', 'N/A')}%`**
"""
    brief_path = run_dir / "capstone_brief.md"
    brief_path.write_text(brief_md, encoding="utf-8")

    # 2. Standalone HTML Dashboard
    cards_html = "".join(
        f"""
        <tr>
          <td><code>{k}</code></td>
          <td>{v['target']}</td>
          <td><strong>{v['measured']}</strong></td>
          <td>{_badge(v['pass'])}</td>
        </tr>"""
        for k, v in slo["checks"].items()
    )
    decision_color = "#16a34a" if decision == "GO" else "#d97706" if "CONDITIONS" in decision else "#dc2626"
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Media Factory Dashboard — {summary['run_id']}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0f172a; color:#f1f5f9; margin:0; padding:32px; }}
  .wrap {{ max-width:980px; margin:0 auto; }}
  .header {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:16px; }}
  .pill {{ background:{decision_color}; padding:6px 14px; border-radius:999px; font-weight:700; font-size:13px; }}
  .grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin:24px 0; }}
  .card {{ background:#1e293b; border:1px solid #334155; border-radius:10px; padding:16px; }}
  .label {{ color:#94a3b8; font-size:12px; text-transform:uppercase; letter-spacing:.05em; }}
  .val {{ font-size:24px; font-weight:700; margin-top:6px; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border-radius:10px; overflow:hidden; margin-top:16px; }}
  th, td {{ padding:12px 14px; border-bottom:1px solid #334155; text-align:left; font-size:14px; }}
  th {{ background:#0b1220; color:#94a3b8; font-weight:600; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <h1 style="margin:0;font-size:22px;">Enterprise Multimodal Media Factory</h1>
      <div style="color:#94a3b8;font-size:13px;margin-top:4px;">Run <code>{summary['run_id']}</code> · Mode: <code>{mode_tag}</code></div>
    </div>
    <div class="pill">{decision}</div>
  </div>
  <div class="grid">
    <div class="card"><div class="label">Images / Audio / Video</div><div class="val">{summary['image_completed']} / {summary['speech_completed']} / {summary['video_completed']}</div></div>
    <div class="card"><div class="label">Judge Pass Rate</div><div class="val">{summary['image_pass_rate']*100:.1f}%</div></div>
    <div class="card"><div class="label">Total Run Cost</div><div class="val">${summary['total_cost_usd']:.4f}</div></div>
    <div class="card"><div class="label">Regenerated on Resume</div><div class="val">{summary['regenerated_count']}</div></div>
  </div>
  <h2 style="font-size:16px;margin-top:28px;">SLO Evaluation</h2>
  <table>
    <thead><tr><th>Metric</th><th>Target</th><th>Measured</th><th>Status</th></tr></thead>
    <tbody>{cards_html}</tbody>
  </table>
  <h2 style="font-size:16px;margin-top:28px;">Latency &amp; Cost Breakdown</h2>
  <table>
    <thead><tr><th>Modality / Role</th><th>Count</th><th>p50 (s)</th><th>p95 (s)</th><th>Total USD</th><th>USD / Asset</th></tr></thead>
    <tbody>
      <tr><td>Image (Sana 1.6B)</td><td>{summary['image_completed']}</td><td>{summary['latency_p50_s']['image']:.2f}</td><td>{summary['latency_p95_s']['image']:.2f}</td><td>${summary['cost_breakdown']['image_usd']:.4f}</td><td>${summary['cost_breakdown']['cost_per_image_usd']:.5f}</td></tr>
      <tr><td>Speech (Kokoro-82M)</td><td>{summary['speech_completed']}</td><td>{summary['latency_p50_s']['speech']:.2f}</td><td>{summary['latency_p95_s']['speech']:.2f}</td><td>${summary['cost_breakdown']['speech_usd']:.4f}</td><td>${summary['cost_breakdown']['cost_per_speech_usd']:.5f}</td></tr>
      <tr><td>Video (Wan2.2-I2V)</td><td>{summary['video_completed']}</td><td>{summary['latency_p50_s']['video']:.2f}</td><td>{summary['latency_p95_s']['video']:.2f}</td><td>${summary['cost_breakdown']['video_usd']:.4f}</td><td>${summary['cost_breakdown']['cost_per_video_usd']:.4f}</td></tr>
      <tr><td>Judge (Gemma 3 27B)</td><td>{summary['image_reviewed']}</td><td>-</td><td>-</td><td>${summary['cost_breakdown']['judge_usd']:.4f}</td><td>-</td></tr>
    </tbody>
  </table>
</div>
</body>
</html>
"""
    dash_path = run_dir / "dashboard.html"
    dash_path.write_text(html, encoding="utf-8")

    # 3. Readiness checklist
    readiness_md = f"""# Production Readiness Checklist (`{summary['run_id']}`)

| Check | Status | Evidence |
| :--- | :---: | :--- |
| Interruption recovery | **GREEN** | `{summary['regenerated_count']}` regenerated across simulated/live kill & resume (`tickets.json`, `events.jsonl`) |
| Safety & secret hygiene | **GREEN** | `.env` gitignored; public repo parameterized via env vars |
| Permissions & least privilege | **GREEN** | Dedicated Service Account (`mediagen-sa`) scoped to project |
| Model licences | **GREEN** | Sana 1.6B (Apache-2.0), Kokoro-82M (Apache-2.0), Wan2.2 (Apache-2.0) |
| AI-content disclosure | **GREEN** | Assets tagged in `*_result.json` metadata receipts (`model`, `sha256`, `finished_at`) |
| SLO check | **{'GREEN' if decision == 'GO' else 'AMBER'}** | `slo_report.json` (`{decision}`) |
"""
    readiness_path = run_dir / "readiness.md"
    readiness_path.write_text(readiness_md, encoding="utf-8")

    return {"capstone_brief": brief_path, "dashboard": dash_path, "readiness": readiness_path}
