"""PDF campaign report (same content as the HTML report), built with reportlab."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from .campaign import CampaignResult
    from .config import ProjectConfig

OK = "#1f7a4d"
KO = "#b42318"
WARN = "#b54708"
MUTED = "#616e7c"
LINE = "#e4e7eb"
CARD = "#f7f8fa"
STATUS_COLORS = {"PASS": OK, "FAIL": KO, "SKIP": WARN}

# The standard PDF fonts only cover Latin-1: map the symbols used elsewhere
_SYMBOLS = {"→": "->", "⚠": "(!)", "✓": "OK", "✗": "X", "—": "-", "–": "-", "…": "...",
            "‘": "'", "’": "'", "“": '"', "”": '"', "«": '"', "»": '"', "\u202f": " "}


def _latin1(text) -> str:
    text = str(text)
    for symbol, replacement in _SYMBOLS.items():
        text = text.replace(symbol, replacement)
    return text.encode("latin-1", "replace").decode("latin-1")


def _p(text, style) -> "Paragraph":
    from reportlab.platypus import Paragraph
    return Paragraph(escape(_latin1(text)).replace("\n", "<br/>"), style)


def write_pdf_report(project: "ProjectConfig", result: "CampaignResult", path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle

    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=styles["Title"], fontSize=18, spaceAfter=4, alignment=0)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, spaceBefore=14, spaceAfter=6)
    body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=8.5, leading=11)
    muted = ParagraphStyle("m", parent=body, textColor=colors.HexColor(MUTED))
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5)
    error = ParagraphStyle("e", parent=small, textColor=colors.HexColor(KO))
    card_label = ParagraphStyle("cl", parent=muted, alignment=TA_CENTER)
    card_value = ParagraphStyle("cv", parent=body, fontSize=15, leading=18, alignment=TA_CENTER,
                                fontName="Helvetica-Bold")

    total = len(result.outcomes)
    rate = round(100 * result.nb_pass / total, 1) if total else 0
    g = result.gate
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=1.5 * cm,
                            rightMargin=1.5 * cm, topMargin=1.3 * cm, bottomMargin=1.3 * cm,
                            title=_latin1(f"{project.name} campaign #{result.campaign_id}"))
    width = doc.width
    story = [
        _p(f"Test campaign - {project.name} {project.version}", title),
        _p(f"Environment {result.environment} · campaign #{result.campaign_id} · "
           f"{datetime.now().strftime('%Y-%m-%d %H:%M')}", muted),
        Spacer(1, 10),
    ]

    # Summary cards
    cards = [("Tests", str(total), None), ("Passed", str(result.nb_pass), OK),
             ("Failed", str(result.nb_fail), KO), ("Pass rate", f"{rate} %", None),
             ("Duration", f"{result.duration_s} s", None)]
    values = []
    for _, value, color in cards:
        style = ParagraphStyle("cvx", parent=card_value,
                               textColor=colors.HexColor(color) if color else colors.black)
        values.append(_p(value, style))
    summary = Table([[_p(label, card_label) for label, _, _ in cards], values],
                    colWidths=[width / len(cards)] * len(cards))
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(CARD)),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(LINE)),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [summary, Spacer(1, 10)]

    # Quality gate
    gate_color = colors.HexColor(KO if g.blocking else OK)
    gate_style = ParagraphStyle("g", parent=body, fontSize=10, fontName="Helvetica-Bold",
                                textColor=gate_color)
    gate_lines = [_p(f"Quality gate (threshold {g.threshold}): "
                     + ("FAILED - a critical test failed" if g.blocking else "PASSED"), gate_style)]
    gate_lines += [_p(f"Blocking: {n} (score {s})", body) for n, s in g.critical]
    gate_lines += [_p(f"Non-blocking: {n} (score {s})", body) for n, s in g.non_critical]
    gate = Table([[line] for line in gate_lines], colWidths=[width])
    gate.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, gate_color),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story += [gate]

    # Tests in priority order
    story.append(_p("Tests in priority order", h2))
    header = [_p(h, ParagraphStyle("th", parent=body, fontName="Helvetica-Bold",
                                   textColor=colors.HexColor(MUTED)))
              for h in ("#", "Test case", "Result", "Duration", "Score", "Adjustment")]
    rows = [header]
    row_styles = []
    for i, o in enumerate(result.outcomes, 1):
        a = o.adjustment
        score = (f"{a['score_before']} -> {a['score_after']}"
                 if a["score_after"] != a["score_before"] else f"{a['score_after']}")
        name = o.case.name + ("  (!)" if o.score_campaign >= g.threshold else "")
        cell = [_p(name, body), _p(o.case.feature, muted)]
        if o.error:
            cell.append(_p(o.error[:400], error))
        status_style = ParagraphStyle("st", parent=body, fontName="Helvetica-Bold",
                                      textColor=colors.HexColor(STATUS_COLORS.get(o.status, KO)))
        rows.append([_p(str(i), body), cell, _p(o.status, status_style),
                     _p(f"{o.duration_ms / 1000:.1f} s", body), _p(score, body),
                     _p(a["reason"], small)])
        if i % 2 == 0:
            row_styles.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(CARD)))
    table = Table(rows, repeatRows=1,
                  colWidths=[0.7 * cm, width * 0.36, 1.6 * cm, 1.8 * cm, 2.6 * cm, None])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(MUTED)),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ] + row_styles))
    story += [table, Spacer(1, 10)]

    weights = ", ".join(f"{c.name} {c.weight:g}" for c in project.criteria.values())
    story.append(_p(f"Weights: {weights}. Feedback criterion: {project.feedback.criterion}. "
                    f"Detailed logs: {result.output_dir / 'log.html'}", muted))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(doc_.leftMargin, 0.7 * cm, _latin1(f"Kairotest · {project.name}"))
        canvas.drawRightString(doc_.pagesize[0] - doc_.rightMargin, 0.7 * cm, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path
