"""General rules that turn rough AI boxes into sizes that make sense on a real wall.

Nothing here knows about one special photo. The rules are true for any wall: repeated things have the
same size, doors stand on the floor, and a strip thinner than 2 inches beside an edge cannot be cut.
"""
from __future__ import annotations

from statistics import median

# How different two sizes may be and still count as "the same": (share of the size, inches).
# Things that stick out also show their side in a photo, so they vary more.
_SAME = {"beam": (0.6, 3.0), "ac": (0.15, 3.0), "rack": (0.12, 3.0), "switchboard": (0.2, 1.5),
         "window": (0.07, 2.5), "mirror": (0.07, 2.5), "door": (0.07, 2.5), "other": (0.1, 2.0)}
_NAMES = {"beam": "beams", "ac": "ACs", "rack": "shelves", "switchboard": "switchboards", "window": "windows", "mirror": "mirrors",
          "door": "doors", "other": "items"}
EDGE = 2.0              # inches: the thinnest strip worth cutting
DOOR_HEIGHTS = (70, 110)


def _half(value: float) -> float:
    return round(value * 2) / 2


def _close(a: float, b: float, kind: str) -> bool:
    share, inches = _SAME.get(kind, _SAME["other"])
    return abs(a - b) <= max(inches, share * min(a, b))


def _families(items: list[dict], kind: str) -> list[list[dict]]:
    """Groups of the same kind and nearly the same size. Really different sizes stay apart."""
    families: list[list[dict]] = []
    for item in sorted(items, key=lambda c: c["width"] * c["height"]):
        for family in families:
            if all(_close(item[k], median(c[k] for c in family), kind) for k in ("width", "height")):
                family.append(item)
                break
        else:
            families.append([item])
    return families


def _align(family: list[dict], key: str, reach: float) -> None:
    """Things standing in one line, but measured slightly apart, get the same position."""
    line: list[dict] = []
    for item in sorted(family, key=lambda c: c[key]) + [None]:
        if line and (item is None or item[key] - line[-1][key] > reach):
            if len(line) > 1:
                value = _half(median(c[key] for c in line))
                for c in line:
                    c[key] = value
            line = []
        if item is not None:
            line.append(item)


def _same_size(found: list[dict], wall_w: float, wall_h: float) -> list[str]:
    notes = []
    for kind in dict.fromkeys(c["type"] for c in found):
        for family in _families([c for c in found if c["type"] == kind], kind):
            if len(family) < 2:
                continue
            width, height = (_half(median(c[k] for c in family)) for k in ("width", "height"))
            changed = any(abs(c["width"] - width) > 1 or abs(c["height"] - height) > 1 for c in family)
            for c in family:
                middle_x, middle_y = c["x"] + c["width"] / 2, c["y"] + c["height"] / 2
                top, on_floor = c["y"] + c["height"], c["y"] < EDGE
                c["x"] = _half(min(max(0.0, middle_x - width / 2), wall_w - width))
                if kind == "beam" or top > wall_h - EDGE:       # hangs from the top
                    c["y"] = _half(min(top, wall_h) - height)
                elif on_floor:
                    c["y"] = 0.0
                else:
                    c["y"] = _half(min(max(0.0, middle_y - height / 2), wall_h - height))
                c["width"], c["height"], c["_family"] = width, height, True
            _align(family, "y", 2.5)
            _align(family, "x", 1.5)
            if changed:
                notes.append(f"{len(family)} {_NAMES.get(kind, 'items')} look the same, so all of them are set to {width:g} × "
                             f"{height:g} in. Measure one and correct the size if needed.")
    return notes


def _to_edges(found: list[dict], wall_w: float, wall_h: float) -> None:
    """Close gaps too thin to cover with a sheet, between a box and the edge of the wall."""
    for c in found:
        right, top = wall_w - c["x"] - c["width"], wall_h - c["y"] - c["height"]
        floor = 4.0 if c["type"] == "door" else EDGE
        keep = c.pop("_family", False)                          # move it, so that equal things stay equal
        if 0 < c["x"] < EDGE:
            c["width"] += 0 if keep else c["x"]
            c["x"] = 0.0
        elif 0 < right < EDGE:
            c["width"] += 0 if keep else right
            c["x"] += right if keep else 0
        if 0 < c["y"] < floor:
            c["height"] += 0 if keep else c["y"]
            c["y"] = 0.0
        elif 0 < top < (3.0 if c["type"] == "beam" else EDGE):
            c["height"] += 0 if keep else top
            c["y"] += top if keep else 0


def _doubts(found: list[dict], wall_w: float, wall_h: float) -> list[str]:
    """Sizes that are unusual enough to look at again. They are often caused by a wrong wall size."""
    notes = []
    for c in found:
        if c["type"] != "door":
            continue
        if c["y"] > 0:
            notes.append(f"A door is {c['y']:g} in above the floor. Check whether the photo shows the floor line.")
        elif not DOOR_HEIGHTS[0] <= c["height"] <= DOOR_HEIGHTS[1]:
            notes.append(f"A door is {c['height']:g} in high, but most doors are 78 to 84 in. "
                         "Check the wall's width and height, and the 4 corners.")
    if sum(c["width"] * c["height"] for c in found) > 0.85 * wall_w * wall_h:
        notes.append("The boxes cover almost the whole wall. Check that none of them is too big.")
    return notes


def tidy(found: list[dict], wall_w: float, wall_h: float) -> list[str]:
    """Correct the boxes in place. Returns notes that tell the user what changed or looks wrong."""
    notes = _same_size(found, wall_w, wall_h)
    _to_edges(found, wall_w, wall_h)
    return notes + _doubts(found, wall_w, wall_h)
