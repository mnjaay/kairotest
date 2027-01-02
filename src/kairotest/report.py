"""Self-contained HTML campaign report (single file, no dependency)."""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .campaign import CampaignResult
    from .config import ProjectConfig

CSS = """
:root{--bg:#fff;--fg:#1f2933;--muted:#616e7c;--line:#e4e7eb;--ok:#1f7a4d;--ko:#b42318;--warn:#b54708;--card:#f7f8fa}
@media (prefers-color-scheme:dark){:root{--bg:#14171a;--fg:#e4e7eb;--muted:#9aa5b1;--line:#323f4b;--ok:#4cc38a;--ko:#f97066;--warn:#fdb022;--card:#1f2428}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1000px;margin:0 auto;padding:24px 16px}
h1{font-size:1.5rem;margin:0 0 4px} h2{font-size:1.1rem;margin:32px 0 12px}
.muted{color:var(--muted)} .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px}
.card b{display:block;font-size:1.4rem}
.gate{padding:12px 16px;border-radius:8px;border:1px solid var(--line);margin-top:20px;font-weight:600}
.gate.ok{color:var(--ok)} .gate.ko{color:var(--ko)}
.table{overflow-x:auto} table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}
.PASS{color:var(--ok);font-weight:600} .FAIL{color:var(--ko);font-weight:600} .SKIP,.ERROR{color:var(--warn);font-weight:600}
.err{color:var(--ko);font-size:.85rem;white-space:pre-wrap;word-break:break-word}
"""


def write_html_report(project: "ProjectConfig", result: "CampaignResult", path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    total = len(result.outcomes)
    rate = round(100 * result.nb_pass / total, 1) if total else 0
    g = result.gate

    rows = []
    for i, o in enumerate(result.outcomes, 1):
        a = o.adjustment
        score = (f"{a['score_before']} → {a['score_after']}"
                 if a["score_after"] != a["score_before"] else f"{a['score_after']}")
        err = f'<div class="err">{escape(o.error[:500])}</div>' if o.error else ""
        crit = " ⚠" if o.score_campaign >= g.threshold else ""
        rows.append(
            f"<tr><td>{i}</td><td>{escape(o.case.name)}{crit}<div class='muted'>"
            f"{escape(o.case.feature)}</div>{err}</td>"
            f"<td class='{o.status}'>{o.status}</td><td>{o.duration_ms / 1000:.1f} s</td>"
            f"<td>{score}</td><td>{escape(a['reason'])}</td></tr>")

    gate_items = "".join(f"<li>{escape(line)}</li>" for line in g.details)
    weights = ", ".join(f"{escape(c.name)} {c.weight:g}" for c in project.criteria.values())

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(project.name)} campaign</title><style>{CSS}</style></head>
<body><main>
<h1>Test campaign — {escape(project.name)} {escape(project.version)}</h1>
<div class="muted">Environment {escape(result.environment)} · campaign #{result.campaign_id} ·
{datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
<div class="cards">
  <div class="card"><span class="muted">Tests</span><b>{total}</b></div>
  <div class="card"><span class="muted">Passed</span><b class="PASS">{result.nb_pass}</b></div>
  <div class="card"><span class="muted">Failed</span><b class="FAIL">{result.nb_fail}</b></div>
  <div class="card"><span class="muted">Skipped</span><b class="SKIP">{result.nb_skip}</b></div>
  <div class="card"><span class="muted">Infra errors</span><b class="ERROR">{result.nb_error}</b></div>
  <div class="card"><span class="muted">Pass rate</span><b>{rate} %</b></div>
  <div class="card"><span class="muted">Duration</span><b>{result.duration_s} s</b></div>
</div>
<div class="gate {'ko' if g.blocking else 'ok'}">Quality gate (threshold {g.threshold}):
{escape(g.verdict)}
{f'<ul>{gate_items}</ul>' if gate_items else ''}</div>
<h2>Tests in priority order</h2>
<div class="table"><table>
<tr><th>#</th><th>Test case</th><th>Result</th><th>Duration</th><th>Score</th><th>Adjustment</th></tr>
{''.join(rows)}
</table></div>
<p class="muted">Weights: {weights}. Feedback criterion: {escape(project.feedback.criterion)}.
Detailed logs: {escape(str(result.output_dir / 'log.html'))}</p>
</main></body></html>"""
    path.write_text(html, encoding="utf-8")
    return path
