"""Independent safety check. It does not use any code or result from the solver."""
from __future__ import annotations

import math

TOL = 0.01      # inches


def _overlap(a, b) -> bool:
    return (min(a[2], b[2]) - max(a[0], b[0]) > TOL) and (min(a[3], b[3]) - max(a[1], b[1]) > TOL)


def _box(x, y, w, h):
    return float(x), float(y), float(x) + float(w), float(y) + float(h)


def check_plan(plan: dict) -> list[str]:
    """Return a list of problems. An empty list means that the plan is correct."""
    try:
        return _check(plan)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        return [f"The plan has a missing or wrong value: {exc}"]


def _check(plan: dict) -> list[str]:
    problems: list[str] = []
    W, H = float(plan["wall"]["width"]), float(plan["wall"]["height"])
    sheet = plan["sheet"]
    sw, sh, kerf = float(sheet["width"]), float(sheet["height"]), float(sheet.get("kerf", 0))
    pieces = plan["pieces"]
    gaps = plan.get("clearances_used") or {}

    walls = [(p["id"], _box(p["wall_x"], p["wall_y"], p["width"], p["height"])) for p in pieces]
    blocks = []
    for o in plan["openings"]:
        g = float(gaps.get(o["type"], 0))
        x0, y0, x1, y1 = _box(o["x"], o["y"], o["width"], o["height"])
        blocks.append((o["id"], (max(0, x0 - g), max(0, y0 - g), min(W, x1 + g), min(H, y1 + g))))

    if len({name for name, _ in walls}) != len(walls):
        problems.append("Two pieces have the same name.")
    for i, (name, box) in enumerate(walls):
        if box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
            problems.append(f"{name} has no size.")
        if box[0] < -TOL or box[1] < -TOL or box[2] > W + TOL or box[3] > H + TOL:
            problems.append(f"{name} goes outside the wall.")
        problems += [f"{name} overlaps {other} on the wall." for other, b in walls[:i] if _overlap(box, b)]
        problems += [f"{name} covers opening {other}." for other, b in blocks if _overlap(box, b)]

    # Coverage: cut the wall along every edge and look at the middle of each cell.
    boxes = [b for _, b in walls + blocks]
    xs = sorted({0.0, W} | {min(max(v, 0), W) for b in boxes for v in (b[0], b[2])})
    ys = sorted({0.0, H} | {min(max(v, 0), H) for b in boxes for v in (b[1], b[3])})
    uncovered = 0.0
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            if xb - xa <= TOL or yb - ya <= TOL:
                continue
            cx, cy = (xa + xb) / 2, (ya + yb) / 2
            if not any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes):
                uncovered += (xb - xa) * (yb - ya)
    if uncovered > TOL:
        problems.append(f"{uncovered:.1f} square inches of the wall are not covered.")

    on_sheets: dict[int, list] = {}
    for p in pieces:
        w, h = (p["height"], p["width"]) if p.get("rotated") else (p["width"], p["height"])
        box = _box(p["sheet_x"], p["sheet_y"], w, h)
        if p.get("rotated") and not sheet.get("allow_rotation"):
            problems.append(f"{p['id']} is turned sideways, but that is not allowed for this sheet.")
        if box[0] < -TOL or box[1] < -TOL or box[2] > sw + TOL or box[3] > sh + TOL:
            problems.append(f"{p['id']} does not fit on sheet {p['sheet_no']}.")
        for other, b in on_sheets.setdefault(int(p["sheet_no"]), []):
            # Growing one piece by the kerf checks both the overlap and the blade gap.
            if _overlap((box[0] - kerf, box[1] - kerf, box[2] + kerf, box[3] + kerf), b):
                problems.append(f"{p['id']} and {other} are too close on sheet {p['sheet_no']}.")
        on_sheets[int(p["sheet_no"])].append((p["id"], box))

    needed = int(plan["sheets_needed"])
    if sorted(on_sheets) != list(range(1, needed + 1)):
        problems.append("The number of sheets does not match the pieces.")
    used = sum(float(p["width"]) * float(p["height"]) for p in pieces)
    total = needed * sw * sh
    rough = math.ceil(W / sw - 1e-9) * math.ceil(H / sh - 1e-9)
    expected = {
        "used_area": used, "waste_area": total - used, "rough_sheets": rough,
        "waste_percent": 100 * (total - used) / total if total else 0,
        "rough_waste_percent": 100 * (rough * sw * sh - used) / (rough * sw * sh),
    }
    for name, value in expected.items():
        if abs(float(plan[name]) - value) > 0.06:
            problems.append(f"{name} is {plan[name]}, but it should be {value:.1f}.")
    return problems
