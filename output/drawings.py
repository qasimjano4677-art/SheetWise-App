"""Scaled matplotlib drawings for the wall and sheet cutting layouts."""
from __future__ import annotations

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from core.units import inches

# Light colours, so that black labels stay readable on screen and in black and white.
PALETTE = ["#a9c7e8", "#f9cf9c", "#b5dcae", "#f2b5b4", "#d5bfe0",
           "#b9e0dd", "#f7e6a1", "#ffc9d3", "#d9c3b3", "#c9d1d9"]
FONT = 8                       # label size in points
LINE = FONT * 1.25 / 72        # height of one label line, in inches on paper
CHAR = FONT * 0.56 / 72        # average width of one letter, in inches on paper


def _piece_size_on_sheet(piece: dict) -> tuple[float, float]:
    w, h = float(piece["width"]), float(piece["height"])
    return (h, w) if piece.get("rotated") else (w, h)


def _new_figure(width: float, height: float, max_w: float, max_h: float, margin: float):
    """A figure where 1 inch of wall is always `scale` inches on paper, so drawings stay in proportion."""
    scale = min(max_w / width, max_h / height)
    left, bottom, top = 0.7, 0.6, 0.45
    fig = Figure(figsize=(width * scale + left + margin, height * scale + bottom + top))
    FigureCanvasAgg(fig)
    fw, fh = fig.get_size_inches()
    ax = fig.add_axes((left / fw, bottom / fh, width * scale / fw, height * scale / fh))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.tick_params(labelsize=7)
    return fig, ax, scale


def _box(ax, x, y, w, h, **style):
    ax.add_patch(Rectangle((x, y), w, h, clip_on=False, **style))


def _labels(ax, scale: float, right_edge: float, top: float, items: list, white: int = 0) -> None:
    """Write each label inside its piece. If it does not fit, put it at the side with a line."""
    outside = []
    for number, (x, y, w, h, lines) in enumerate(items):
        # The first `white` items are openings: a white box keeps their label clear of the stripes.
        box = {"facecolor": "white", "edgecolor": "none", "pad": 1.5} if number < white else None
        paper_w, paper_h = w * scale, h * scale
        for text in ("\n".join(lines), "  ".join(lines)):
            rows = text.split("\n")
            need_w, need_h = max(map(len, rows)) * CHAR + 0.06, len(rows) * LINE + 0.04
            if need_w <= paper_w and need_h <= paper_h:
                ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=FONT, zorder=5, bbox=box)
                break
            if need_w <= paper_h and need_h <= paper_w:
                ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=FONT, rotation=90,
                        zorder=5, bbox=box)
                break
        else:
            outside.append((y + h / 2, x + w / 2, lines))
    position = top
    for cy, cx, lines in sorted(outside, reverse=True):
        height = (len(lines) * LINE + 0.06) / scale
        middle = min(cy, position - height / 2)
        position = middle - height / 2
        ax.annotate("\n".join(lines), xy=(cx, cy), xytext=(right_edge + 0.2 / scale, middle), fontsize=FONT,
                    va="center", ha="left", annotation_clip=False, zorder=6,
                    arrowprops={"arrowstyle": "-", "lw": 0.8, "color": "black", "shrinkA": 1, "shrinkB": 0})
        ax.text(cx, cy, lines[0], ha="center", va="center", fontsize=6.5, zorder=7,
                bbox={"facecolor": "white", "edgecolor": "black", "linewidth": 0.5, "pad": 1.2})


def draw_wall(plan: dict):
    """Draw the wall to scale, with openings in grey and every piece coloured and named."""
    width, height = float(plan["wall"]["width"]), float(plan["wall"]["height"])
    fig, ax, scale = _new_figure(width, height, 8.5, 6.5, margin=1.5)
    items = []
    for o in plan.get("openings", []):
        x, y, w, h = (float(o[k]) for k in ("x", "y", "width", "height"))
        _box(ax, x, y, w, h, facecolor="#dddddd", edgecolor="#555555", hatch="//", linewidth=1, zorder=2)
        items.append((x, y, w, h, [f"{o.get('id', '')} {o.get('type', 'other')}"]))
    openings = len(items)
    for index, p in enumerate(plan.get("pieces", [])):
        x, y, w, h = (float(p[k]) for k in ("wall_x", "wall_y", "width", "height"))
        _box(ax, x, y, w, h, facecolor=PALETTE[index % len(PALETTE)], edgecolor="black", linewidth=1, zorder=3)
        items.append((x, y, w, h, [str(p["id"]), f"{inches(w)} × {inches(h)}"]))
    _box(ax, 0, 0, width, height, fill=False, edgecolor="black", linewidth=2, zorder=4)
    _labels(ax, scale, width, height, items, white=openings)
    ax.set_xlabel("Inches from the left edge of the wall", fontsize=8)
    ax.set_ylabel("Inches above the floor", fontsize=8)
    ax.set_title("Wall layout (width × height, in inches)", fontsize=11)
    return fig


def draw_sheets(plan: dict) -> list:
    """Draw one figure per sheet, showing where to mark and cut every piece."""
    sw, sh = float(plan["sheet"]["width"]), float(plan["sheet"]["height"])
    pieces = list(enumerate(plan.get("pieces", [])))
    total = int(plan.get("sheets_needed", 0) or 0)
    figures = []
    for number in range(1, total + 1):
        fig, ax, scale = _new_figure(sw, sh, 5.0, 7.6, margin=2.3)
        # Everything starts as leftover; pieces are then drawn on top of it.
        _box(ax, 0, 0, sw, sh, facecolor="white", edgecolor="#bbbbbb", hatch="//", linewidth=0, zorder=1)
        items, rects = [], []
        for index, p in pieces:
            if int(p["sheet_no"]) != number:
                continue
            x, y = float(p["sheet_x"]), float(p["sheet_y"])
            w, h = _piece_size_on_sheet(p)
            rects.append((x, y, w, h))
            _box(ax, x, y, w, h, facecolor=PALETTE[index % len(PALETTE)], edgecolor="black", linewidth=1, zorder=3)
            lines = [str(p["id"]), f"{inches(w)} × {inches(h)}", f"left {inches(x)}, bottom {inches(y)}"]
            items.append((x, y, w, h, lines + (["rotated"] if p.get("rotated") else [])))
        for x, y, w, h in _leftovers(rects, sw, sh):
            text = f"leftover {inches(w)} × {inches(h)}"
            length = len(text) * CHAR + 0.1
            flat = w * scale >= length and h * scale >= LINE * 1.4
            if flat or (h * scale >= length and w * scale >= LINE * 1.4):
                ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                        fontsize=FONT, color="#333333", rotation=0 if flat else 90, zorder=2,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})
        _box(ax, 0, 0, sw, sh, fill=False, edgecolor="black", linewidth=2, zorder=4)
        _labels(ax, scale, sw, sh, items)
        ax.set_xlabel("Inches from the left edge of the sheet", fontsize=8)
        ax.set_ylabel("Inches from the bottom edge", fontsize=8)
        ax.set_title(f"Sheet {number} of {total} (width × height, in inches)", fontsize=11)
        figures.append(fig)
    return figures


def _leftovers(rects, sw: float, sh: float) -> list[tuple[float, float, float, float]]:
    """The biggest empty rectangles on a sheet, without overlaps, for the 'leftover' labels."""
    taken, found = list(rects), []
    for _ in range(4):
        xs = sorted({0.0, sw} | {v for x, _, w, _ in taken for v in (x, x + w)})
        ys = sorted({0.0, sh} | {v for _, y, _, h in taken for v in (y, y + h)})
        best = None
        for i, xa in enumerate(xs):
            for xb in xs[i + 1:]:
                for j, ya in enumerate(ys):
                    for yb in ys[j + 1:]:
                        area = (xb - xa) * (yb - ya)
                        if best and area <= best[0]:
                            continue
                        if not any(x < xb and x + w > xa and y < yb and y + h > ya for x, y, w, h in taken):
                            best = (area, (xa, ya, xb - xa, yb - ya))
        if best is None:
            break
        taken.append(best[1])
        found.append(best[1])
    return found
