"""Drawings for the screen, made as SVG so that they stay sharp and can react to the pointer.

The PDF keeps its own drawings in output/drawings.py. Both use the same colours and names.
"""
from __future__ import annotations

import math
from html import escape

import streamlit as st

from core.units import inches
from output.drawings import PALETTE, _leftovers, _piece_size_on_sheet
from ui.lang import size as feet, t

INK, STOP = "#17233B", "#C8372A"
SHORT = {"door": "Door", "window": "Window", "ac": "AC", "switchboard": "Switchboard", "rack": "Rack or shelf",
         "beam": "Beam", "other": "Other"}
LETTER = 0.6            # width of one letter compared with the text size
PHONE = 1.3             # style.css makes the text this much bigger on phones


def show(html: str, place=None) -> None:
    """Put a drawing on the page. st.html removes SVG drawings, but st.markdown keeps them."""
    (place or st).markdown(html.replace("\n", " "), unsafe_allow_html=True)


def _n(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def _svg(width: float, height: float, box, fs: float, body: str, label: str) -> str:
    x, y, w, h = box
    return (f'<svg viewBox="{_n(x)} {_n(y)} {_n(w)} {_n(h)}" style="--fs:{_n(fs)}px" role="img" '
            f'aria-label="{escape(label)}" xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def _rect(x, y, w, h, **attrs) -> str:
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}"{extra}/>'


def _label(x, y, w, h, lines: list[str], fs: float, css: str = "") -> str:
    """Write the label inside a box: upright, then sideways, then only the first line, then nothing."""
    big = fs * PHONE
    cx, cy = x + w / 2, y + h / 2
    for text in (lines, lines[:1]):
        need_w, need_h = max(map(len, text)) * LETTER * big, len(text) * 1.2 * big
        turn = ""
        if need_w > w or need_h > h:
            if need_w > h or need_h > w:
                continue
            turn = f' transform="rotate(-90 {_n(cx)} {_n(cy)})"'
        first = -(len(text) - 1) * 0.6 + 0.35
        spans = "".join(f'<tspan x="{_n(cx)}" dy="{first if i == 0 else 1.2}em">{escape(t)}</tspan>'
                        for i, t in enumerate(text))
        return f'<text x="{_n(cx)}" y="{_n(cy)}" text-anchor="middle" class="{css}"{turn}>{spans}</text>'
    return ""


def _hatch(name: str, size: float, color: str) -> str:
    return (f'<defs><pattern id="{name}" width="{_n(size)}" height="{_n(size)}" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><rect width="{_n(size)}" height="{_n(size)}" fill="#fff"/>'
            f'<line x1="0" y1="0" x2="0" y2="{_n(size)}" stroke="{color}" stroke-width="{_n(size / 4)}"/></pattern></defs>')


def _piece(piece: dict, index: int, x, y, w, h, fs, stroke) -> str:
    name = escape(str(piece["id"]))
    size = f"{inches(w)} × {inches(h)}"
    return (_rect(x, y, w, h, fill="#fff") + f'<g class="pc pc-{name}" tabindex="0" style="--i:{min(index, 24)}"><title>{name}: {size} in</title>'
            + _rect(x, y, w, h, fill=PALETTE[index % len(PALETTE)], stroke=INK, stroke_width=_n(stroke))
            + _label(x, y, w, h, [name, size], fs) + "</g>")


def wall_svg(wall: dict, openings: list[dict] | None = None, plan: dict | None = None, sheet: dict | None = None) -> str:
    """The wall to scale. With a plan it shows the pieces, with a sheet it shows full sheets side by side."""
    W, H = float(wall["width"]), float(wall["height"])
    fs = max(W, H * 1.1) / (42 if plan else 33)
    pad = fs * 2.6
    hatch = f"stop-{int(W * 16)}-{int(H * 16)}-{'p' if plan else 's' if sheet else 'o'}"
    body = _hatch(hatch, fs * 0.9, "#E9B3AC") + _rect(0, 0, W, H, fill="#fff")
    if sheet:
        sw, sh = float(sheet["width"]), float(sheet["height"])
        columns, rows = min(60, int(-(-W // sw))), min(30, int(-(-H // sh)))
        for c in range(columns):
            for r in range(rows):
                x, top = c * sw, H - (r + 1) * sh
                y0 = max(0.0, top)
                w, h = min(sw, W - x), H - r * sh - y0
                body += _rect(x, y0, w, h, fill="#E3E9FB", stroke="#2447C6", stroke_width=_n(fs * 0.1))
                body += _label(x, y0, w, h, [t("Sheet {n}", n=c * rows + r + 1)], fs, "muted")
    for index, p in enumerate((plan or {}).get("pieces", [])):
        w, h = float(p["width"]), float(p["height"])
        body += _piece(p, index, float(p["wall_x"]), H - float(p["wall_y"]) - h, w, h, fs, fs * 0.1)
    for o in openings or []:
        try:
            x, y, w, h = (float(o[k]) for k in ("x", "y", "width", "height"))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(x) and math.isfinite(y) and w > 0 and h > 0):                   # also skips empty boxes in a new row
            continue
        top = H - y - h
        body += _rect(x, top, w, h, fill=f"url(#{hatch})", stroke=STOP, stroke_width=_n(fs * 0.14))
        name = t(SHORT.get(str(o.get("type")), "Other"))
        text = _label(x, top, w, h, [name, f"{inches(w)} × {inches(h)}"], fs, "stop")
        body += text.replace('class="stop"', f'class="stop" paint-order="stroke" stroke="#fff" stroke-width="{_n(fs * 0.45)}"')
    body += _rect(0, 0, W, H, fill="none", stroke=INK, stroke_width=_n(fs * 0.2))
    # Size lines below and on the left.
    line = f'stroke="{INK}" stroke-width="{_n(fs * 0.09)}"'
    y, x = H + fs * 0.9, -fs * 0.9
    tick = fs * 0.35
    body += (f'<path d="M0 {_n(y)}H{_n(W)}M0 {_n(y - tick)}v{_n(2 * tick)}M{_n(W)} {_n(y - tick)}v{_n(2 * tick)}'
             f'M{_n(x)} 0V{_n(H)}M{_n(x - tick)} 0h{_n(2 * tick)}M{_n(x - tick)} {_n(H)}h{_n(2 * tick)}" {line} fill="none"/>'
             f'<text x="{_n(W / 2)}" y="{_n(y + fs * 1.4)}" text-anchor="middle">{t("{size} wide", size=feet(W))}</text>'
             f'<text transform="translate({_n(x - fs * 0.6)} {_n(H / 2)}) rotate(-90)" text-anchor="middle">{t("{size} high", size=feet(H))}</text>')
    return _svg(W, H, (-pad, -fs * 0.3, W + pad + fs * 0.3, H + pad + fs * 0.6), fs, body,
                f"Wall, {feet(W)} wide and {feet(H)} high")


def _marks(values: list[float], gap) -> list[tuple[float, int]]:
    """Put marks that are too close together on a second or third row."""
    rows: list[float] = []
    placed = []
    for v in sorted(set(round(v, 4) for v in values)):
        row = next((i for i, last in enumerate(rows) if v - last >= gap(v)), len(rows))
        if row == len(rows):
            rows.append(v)
        rows[row] = v
        placed.append((v, row))
    return placed


def _sheet_marks(plan: dict, number: int, big: float):
    """Where each piece starts, plus outer edges that no other piece starts at."""
    starts_x, starts_y, ends_x, ends_y = [], [], [], []
    for p in plan["pieces"]:
        if int(p["sheet_no"]) == number:
            w, h = _piece_size_on_sheet(p)
            starts_x.append(float(p["sheet_x"]))
            starts_y.append(float(p["sheet_y"]))
            ends_x.append(starts_x[-1] + w)
            ends_y.append(starts_y[-1] + h)
    pick = lambda starts, ends: starts + [e for e in ends if all(abs(e - s) > 0.5 for s in starts)]
    across = _marks(pick(starts_x, ends_x), lambda v: len(inches(v)) * LETTER * big + big * 0.5)
    return across, _marks(pick(starts_y, ends_y), lambda v: big * 1.05)


def sheet_svg(plan: dict, number: int) -> str:
    """One sheet with its pieces, and the places to mark along its left and bottom edges."""
    sw, sh = float(plan["sheet"]["width"]), float(plan["sheet"]["height"])
    fs = max(sw / 15, sh / 34)
    big = fs * PHONE * 0.86
    hatch = f"left-{int(sw * 16)}-{int(sh * 16)}-{number}"
    body = _hatch(hatch, fs * 0.8, "#D3D9DB") + _rect(0, 0, sw, sh, fill=f"url(#{hatch})")
    rects = []
    for index, p in enumerate(plan["pieces"]):
        if int(p["sheet_no"]) != number:
            continue
        x, y = float(p["sheet_x"]), float(p["sheet_y"])
        w, h = _piece_size_on_sheet(p)
        rects.append((x, y, w, h))
        body += _piece(p, index, x, sh - y - h, w, h, fs, fs * 0.09)
    for x, y, w, h in _leftovers(rects, sw, sh):
        text = _label(x, sh - y - h, w, h, [t("Leftover"), f"{inches(w)} × {inches(h)}"], fs, "muted")
        body += text.replace('class="muted"', f'class="muted" paint-order="stroke" stroke="#fff" stroke-width="{_n(fs * 0.5)}"')
    body += _rect(0, 0, sw, sh, fill="none", stroke=INK, stroke_width=_n(fs * 0.16))
    small = f'style="font-size:calc(var(--fs) * .86)" paint-order="stroke" stroke="#fff" stroke-width="{_n(fs * 0.35)}"'
    every = [_sheet_marks(plan, n, big) for n in range(1, int(plan["sheets_needed"]) + 1)]
    across, up = every[number - 1]
    # The same margins on every sheet keep all of them at the same scale.
    step = (max((len(inches(v)) for _, marks in every for v, _ in marks), default=1) + 0.7) * LETTER * big
    rows_up = max((row for _, marks in every for _, row in marks), default=0)
    rows_across = max((row for marks, _ in every for _, row in marks), default=0)
    path = numbers = ""
    for v, row in across:
        drop = fs * (0.45 + row * 1.25)
        path += f"M{_n(v)} {_n(sh)}v{_n(drop)}"
        numbers += f'<text {small} x="{_n(v)}" y="{_n(sh + drop + fs)}" text-anchor="middle">{inches(v)}</text>'
    for v, row in up:
        out = fs * 0.45 + row * step
        path += f"M0 {_n(sh - v)}h{_n(-out)}"
        numbers += f'<text {small} x="{_n(-out - fs * 0.2)}" y="{_n(sh - v + fs * 0.3)}" text-anchor="end">{inches(v)}</text>'
    body += f'<path d="{path}" stroke="{INK}" stroke-width="{_n(fs * 0.08)}" fill="none"/>' + numbers
    left = fs + (rows_up + 1) * step
    right = 6 * LETTER * big / 2
    below = fs * (2.1 + rows_across * 1.25)
    return _svg(sw, sh, (-left, -fs * 0.6, sw + left + right, sh + fs * 0.6 + below), fs, body,
                f"Sheet {number}, {feet(sw)} by {feet(sh)}")


def cutting_map(plan: dict) -> None:
    """Show the wall and sheets side by side. Pointing at a piece lights it up in both places."""
    rules, details = [], []
    for p in plan["pieces"]:
        name = escape(str(p["id"]))
        w, h = _piece_size_on_sheet(p)
        at = f".sw-map:has(.pc-{name}:is(:hover,:focus))"
        rules.append(f"{at} .pc:not(.pc-{name}){{opacity:.22}}{at} .hint{{visibility:hidden}}"
                     f"{at} .d-{name}{{visibility:visible}}")
        details.append(
            f'<p class="one d-{name}">' + t(
                "<b>{name}</b> comes from sheet {sheet}. Mark {sx} in from the left and {sy} in from the bottom. Cut {w} in "
                "wide and {h} in high. Fix it {wx} in from the wall's left and {wy} in above the floor.",
                name=name, sheet=p["sheet_no"], sx=inches(p["sheet_x"]), sy=inches(p["sheet_y"]), w=inches(w), h=inches(h),
                wx=inches(p["wall_x"]), wy=inches(p["wall_y"])) + "</p>")
    total = int(plan["sheets_needed"])
    sheets = "".join(f"<figure><figcaption>{t("Sheet {n} of {total}", n=n, total=total)}</figcaption>{sheet_svg(plan, n)}</figure>"
                     for n in range(1, total + 1))
    st.html(f"<style>{''.join(rules)}</style>")
    show(f"<div class='sw-draw sw-map{' many' if total > 2 else ''}'>"
            f"<div class='sw-info'><p class='hint'>{t('Point at a piece, or tap it, to see where to mark, cut and fix it.')}</p>"
            f"{''.join(details)}</div>"
            f"<figure><figcaption>{t('Your wall')}</figcaption>{wall_svg(plan['wall'], plan['openings'], plan)}</figure>"
            f"<div class='sw-sheets'>{sheets}</div></div>")


def opening_show() -> str:
    """The picture in the header: a real plan for a 10 × 8 ft wall, with pieces moving onto two sheets."""
    # name, wall x, wall top, width, height, place on the right x, top
    pieces = [("P2", 36, 0, 24, 96, 146, 0), ("P5", 108, 0, 12, 96, 170.6, 0), ("P3", 60, 60, 48, 36, 206, 60),
              ("P4", 60, 0, 48, 12, 206, 47.6), ("P1", 0, 0, 36, 12, 206, 35.2)]
    body = _hatch("show-stop", 5, "#6E5560").replace('fill="#fff"', 'fill="#24314C"')
    body += _rect(0, 0, 120, 96, fill="#202E4A", stroke="#8FA0C4", stroke_width=".8")
    body += _rect(0, 12, 36, 84, fill="url(#show-stop)", stroke="#8FA0C4", stroke_width=".5")
    body += _rect(60, 12, 48, 48, fill="url(#show-stop)", stroke="#8FA0C4", stroke_width=".5")
    for x in (146, 206):
        body += _rect(x, 0, 48, 96, fill="none", stroke="#8FA0C4", stroke_width=".8", stroke_dasharray="3 2")
    for i, (name, wx, wy, w, h, x, y) in enumerate(pieces):
        color = PALETTE[int(name[1]) - 1]
        body += (f'<g class="fly" style="--i:{i};--dx:{_n(wx - x)}px;--dy:{_n(wy - y)}px">'
                 + _rect(x, y, w, h, fill=color, stroke=INK, stroke_width=".8") + "</g>")
    for x, text in ((18, "Door"), (84, "Window")):
        body += f'<text x="{x}" y="{58 if x == 18 else 39}" text-anchor="middle">{t(text)}</text>'
    for x, text in ((60, t("A 10 × 8 ft wall")), (170, t("Sheet {n}", n=1)), (230, t("Sheet {n}", n=2))):
        body += f'<text x="{x}" y="108" text-anchor="middle">{text}</text>'
    return ('<div class="sw-show"><svg viewBox="-1 -1 256 113" role="img" aria-label="Five wall pieces moving from a wall '
            f'with a door and a window onto two sheets" xmlns="http://www.w3.org/2000/svg">{body}</svg></div>')
