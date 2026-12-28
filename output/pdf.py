"""A4 black-and-white PDF report generation."""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, PageBreak, Image as RLImage)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .drawings import draw_wall, draw_sheets, _piece_size_on_sheet
from .agent import _fmt
from core.units import feet


def _picture(fig, max_width: float, max_height: float) -> RLImage:
    """Place a drawing without stretching it, so that it stays to scale."""
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=180)
    buffer.seek(0)
    width, height = fig.get_size_inches()
    scale = min(max_width / width, max_height / height)
    return RLImage(buffer, width=width * scale, height=height * scale)


def _safe(text) -> str:
    return escape(str(text))


def _urdu_shape(text: str) -> str:
    """Join Urdu letters and set right-to-left order."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text), base_dir="R")


def _urdu_paragraph(text: str, style: ParagraphStyle, width: float) -> Paragraph:
    """Split into lines first and shape each line, so that lines stay in the right order."""
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if line and pdfmetrics.stringWidth(_urdu_shape(longer), style.fontName, style.fontSize) > width - 18:
            lines.append(line)
            line = word
        else:
            line = longer
    lines.append(line)
    return Paragraph("<br/>".join(_safe(_urdu_shape(part)) for part in lines), style)


def make_pdf(plan: dict, rules: dict | None, steps_en: list[str], steps_ur: list[str]) -> bytes:
    """Build the complete PDF and return its bytes."""
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=38, leftMargin=38,
                            topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=11))
    styles.add(ParagraphStyle(name="Step", parent=styles["BodyText"], fontSize=10.5, leading=15, spaceAfter=6))
    styles.add(ParagraphStyle(name="Item", parent=styles["Small"], leftIndent=9, firstLineIndent=-9, spaceAfter=4))
    story = []
    wall = plan.get("wall", {})
    sheet = plan.get("sheet", {})
    story += [Paragraph("SheetWise Cutting Plan", styles["Title"]),
              Spacer(1, 8),
              Paragraph(f"Wall: {feet(wall.get('width', 0))} wide × {feet(wall.get('height', 0))} high",
                        styles["BodyText"]),
              Paragraph(f"Material: {_safe(sheet.get('material', 'Not specified'))} | "
                        f"Sheet size: {feet(sheet.get('width', 0))} × {feet(sheet.get('height', 0))} | "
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
              _picture(draw_wall(plan), 7.1*inch, 6.6*inch)]
    for fig in draw_sheets(plan):
        story += [PageBreak(), Paragraph("Sheet cutting drawing", styles["Heading1"]),
                  _picture(fig, 7.1*inch, 9.4*inch)]
    story += [PageBreak(), Paragraph("Cut list", styles["Heading1"])]
    data = [["Piece", "Sheet", "Wall x", "Wall y", "Cut width", "Cut height", "Sheet x", "Sheet y", "Rotated"]]
    story.append(Paragraph("All sizes are in inches. x is measured from the left, and y from the floor "
                           "or the bottom of the sheet.", styles["Small"]))
    story.append(Spacer(1, 6))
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
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (1,1), (-1,-1), "CENTER"),
        ("LEFTPADDING", (0,0), (-1,-1), 3), ("RIGHTPADDING", (0,0), (-1,-1), 3),
    ]))
    story += [table, Spacer(1, 10), Paragraph("Warnings and plan notes", styles["Heading1"])]
    warnings = list((rules or {}).get("warnings", []) or []) + list(plan.get("notes", []) or [])
    if rules:
        sources = [f"{rule.get('text', '')} (Source: {rule.get('source', 'Not specified')}, {rule.get('url', '')})"
                   for rule in rules.get("rules", []) or []]
    else:
        sources = []
    story += [Paragraph("• " + _safe(x), styles["Item"]) for x in dict.fromkeys(warnings)] or [
        Paragraph("No warnings.", styles["Small"])]
    if sources:
        story.append(Paragraph("Material rules and sources", styles["Heading1"]))
        story += [Paragraph("• " + _safe(x), styles["Item"]) for x in sources]
    story += [PageBreak(), Paragraph("Installation steps", styles["Heading1"])]
    story.append(Paragraph("<b>Measure again before you cut.</b> 17.25 in means 17 and a quarter inches "
                           "(17 inches and 2 soot).", styles["BodyText"]))
    story.append(Spacer(1, 6))
    story.extend(Paragraph(f"{i}. {_safe(s)}", styles["Step"]) for i, s in enumerate(steps_en, 1))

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
        title = ParagraphStyle(name="UrduTitle", parent=styles["Heading1"], fontName="NotoNaskhArabic",
                               alignment=TA_RIGHT, fontSize=18, leading=30, spaceAfter=10)
        urdu_style = ParagraphStyle(name="Urdu", parent=styles["BodyText"], fontName="NotoNaskhArabic",
                                    alignment=TA_RIGHT, fontSize=12, leading=22, spaceAfter=8)
        story += [PageBreak(), _urdu_paragraph("اردو میں تنصیب کی ہدایات", title, doc.width)]
        story += [_urdu_paragraph(f"{i}۔ {step}", urdu_style, doc.width) for i, step in enumerate(steps_ur, 1)]
    else:
        story += [PageBreak(), Paragraph("Urdu page omitted", styles["Heading1"]),
                  Paragraph("Urdu PDF was omitted because NotoNaskhArabic-Regular.ttf "
                            "or the Urdu shaping dependencies are missing. See output/README.md "
                            "for the exact font download location and filename.", styles["BodyText"])]
    doc.build(story)
    return output.getvalue()
