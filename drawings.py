"""Scaled matplotlib drawings for the wall and sheet cutting layouts."""
from __future__ import annotations

import math
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D

PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#b07aa1",
           "#76b7b2", "#edc949", "#af7aa1", "#ff9da7", "#9c755f"]


def _fmt_eighth(value: float) -> str:
    eighths = round(float(value) * 8)
    whole, rem = divmod(eighths, 8)
    frac = {1: "1/8", 2: "1/4", 3: "3/8", 4: "1/2",
            5: "5/8", 6: "3/4", 7: "7/8"}.get(rem, "")
    feet, inches = divmod(whole, 96)
    inch_part = f"{inches}" + (f" {frac}" if frac else "")
    return f"{feet} ft {inch_part} in" if feet else f"{inch_part} in"


def _piece_size_on_sheet(piece: dict) -> tuple[float, float]:
    w, h = float(piece["width"]), float(piece["height"])
    return (h, w) if piece.get("rotated") else (w, h)


def _label(ax, x, y, w, h, text, color):
    area = w * h
    if area < 350:
        ax.annotate(text, xy=(x + w / 2, y + h / 2),
                    xytext=(x + w + 3, y + h / 2 + 2),
                    fontsize=7, ha="left", va="center",
                    arrowprops={"arrowstyle": "-", "lw": 0.7, "color": color})
    else:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=7, color="black", wrap=True)


def draw_wall(plan: dict):
    """Draw the wall to scale with openings grey and pieces consistently coloured."""
    wall = plan["wall"]
    width, height = float(wall["width"]), float(wall["height"])
    fig, ax = plt.subplots(figsize=(11, max(5, 8 * height / max(width, 1))))
    ax.add_patch(Rectangle((0, 0), width, height, fill=False, edgecolor="black", linewidth=2))
    for opening in plan.get("openings", []):
        x, y = float(opening["x"]), float(opening["y"])
        w, h = float(opening["width"]), float(opening["height"])
        ax.add_patch(Rectangle((x, y), w, h, facecolor="#d9d9d9",
                               edgecolor="#666666", hatch="///", linewidth=1))
        ax.text(x + w / 2, y + h / 2, f'{opening.get("id", "Opening")}\n{opening.get("type", "other")}',
                ha="center", va="center", fontsize=7, color="#333333")
    for index, piece in enumerate(plan.get("pieces", [])):
        x, y = float(piece["wall_x"]), float(piece["wall_y"])
        w, h = float(piece["width"]), float(piece["height"])
        color = PALETTE[index % len(PALETTE)]
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, alpha=0.65,
                               edgecolor="black", linewidth=0.8))
        _label(ax, x, y, w, h,
               f'{piece.get("id", "?")}\n{_fmt_eighth(w)} × {_fmt_eighth(h)}',
               color)
    ax.set_xlim(0, width * 1.13)
    ax.set_ylim(0, height * 1.05)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Wall width (inches; x from left)")
    ax.set_ylabel("Height above floor (inches)")
    ax.set_title("Wall panel layout")
    ax.grid(True, linewidth=0.25, alpha=0.4)
    fig.tight_layout()
    return fig


def draw_sheets(plan: dict) -> list:
    """Draw one cutting-position figure per sheet and hatch only unoccupied areas."""
    sheet = plan["sheet"]
    sw, sh = float(sheet["width"]), float(sheet["height"])
    total = int(plan.get("sheets_needed", 0) or 0)
    if total <= 0:
        total = max([int(p.get("sheet_no", 0)) for p in plan.get("pieces", [])] or [0])
    figures = []
    for sheet_no in range(1, total + 1):
        selected = [(i, p) for i, p in enumerate(plan.get("pieces", []))
                    if int(p.get("sheet_no", 0)) == sheet_no]
        rects = []
        xs, ys = {0.0, sw}, {0.0, sh}
        for index, piece in selected:
            x, y = float(piece["sheet_x"]), float(piece["sheet_y"])
            w, h = _piece_size_on_sheet(piece)
            rects.append((index, piece, x, y, w, h))
            xs.update((max(0.0, min(sw, x)), max(0.0, min(sw, x + w))))
            ys.update((max(0.0, min(sh, y)), max(0.0, min(sh, y + h))))
        x_edges, y_edges = sorted(xs), sorted(ys)
        fig, ax = plt.subplots(figsize=(7, max(5, 8 * sh / max(sw, 1))))
        # Partition the sheet into cells and hatch only cells not covered by a cut piece.
        for xa, xb in zip(x_edges, x_edges[1:]):
            for ya, yb in zip(y_edges, y_edges[1:]):
                if xb <= xa or yb <= ya:
                    continue
                cx, cy = (xa + xb) / 2, (ya + yb) / 2
                occupied = any(x <= cx <= x + w and y <= cy <= y + h
                               for _, _, x, y, w, h in rects)
                if not occupied:
                    ax.add_patch(Rectangle((xa, ya), xb-xa, yb-ya,
                                           facecolor="white", edgecolor="#aaaaaa",
                                           hatch="///", linewidth=0.25, zorder=0))
                    if (xb-xa) * (yb-ya) > 250:
                        ax.text(cx, cy, "leftover", ha="center", va="center",
                                fontsize=7, color="#666666", zorder=1)
        for index, piece, x, y, w, h in rects:
            color = PALETTE[index % len(PALETTE)]
            ax.add_patch(Rectangle((x, y), w, h, facecolor=color, alpha=1.0,
                                   edgecolor="black", linewidth=0.9, zorder=2))
            label = (f'{piece.get("id", "?")}\n{_fmt_eighth(w)} × {_fmt_eighth(h)}'
                     f'\nleft {_fmt_eighth(x)}, bottom {_fmt_eighth(y)}')
            if piece.get("rotated"):
                label += "\nrotated"
            _label(ax, x, y, w, h, label, color)
        ax.add_patch(Rectangle((0, 0), sw, sh, fill=False, edgecolor="black",
                               linewidth=2, zorder=3))
        ax.set_xlim(0, sw * 1.2)
        ax.set_ylim(0, sh * 1.05)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("Sheet x from left edge (inches)")
        ax.set_ylabel("Sheet y from bottom edge (inches)")
        ax.set_title(f"Sheet {sheet_no} cutting layout")
        ax.grid(True, linewidth=0.25, alpha=0.25)
        fig.tight_layout()
        figures.append(fig)
    return figures
