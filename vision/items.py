"""The list of things on the wall: add, pick, change and remove them.

Used for a photo and for typed sizes. The list is plain data in the session, so it is kept when the
user moves between steps or changes the language.
"""
from __future__ import annotations

import math

import streamlit as st

from ui.drawings import SHORT
from ui.lang import t, urdu

FIELDS = ("x", "y", "width", "height")
ICONS = {"door": "door_front", "window": "window", "mirror": "crop_portrait", "ac": "mode_cool", "switchboard": "outlet",
         "rack": "shelves", "beam": "horizontal_rule", "other": "category"}
# Usual sizes in inches: width, height, distance from the floor (None = at the top of the wall).
USUAL = {"door": (36, 84, 0), "window": (48, 48, 36), "mirror": (36, 48, 36), "ac": (36, 12, None), "switchboard": (8, 5, 48),
         "rack": (36, 2, 54), "beam": (8, 10, None), "other": (12, 12, 36)}


def items(where: str) -> list[dict]:
    return st.session_state.setdefault(f"items_{where}", [])


def _new_id() -> int:
    st.session_state.item_count = st.session_state.get("item_count", 0) + 1
    return st.session_state.item_count


def load(where: str, boxes: list[dict]) -> None:
    """Replace the whole list."""
    st.session_state[f"items_{where}"] = [
        {"id": _new_id(), "type": b["type"], **{k: float(b[k]) for k in FIELDS},
         "confidence": float(b.get("confidence", 1.0)), "edited": bool(b.get("edited", False))} for b in boxes]
    pick(where, None)


def pick(where: str, item_id: int | None) -> None:
    st.session_state[f"picked_{where}"] = item_id


def picked(where: str) -> dict | None:
    chosen = st.session_state.get(f"picked_{where}")
    return next((c for c in items(where) if c["id"] == chosen), None)


def add(where: str, kind: str, box: tuple[float, float, float, float]) -> None:
    item = {"id": _new_id(), "type": kind, **dict(zip(FIELDS, map(float, box))), "confidence": 1.0, "edited": True}
    items(where).append(item)
    pick(where, item["id"])


def add_usual(where: str, kind: str, wall: dict) -> None:
    """Add a thing with its usual size, in the first free place."""
    wall_w, wall_h = float(wall["width"]), float(wall["height"])
    width, height, floor = USUAL[kind]
    width, height = min(width, wall_w), min(height, wall_h)
    y = wall_h - height if floor is None else min(floor, wall_h - height)
    x, places = 0.0, [i * 6.0 for i in range(int((wall_w - width) // 6) + 1)]
    for place in places:
        if all(place + width <= c["x"] or c["x"] + c["width"] <= place or y + height <= c["y"] or c["y"] + c["height"] <= y
               for c in items(where)):
            x = place
            break
    add(where, kind, (x, y, width, height))


def name(item: dict, number: int) -> str:
    return f"{number}. {t(SHORT.get(item['type'], 'Other'))}"


def problems(where: str, wall: dict) -> list[str]:
    """Why the list cannot be used yet. Empty when everything is fine."""
    found = []
    for n, c in enumerate(items(where), start=1):
        values = [c[k] for k in FIELDS]
        if not all(math.isfinite(v) for v in values) or c["width"] <= 0 or c["height"] <= 0 or min(values) < 0:
            found.append(t("{name}: the width and height must be above zero.", name=name(c, n)))
        elif c["x"] + c["width"] > wall["width"] + 1e-6 or c["y"] + c["height"] > wall["height"] + 1e-6:
            found.append(t("{name} goes past the edge of the wall. Make it smaller or move it.", name=name(c, n)))
    return found


def to_openings(where: str) -> list[dict]:
    """The list in the shared format that the cutting engine reads."""
    return [{"id": f"O{n}", "type": c["type"], **{k: float(c[k]) for k in FIELDS},
             "confidence": c["confidence"], "confirmed": True} for n, c in enumerate(items(where), start=1)]


def follow_wall(where: str, old: tuple[float, float], new: tuple[float, float]) -> None:
    """The wall size was corrected: sizes read from the photo change with it, sizes typed by the user do not."""
    across, up = new[0] / old[0], new[1] / old[1]
    for c in items(where):
        if not c["edited"]:
            c.update(x=c["x"] * across, width=c["width"] * across, y=c["y"] * up, height=c["height"] * up)


def beams_joined(boxes: list[dict], wall_w: float, wall_h: float) -> list[dict] | None:
    """Two or more beams as one strip. Beams at the ceiling become a strip across the whole wall."""
    beams = [c for c in boxes if c["type"] == "beam"]
    if len(beams) < 2:
        return None
    left, floor = min(c["x"] for c in beams), min(c["y"] for c in beams)
    right, top = max(c["x"] + c["width"] for c in beams), max(c["y"] + c["height"] for c in beams)
    if top >= wall_h - 6:
        left, right, top = 0.0, wall_w, wall_h
    strip = {"type": "beam", "x": left, "y": floor, "width": right - left, "height": top - floor, "edited": True}
    return [c for c in boxes if c["type"] != "beam"] + [strip]


# ------------------------------------------------------------------ on the page
def type_buttons(where: str, press) -> None:
    """One button for each kind of thing."""
    with st.container(horizontal=True, key=f"kinds_{where}", gap="small"):
        for kind, label in SHORT.items():
            st.button(t(label), key=f"add_{where}_{kind}", icon=f":material/{ICONS[kind]}:", on_click=press, args=(kind,))


def _change(where: str, item_id: int, field: str, key: str) -> None:
    for c in items(where):
        if c["id"] == item_id:
            c[field] = st.session_state[key]
            c["edited"] = True


def _remove(where: str, item_id: int) -> None:
    items(where)[:] = [c for c in items(where) if c["id"] != item_id]
    pick(where, None)


def _copy(where: str, item: dict, wall: dict) -> None:
    """The same thing again, beside it or below it."""
    x, y = item["x"] + item["width"] + 4, item["y"]
    if x + item["width"] > wall["width"]:
        x, y = item["x"], item["y"] - item["height"] - 12
        if y < 0:
            y = min(item["y"] + item["height"] + 12, max(0.0, wall["height"] - item["height"]))
    add(where, item["type"], (x, y, item["width"], item["height"]))


def item_list(where: str) -> None:
    """A button for each thing on the wall. The picked one is dark."""
    chosen = picked(where)
    with st.container(horizontal=True, key=f"list_{where}", gap="small"):
        for n, c in enumerate(items(where), start=1):
            on = chosen is c
            st.button(name(c, n), key=f"pick_{where}_{c['id']}", type="primary" if on else "secondary",
                      icon=f":material/{ICONS.get(c['type'], 'category')}:", on_click=pick, args=(where, None if on else c["id"]))


def item_panel(where: str, wall: dict) -> None:
    """Change the picked thing."""
    c = picked(where)
    if c is None:
        return
    number = items(where).index(c) + 1
    with st.container(key=f"panel_item_{where}"):
        st.html(f'<p class="sw-item-title">{name(c, number)}</p>')
        key = f"it_{c['id']}_type{'_ur' if urdu() else ''}"
        st.selectbox(t("What is it?"), list(SHORT), index=list(SHORT).index(c["type"]), key=key,
                     format_func=lambda kind: t(SHORT[kind]), on_change=_change, args=(where, c["id"], "type", key))
        boxes = [("width", "Width (inches)", None), ("height", "Height (inches)", None),
                 ("x", "From the left wall edge", "Distance from the wall's left edge to this thing, in inches."),
                 ("y", "Up from the floor", "Distance from the floor to the bottom of this thing, in inches. A door is usually 0.")]
        for pair in (boxes[:2], boxes[2:]):
            for place, (field, label, tip) in zip(st.columns(2), pair):
                key = f"it_{c['id']}_{field}"
                place.number_input(t(label), min_value=0.0, value=float(c[field]), step=0.5, format="%g", key=key,
                                   help=t(tip) if tip else None, on_change=_change, args=(where, c["id"], field, key))
        with st.container(horizontal=True, gap="small"):
            st.button(t("Add another one like this"), key=f"copy_{c['id']}", icon=":material/content_copy:", on_click=_copy,
                      args=(where, c, wall))
            st.button(t("Remove"), key=f"remove_{c['id']}", icon=":material/delete:", on_click=_remove, args=(where, c["id"]))
