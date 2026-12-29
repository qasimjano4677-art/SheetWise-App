"""Cutting engine: turns a wall with openings into a sheet cutting plan.

How it works
1. Work out which parts of the wall need panel (wall minus openings and their gaps).
2. Split that area into rectangles in many different ways.
3. Pack each set of rectangles onto sheets, using straight edge-to-edge cuts only.
4. Keep the best plan for the chosen strategy.

All arithmetic is done in whole numbers (1/10000 inch), so there are no rounding errors.
"""
from __future__ import annotations

import json
import math
import random
import time
from functools import lru_cache

UNIT = 10000                 # whole-number units in one inch
NARROW = 2 * UNIT            # strips thinner than 2 inches are hard to cut and fix
MIN_SPLIT = 4 * UNIT         # never create a smaller piece when splitting to save a sheet
TIME_LIMIT = 4.0             # safety stop, in seconds
OPENING_TYPES = ("door", "window", "mirror", "ac", "switchboard", "rack", "beam", "other")
CHECK_GAP_TYPES = {"ac": "AC", "switchboard": "switchboard"}

# name -> (groups of wall splits it may use, what it cares about most)
_STRATEGIES = {
    "fewest_sheets": (("vertical", "aligned", "horizontal", "refined"), "sheets"),
    "fewest_joints": (("vertical", "aligned", "horizontal", "refined"), "joints"),
    "vertical_strips": (("vertical",), "sheets"),
    "opening_aligned": (("aligned",), "sheets"),
    "horizontal_strips": (("horizontal",), "sheets"),
}


def list_strategies() -> list[str]:
    """Names accepted by solve()."""
    return list(_STRATEGIES)


# ------------------------------------------------------------------ inputs
def _number(value, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a real number.")
    return number


def _positive(value, name: str) -> float:
    number = _number(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be above zero.")
    return number


def _u(inches: float) -> int:
    return int(round(inches * UNIT))


def _inch(units: int) -> float | int:
    value = round(units / UNIT, 4)
    return int(value) if value == int(value) else value


def _clean_openings(openings, W: float, H: float) -> tuple[list[dict], list[str]]:
    """Check openings and cut off any part that lies outside the wall."""
    cleaned, notes = [], []
    for index, item in enumerate(openings or [], start=1):
        name = str(item.get("id") or f"O{index}")
        kind = str(item.get("type", "other")).lower()
        kind = kind if kind in OPENING_TYPES else "other"
        x, y = _number(item.get("x"), f"{name} x"), _number(item.get("y"), f"{name} y")
        w = _positive(item.get("width"), f"{name} width")
        h = _positive(item.get("height"), f"{name} height")
        x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(W, x + w), min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            notes.append(f"{name} ({kind}) is completely outside the wall, so it was ignored.")
            continue
        if (x0, y0, x1, y1) != (x, y, x + w, y + h):
            notes.append(f"{name} ({kind}) went past the edge of the wall, so the extra part was ignored.")
        cleaned.append({**item, "id": name, "type": kind, "x": _inch(_u(x0)), "y": _inch(_u(y0)),
                        "width": _inch(_u(x1 - x0)), "height": _inch(_u(y1 - y0))})
    return cleaned, notes


def clearance_for(kind: str, rules: dict | None) -> float | None:
    """Gap to leave around an opening, rounded UP to 1/8 inch so it can be marked."""
    value = ((rules or {}).get("clearances") or {}).get(kind)
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return math.ceil(value * 8 - 1e-9) / 8


# ------------------------------------------------------------------ splitting the wall
def _intervals(low: int, high: int, blocked: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Parts of low..high that are not blocked."""
    free, position = [], low
    for start, end in sorted(blocked):
        if start > position:
            free.append((position, min(start, high)))
        position = max(position, end)
        if position >= high:
            break
    if position < high:
        free.append((position, high))
    return free


def _region_rects(a: int, b: int, H: int, blocks, mode: str) -> list[tuple[int, int, int, int]]:
    """Cover the free part of wall column a..b with rectangles (x0, y0, x1, y1)."""
    inside = [r for r in blocks if r[0] < b and r[2] > a]
    if mode == "v":        # tall pieces first
        lines = sorted({a, b} | {x for r in inside for x in (r[0], r[2]) if a < x < b})
        spans = lambda p, q: _intervals(0, H, [(r[1], r[3]) for r in inside if r[0] < q and r[2] > p])
    else:                  # wide pieces first
        lines = sorted({0, H} | {y for r in inside for y in (r[1], r[3]) if 0 < y < H})
        spans = lambda p, q: _intervals(a, b, [(r[0], r[2]) for r in inside if r[1] < q and r[3] > p])
    finished, open_rects = [], {}
    for p, q in zip(lines, lines[1:]):
        current = {}
        for span in spans(p, q):
            current[span] = open_rects.pop(span, p)   # continue the neighbour if it matches
        finished += [(start, p, span) for span, start in open_rects.items()]
        open_rects = current
    finished += [(start, lines[-1], span) for span, start in open_rects.items()]
    if mode == "v":
        return [(s, span[0], e, span[1]) for s, e, span in finished]
    return [(span[0], s, span[1], e) for s, e, span in finished]


def _steps(low: int, high: int, size: int, how: str) -> list[int]:
    """Joint lines between low and high so that no gap is bigger than size."""
    length = high - low
    if length <= size:
        return []
    count = -(-length // size)
    if how == "even":
        return [low + length * i // count for i in range(1, count)]
    if how == "right":
        return [high - size * i for i in range(count - 1, 0, -1)]
    return [low + size * i for i in range(1, count)]


def _limit_size(rects, sw: int, sh: int, how_x: str, how_y: str):
    out = []
    for x0, y0, x1, y1 in rects:
        xs = [x0, *_steps(x0, x1, sw, how_x), x1]
        ys = [y0, *_steps(y0, y1, sh, how_y), y1]
        out += [(xa, ya, xb, yb) for xa, xb in zip(xs, xs[1:]) for ya, yb in zip(ys, ys[1:])]
    return out


def _merge(rects, sw: int, sh: int):
    """Join neighbours with the same height (or width) while they still fit one sheet."""
    rects = list(rects)
    changed = True
    while changed:
        changed = False
        for i in range(len(rects)):
            for j in range(len(rects)):
                if i == j:
                    continue
                a, b = rects[i], rects[j]
                side = a[2] == b[0] and a[1] == b[1] and a[3] == b[3] and b[2] - a[0] <= sw
                stack = a[3] == b[1] and a[0] == b[0] and a[2] == b[2] and b[3] - a[1] <= sh
                if side or stack:
                    rects[i] = (a[0], a[1], b[2], b[3])
                    rects.pop(j)
                    changed = True
                    break
            if changed:
                break
    return rects


def _column_splits(W, H, sw, sh, blocks, lines, mode, how_y):
    edges = [0, *sorted(x for x in set(lines) if 0 < x < W), W]
    rects = []
    for a, b in zip(edges, edges[1:]):
        rects += _region_rects(a, b, H, blocks, mode)
    return _limit_size(rects, sw, sh, "left", how_y)


def _wall_splits(W, H, sw, sh, blocks, rng):
    """Yield (group, rectangles) for many ways of splitting the wall."""
    edges = sorted({x for r in blocks for x in (r[0], r[2]) if 0 < x < W})

    def fill(forced, how):
        points = [0, *sorted(forced), W]
        lines = list(points[1:-1])
        for a, b in zip(points, points[1:]):
            lines += _steps(a, b, sw, how)
        return lines

    # Regular vertical strips, starting from different positions.
    offsets = [0, W % sw] + [e % sw for e in edges]
    for offset in dict.fromkeys(offsets):
        lines = [offset + sw * i for i in range(W // sw + 2)]
        for mode in "vh":
            for how_y in ("left", "right"):
                yield "vertical", _column_splits(W, H, sw, sh, blocks, lines, mode, how_y)
    yield "vertical", _column_splits(W, H, sw, sh, blocks, _steps(0, W, sw, "even"), "v", "left")

    # Joints lined up with the sides of openings.
    subsets = [edges, []] + [[e] for e in edges]
    for _ in range(60 if edges else 0):
        subsets.append([e for e in edges if rng.random() < 0.5])
    seen = set()
    for subset in subsets:
        if tuple(subset) in seen:
            continue
        seen.add(tuple(subset))
        for how in ("left", "right", "even"):
            for mode in "vh":
                yield "aligned", _column_splits(W, H, sw, sh, blocks, fill(subset, how), mode, "left")

    # Horizontal strips above, below and between openings.
    bands = _region_rects(0, W, H, blocks, "h")
    for how_x in ("left", "right", "even"):
        for how_y in ("left", "right", "even"):
            yield "horizontal", _limit_size(bands, sw, sh, how_x, how_y)


# ------------------------------------------------------------------ packing onto sheets
_SORTS = (
    lambda s: (-s[0] * s[1], -s[1]),
    lambda s: (-s[1], -s[0]),
    lambda s: (-s[0], -s[1]),
    lambda s: (-max(s), -min(s)),
)
_COMBOS = [(s, fit, cut) for s in range(len(_SORTS)) for fit in ("area", "short") for cut in ("short", "long", "tall")]


def _pack(sizes, SW, SH, rotate, combo):
    """Guillotine packing. Sizes already include one kerf. Returns (sheets, places, free)."""
    sort, fit, cut = combo
    free: list[tuple[int, int, int, int, int]] = []      # sheet, x, y, w, h
    places: list = [None] * len(sizes)
    sheets = 0
    for index in sorted(range(len(sizes)), key=lambda i: (_SORTS[sort](sizes[i]), i)):
        w, h = sizes[index]
        options = [(w, h, False)] + ([(h, w, True)] if rotate and w != h else [])
        best = None
        for slot, (_, _, _, fw, fh) in enumerate(free):
            for pw, ph, turned in options:
                if pw <= fw and ph <= fh:
                    score = (fw * fh - pw * ph if fit == "area" else min(fw - pw, fh - ph), slot, turned)
                    if best is None or score < best[0]:
                        best = (score, slot, pw, ph, turned)
        if best is None:
            sheets += 1
            free.append((sheets, 0, 0, SW, SH))
            turned = not (w <= SW and h <= SH)
            pw, ph = (h, w) if turned else (w, h)
            best = (None, len(free) - 1, pw, ph, turned)
        _, slot, pw, ph, turned = best
        number, x, y, fw, fh = free.pop(slot)
        places[index] = (number, x, y, turned)
        right, top = fw - pw, fh - ph
        # Choose which straight cut goes all the way across.
        across = cut == "short" and right < top or cut == "long" and right >= top
        if across:
            new = [(number, x + pw, y, right, ph), (number, x, y + ph, fw, top)]
        else:
            new = [(number, x + pw, y, right, fh), (number, x, y + ph, pw, top)]
        free += [r for r in new if r[3] > 0 and r[4] > 0]
    return sheets, places, free


def _best_pack(rects, sw, sh, kerf, rotate, combos=_COMBOS):
    sizes = [(x1 - x0 + kerf, y1 - y0 + kerf) for x0, y0, x1, y1 in rects]
    best = None
    for combo in combos:
        result = _pack(sizes, sw + kerf, sh + kerf, rotate, combo)
        leftover = max((min(w - kerf, sw) * min(h - kerf, sh) for _, _, _, w, h in result[2]
                        if w > kerf and h > kerf), default=0)
        key = (result[0], -leftover)
        if best is None or key < best[0]:
            best = (key, result, leftover, combo)
    return best


def _joint_length(rects) -> int:
    """Total length of the visible joints between pieces on the wall."""
    total = 0
    for i, a in enumerate(rects):
        for b in rects[:i]:
            if a[2] == b[0] or b[2] == a[0]:
                total += max(0, min(a[3], b[3]) - max(a[1], b[1]))
            if a[3] == b[1] or b[3] == a[1]:
                total += max(0, min(a[2], b[2]) - max(a[0], b[0]))
    return total


def _score(rects, packed, group):
    _, (sheets, places, _), leftover, combo = packed
    return {"rects": rects, "sheets": sheets, "places": places, "leftover": leftover, "group": group,
            "combo": combo, "narrow": sum(min(r[2] - r[0], r[3] - r[1]) < NARROW for r in rects),
            "joints": _joint_length(rects)}


def _by_sheets(c):
    return c["sheets"], c["narrow"], len(c["rects"]), c["joints"], -c["leftover"]


def _by_joints(c):
    return c["narrow"], len(c["rects"]), c["joints"], c["sheets"], -c["leftover"]


@lru_cache(maxsize=32)
def _candidates(key: str) -> tuple:
    """Try many wall splits once; every strategy then picks from the same results."""
    W, H, sw, sh, kerf, rotate, blocks, seed = json.loads(key)
    blocks = [tuple(b) for b in blocks]
    rng = random.Random(seed)
    stop = time.monotonic() + TIME_LIMIT
    found, seen = [], set()
    for group, raw in _wall_splits(W, H, sw, sh, blocks, rng):
        for rects in (raw, _merge(raw, sw, sh)):
            mark = tuple(sorted(rects))
            if (group, mark) in seen:
                continue
            seen.add((group, mark))
            found.append(_score(list(mark), _best_pack(mark, sw, sh, kerf, rotate), group))
        if time.monotonic() > stop and len(found) > 8:
            break
    if not found or not found[0]["rects"]:
        return tuple(found)

    # If the best plan might still waste a sheet, try cutting one to three pieces
    # smaller so that they fit into leftover space.
    best = min(found, key=_by_sheets)
    area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in best["rects"])
    lowest = -(-area // (sw * sh))
    starts = sorted(found, key=_by_sheets)[:6]
    tries = 0
    while best["sheets"] > lowest and tries < 1500 and time.monotonic() < stop:
        tries += 1
        base = starts[tries % len(starts)]
        rects = list(base["rects"])
        for _ in range(rng.randint(1, 3)):
            i = rng.randrange(len(rects))
            x0, y0, x1, y1 = rects[i]
            other = rects[rng.randrange(len(rects))]
            across = rng.random() < 0.4                 # a horizontal joint is less neat
            length = y1 - y0 if across else x1 - x0
            limit = sh if across else sw
            used = other[3] - other[1] if across else other[2] - other[0]
            cut = rng.choice([length // 2, limit - used - kerf, length - (limit - used - kerf)])
            if cut < MIN_SPLIT or length - cut < MIN_SPLIT:
                continue
            rects[i:i + 1] = ([(x0, y0, x1, y0 + cut), (x0, y0 + cut, x1, y1)] if across
                              else [(x0, y0, x0 + cut, y1), (x0 + cut, y0, x1, y1)])
        if len(rects) == len(base["rects"]):
            continue
        rects.sort()
        packed = _best_pack(rects, sw, sh, kerf, rotate, _COMBOS[:8] + [base["combo"]])
        if packed[1][0] < best["sheets"]:
            best = _score(rects, packed, "refined")
            found.append(best)
            starts = [best] + starts[:3]
    return tuple(found)


# ------------------------------------------------------------------ public function
def solve(wall: dict, openings: list, sheet: dict, rules: dict | None = None,
          strategy: str = "fewest_sheets", seed: int = 0) -> dict:
    """Return a cutting PLAN in the shared SheetWise format."""
    if strategy not in _STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Use one of: {', '.join(_STRATEGIES)}.")
    W = _positive(wall.get("width"), "Wall width")
    H = _positive(wall.get("height"), "Wall height")
    sw = _positive(sheet.get("width"), "Sheet width")
    sh = _positive(sheet.get("height"), "Sheet height")
    kerf = _number(sheet.get("kerf", 0) or 0, "Blade thickness")
    if kerf < 0 or kerf >= min(sw, sh):
        raise ValueError("Blade thickness must be zero or more, and smaller than the sheet.")
    if min(W, H, sw, sh) < 1:
        raise ValueError("Wall and sheet sizes must be at least 1 inch.")
    if (W / sw) * (H / sh) > 150:
        raise ValueError("This wall needs too many sheets for one plan. Check the sizes, or split the wall.")
    rotate = bool(sheet.get("allow_rotation"))

    cleaned, notes = _clean_openings(openings, W, H)
    uW, uH = _u(W), _u(H)
    blocks, used_gaps = [], {}
    told = " ".join(str(w) for w in (rules or {}).get("warnings", []) or []).lower()
    for item in cleaned:
        gap = clearance_for(item["type"], rules)
        if gap:
            used_gaps[item["type"]] = gap
        elif gap is None and item["type"] in CHECK_GAP_TYPES and f"clearance found for {item['type']}" not in told:
            notes.append(f"No clearance is known for the {CHECK_GAP_TYPES[item['type']]}. "
                         "Check the safe gap by hand before cutting.")
        g = _u(gap or 0)
        x, y = _u(item["x"]), _u(item["y"])
        blocks.append((max(0, x - g), max(0, y - g),
                       min(uW, x + _u(item["width"]) + g), min(uH, y + _u(item["height"]) + g)))

    key = json.dumps([uW, uH, _u(sw), _u(sh), _u(kerf), rotate, sorted(set(blocks)), seed])
    groups, goal = _STRATEGIES[strategy]
    pool = [c for c in _candidates(key) if c["group"] in groups]
    best = min(pool, key=_by_joints if goal == "joints" else _by_sheets)

    # Number pieces from left to right, bottom to top.
    pieces = []
    order = sorted(range(len(best["rects"])), key=lambda i: best["rects"][i][:2])
    for number, i in enumerate(order, start=1):
        x0, y0, x1, y1 = best["rects"][i]
        sheet_no, sx, sy, turned = best["places"][i]
        pieces.append({"id": f"P{number}", "wall_x": _inch(x0), "wall_y": _inch(y0),
                       "width": _inch(x1 - x0), "height": _inch(y1 - y0), "sheet_no": sheet_no,
                       "sheet_x": _inch(sx), "sheet_y": _inch(sy), "rotated": turned})

    needed = best["sheets"]
    sheet_area = sw * sh
    used = sum(p["width"] * p["height"] for p in pieces)
    rough = math.ceil(round(W / sw, 9)) * math.ceil(round(H / sh, 9))
    if not pieces:
        notes.append("The openings cover the whole wall, so no sheet is needed.")
    elif needed == rough:
        notes.append("This wall gives no sheet saving over covering it with full sheets, because sheets are sold whole.")
    elif needed > rough:
        notes.append("This plan needs more sheets than covering the wall with full sheets, because of the gaps lost to the blade. "
                     "Covering the wall with full sheets is better here.")
    if best["narrow"]:
        notes.append(f"{best['narrow']} piece(s) are thinner than 2 inches. Cut them slowly and carefully.")
    if rotate and any(p["rotated"] for p in pieces):
        notes.append("Some pieces are turned sideways on the sheet. Only do this if the sheet has no pattern direction.")
    return {
        "wall": {"width": _inch(uW), "height": _inch(uH)},
        "sheet": {"material": str(sheet.get("material", "PVC")), "width": _inch(_u(sw)), "height": _inch(_u(sh)),
                  "kerf": _inch(_u(kerf)), "allow_rotation": rotate},
        "openings": cleaned,
        "pieces": pieces,
        "sheets_needed": needed,
        "rough_sheets": rough,
        "used_area": round(used, 2),
        "waste_area": round(needed * sheet_area - used, 2),
        "waste_percent": round(100 * (needed * sheet_area - used) / (needed * sheet_area), 1) if needed else 0.0,
        "rough_waste_percent": round(100 * (rough * sheet_area - used) / (rough * sheet_area), 1),
        "notes": list(dict.fromkeys(notes)),
        "strategy": strategy,
        "clearances_used": used_gaps,
        "joint_length": _inch(best["joints"]),
        "biggest_leftover": round(best["leftover"] / UNIT / UNIT, 1),
    }
