"""A4 black-and-white PDF report generation."""
from __future__ import annotations

import io
from pathlib import Path
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, PageBreak, Image as RLImage)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .drawings import draw_wall, draw_sheets, _piece_size_on_sheet
from .agent import _fmt


def _fig_bytes(fig) -> io.BytesIO:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    buffer.seek(0)
    return buffer


def _urdu_shape(text: str) -> str:
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text))


def make_pdf(plan: dict, rules: dict | None, steps_en: list[str], steps_ur: list[str]) -> bytes:
    """Build the complete PDF and return its bytes."""
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=38, leftMargin=38,
                            topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=11))
    story = []
    wall = plan.get("wall", {})
    sheet = plan.get("sheet", {})
    story += [Paragraph("SheetWise — Installation & Cutting Report", styles["Title"]),
              Spacer(1, 8),
              Paragraph(f"Wall: {_fmt(wall.get('width', 0))} × {_fmt(wall.get('height', 0))} inches",
                        styles["BodyText"]),
              Paragraph(f"Material: {sheet.get('material', 'Not specified')} | "
                        f"Sheets to buy: {plan.get('sheets_needed', 0)} | "
                        f"Waste: {plan.get('waste_percent', 'N/A')}%", styles["BodyText"]),
              Paragraph(f"Rough method: {plan.get('rough_sheets', 'N/A')} sheets | "
                        f"Rough waste: {plan.get('rough_waste_percent', 'N/A')}%", styles["BodyText"]),
              Spacer(1, 10)]
    if plan.get("rough_sheets") is not None and plan.get("sheets_needed") is not None:
        saving = int(plan["rough_sheets"]) - int(plan["sheets_needed"])
        story.append(Paragraph(
            f"Sheet comparison: SheetWise uses {plan['sheets_needed']} sheet(s) versus "
            f"{plan['rough_sheets']} by the rough method. "
            + (f"{saving} sheet(s) saved." if saving > 0 else "No sheet saving from the rough method."),
            styles["BodyText"]))
    story += [Spacer(1, 8), Paragraph("Wall drawing", styles["Heading1"]),
              RLImage(_fig_bytes(draw_wall(plan)), width=7.0*inch, height=4.6*inch)]
    for fig in draw_sheets(plan):
        story += [PageBreak(), Paragraph("Sheet cutting drawing", styles["Heading1"]),
                  RLImage(_fig_bytes(fig), width=5.8*inch, height=6.5*inch)]
    story += [PageBreak(), Paragraph("Cut list", styles["Heading1"])]
    data = [["Piece", "Sheet", "Wall x", "Wall y", "Cut width", "Cut height", "Sheet x", "Sheet y", "Rotated"]]
    for p in plan.get("pieces", []):
        cw, ch = _piece_size_on_sheet(p)
        data.append([str(p.get("id", "")), str(p.get("sheet_no", "")),
                     _fmt(p.get("wall_x", 0)), _fmt(p.get("wall_y", 0)),
                     _fmt(cw), _fmt(ch), _fmt(p.get("sheet_x", 0)),
                     _fmt(p.get("sheet_y", 0)), "Yes" if p.get("rotated") else "No"])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
        ("GRID", (0,0), (-1,-1), 0.35, colors.black),
        ("FONTSIZE", (0,0), (-1,-1), 6.5),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (1,1), (-1,-1), "CENTER"),
        ("LEFTPADDING", (0,0), (-1,-1), 3), ("RIGHTPADDING", (0,0), (-1,-1), 3),
    ]))
    story += [table, Spacer(1, 10), Paragraph("Warnings and plan notes", styles["Heading1"])]
    warnings = list((rules or {}).get("warnings", []) or []) + list(plan.get("notes", []) or [])
    if rules:
        for rule in rules.get("rules", []) or []:
            warnings.append(f"{rule.get('text', '')} — Source: {rule.get('source', 'Not specified')} "
                            f"{rule.get('url', '')}".strip())
    story.append(Paragraph("<br/>".join(str(x).replace("&", "&amp;").replace("<", "&lt;")
                                        for x in warnings) if warnings else "No warnings or notes supplied.",
                           styles["Small"]))
    story += [Spacer(1, 10), Paragraph("Installation steps — English", styles["Heading1"])]
    story.extend(Paragraph(f"{i+1}. {s}", styles["Small"]) for i, s in enumerate(steps_en))
    story.append(Paragraph("<b>Measure again before you cut.</b>", styles["BodyText"]))

    font_path = Path(__file__).parent / "fonts" / "NotoNaskhArabic-Regular.ttf"
    urdu_ready = False
    try:
        import arabic_reshaper  # noqa: F401
        from bidi.algorithm import get_display  # noqa: F401
        if font_path.exists():
            pdfmetrics.registerFont(TTFont("NotoNaskhArabic", str(font_path)))
            urdu_ready = True
    except Exception:
        urdu_ready = False
    if urdu_ready:
        story += [PageBreak(), Paragraph("اردو میں تنصیب کی ہدایات", ParagraphStyle(
            name="UrduTitle", parent=styles["Heading1"], fontName="NotoNaskhArabic", alignment=TA_RIGHT))]
        urdu_style = ParagraphStyle(name="Urdu", parent=styles["BodyText"],
                                    fontName="NotoNaskhArabic", alignment=TA_RIGHT,
                                    fontSize=11, leading=18)
        for step in steps_ur:
            safe = _urdu_shape(step).replace("&", "&amp;").replace("<", "&lt;")
            story.append(Paragraph(safe, urdu_style))
    else:
        story += [PageBreak(), Paragraph("Urdu page omitted", styles["Heading1"]),
                  Paragraph("Urdu PDF was omitted because NotoNaskhArabic-Regular.ttf "
                            "or the Urdu shaping dependencies are missing. See output/README.md "
                            "for the exact font download location and filename.", styles["BodyText"])]
    doc.build(story)
    return output.getvalue()
