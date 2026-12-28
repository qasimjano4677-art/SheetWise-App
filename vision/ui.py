"""Streamlit UI for selecting a wall, detecting openings, and confirming dimensions."""
from __future__ import annotations

import math
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
from streamlit_image_coordinates import streamlit_image_coordinates

from vision.agent import detect_openings
from vision.photo import load_photo, photo_notes, straighten
from ui.drawings import SHORT, show
from ui.lang import choice_key, message, t, urdu

_FONT = ImageFont.load_default(size=30)
_COLUMNS = ["type", "x", "y", "width", "height"]
_STOP, _TAPE, _INK = "#C8372A", "#FFC928", "#17233B"
_TYPES = ["door", "window", "ac", "switchboard", "rack", "beam", "other"]


def _ordered_corners(points: list[tuple[float, float]]):
    """Return TL, TR, BR, BL or None when points do not form a valid convex quad."""
    if len(points) != 4:
        return None
    pts = [(float(x), float(y)) for x, y in points]
    if len(set((round(x, 2), round(y, 2)) for x, y in pts)) != 4:
        return None
    sums = [x + y for x, y in pts]
    diffs = [x - y for x, y in pts]
    ordered = [pts[sums.index(min(sums))], pts[diffs.index(max(diffs))],
               pts[sums.index(max(sums))], pts[diffs.index(min(diffs))]]
    # Convexity and non-trivial area check.
    cross = []
    for i in range(4):
        a, b, c = ordered[i], ordered[(i + 1) % 4], ordered[(i + 2) % 4]
        cross.append((b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0]))
    if any(abs(v) < 1 for v in cross) or not (all(v > 0 for v in cross) or all(v < 0 for v in cross)):
        return None
    area = abs(sum(ordered[i][0]*ordered[(i+1)%4][1] - ordered[(i+1)%4][0]*ordered[i][1]
                   for i in range(4))) / 2
    return ordered if area >= 100 else None


def _draw_wall(image: Image.Image, rows: pd.DataFrame, wall: dict) -> Image.Image:
    result = image.copy().convert("RGB")
    draw = ImageDraw.Draw(result)
    W, H = float(wall["width"]), float(wall["height"])
    for index, (_, row) in enumerate(rows.iterrows()):
        try:
            x, y, w, h = [float(row[k]) for k in ("x", "y", "width", "height")]
            if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
                continue
            left = int(round(x / W * result.width))
            right = int(round((x + w) / W * result.width))
            top = int(round((H - y - h) / H * result.height))
            bottom = int(round((H - y) / H * result.height))
            draw.rectangle((left, top, right, bottom), outline=_STOP, width=max(3, result.width // 250))
            name = f"{index + 1}. {SHORT.get(str(row['type']), 'Other')}"
            # Only the number, if the name is wider than the box or in Urdu (which cannot be drawn on a photo).
            if urdu() or draw.textlength(name, font=_FONT) + 20 > right - left:
                name = str(index + 1)
            box = draw.textbbox((left + 10, top + 8), name, font=_FONT)
            draw.rectangle((left, top, box[2] + 10, box[3] + 10), fill=_STOP)
            draw.text((left + 10, top + 8), name, fill="white", font=_FONT)
        except (KeyError, TypeError, ValueError):
            continue
    return result


def _empty_rows() -> pd.DataFrame:
    return pd.DataFrame({"type": pd.Series(dtype="str"),
                         **{k: pd.Series(dtype="float") for k in _COLUMNS[1:]}})


def _set_rows(rows: pd.DataFrame, confidence: list[float]) -> None:
    """Load new rows into the table. A new key makes Streamlit forget the old edits."""
    st.session_state.vision_rows = rows
    st.session_state.vision_ai_confidence = confidence
    st.session_state.vision_editor_version = st.session_state.get("vision_editor_version", 0) + 1
    st.session_state.pop("vision_confirmed", None)


def _restart_corners() -> None:
    for key in ("vision_straight", "vision_confirmed", "vision_questions"):
        st.session_state.pop(key, None)
    st.session_state.vision_corners = []
    st.session_state.vision_click_version = st.session_state.get("vision_click_version", 0) + 1
    _set_rows(_empty_rows(), [])


def _new_photo() -> None:
    for key in ("vision_photo", "vision_photo_hash"):
        st.session_state.pop(key, None)
    st.session_state.vision_upload_version = st.session_state.get("vision_upload_version", 0) + 1
    _restart_corners()


def _get_photo() -> Image.Image | None:
    """Show the upload boxes until there is a photo, then keep it."""
    if "vision_photo" in st.session_state:
        return st.session_state.vision_photo
    version = st.session_state.get("vision_upload_version", 0)
    how = st.radio(t("Photo"), ["Upload a photo", "Use the camera"], horizontal=True, format_func=t,
                   key=choice_key("vision_source"), label_visibility="collapsed")
    if how == "Upload a photo":
        source = st.file_uploader(t("Upload a wall photo"), type=["jpg", "jpeg", "png"],
                                  key=f"vision_upload_{version}")
    else:
        source = st.camera_input(t("Take a photo"), key=f"vision_camera_{version}")
    if source is None:
        st.info(t("Stand back so that all 4 corners of the wall are in the photo."))
        return None
    try:
        photo = load_photo(source.getvalue())
    except Exception as exc:
        st.error(t("Could not read this photo: {error}", error=exc))
        return None
    _restart_corners()
    st.session_state.vision_photo = photo
    st.rerun()


def _mark_corners(photo: Image.Image) -> None:
    corners = st.session_state.vision_corners
    labels = ["top-left", "top-right", "bottom-right", "bottom-left"]
    dots = "".join(
        f'<circle cx="{x}" cy="{y}" r="{7 if i == len(corners) else 4.5}" fill="{_TAPE if i <= len(corners) else "#5B6A88"}"/>'
        for i, (x, y) in enumerate([(9, 9), (53, 9), (53, 37), (9, 37)]))
    show(f'<div class="sw-corner"><svg viewBox="0 0 62 46" aria-hidden="true"><rect x="9" y="9" width="44" height="28" '
         f'fill="none" stroke="#8FA0C4" stroke-width="2"/>{dots}</svg><p>'
         + t("Tap the <b>{corner}</b> corner of the wall ({n} of 4)", corner=t(labels[len(corners)]), n=len(corners) + 1)
         + "</p></div>")
    overlay = photo.copy()
    draw = ImageDraw.Draw(overlay)
    size = max(24, max(photo.size) // 55)
    if len(corners) > 1:
        draw.line(corners, fill=_TAPE, width=max(4, size // 3))
    for i, (x, y) in enumerate(corners, start=1):
        draw.ellipse((x - size, y - size, x + size, y + size), fill=_TAPE, outline=_INK, width=4)
        draw.text((x, y), str(i), fill=_INK, font=_FONT, anchor="mm")
    # A tall phone photo is shown narrower, so that it fits the screen.
    with st.container(width=760 if photo.width >= photo.height else 460):
        click = streamlit_image_coordinates(
            overlay, width="stretch", image_format="JPEG", cursor="crosshair",
            key=f"vision_corner_{st.session_state.get('vision_click_version', 0)}")
    if click and click.get("width") and click.get("height"):
        # The photo may be shown smaller than it is, so convert back to real pixels.
        corners.append((click["x"] * photo.width / click["width"], click["y"] * photo.height / click["height"]))
        st.session_state.vision_click_version = st.session_state.get("vision_click_version", 0) + 1
        st.rerun()


def _rows_ok(rows: pd.DataFrame, wall_w: float, wall_h: float) -> bool:
    for _, row in rows.iterrows():
        try:
            x, y, w, h = [float(row[k]) for k in ("x", "y", "width", "height")]
        except (TypeError, ValueError):
            return False
        if not all(math.isfinite(v) for v in (x, y, w, h)) or x < 0 or y < 0 or w <= 0 or h <= 0:
            return False
        if x + w > wall_w + 1e-6 or y + h > wall_h + 1e-6 or str(row["type"]) not in _TYPES:
            return False
    return True


def openings_editor(rows: pd.DataFrame, key: str) -> pd.DataFrame:
    """The table used to add, change and delete openings."""
    number = lambda label, tip: st.column_config.NumberColumn(
        t(label), min_value=0.0, step=0.125, required=True, help=t(tip), format="%g")
    return st.data_editor(
        rows, key=key, num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "type": st.column_config.SelectboxColumn(t("Type"), options=_TYPES, required=True,
                                                     help=t("Beam also means a ceiling design that comes down over the wall."),
                                                     format_func=lambda kind: t(SHORT.get(kind, "Other"))),
            "x": number("From left", "Distance from the wall's left edge, in inches"),
            "y": number("From floor", "Distance from the floor, in inches. A door is usually 0."),
            "width": number("Width", "Width of the opening, in inches"),
            "height": number("Height", "Height of the opening, in inches"),
        },
    )


def beams_joined(rows: pd.DataFrame, wall_w: float, wall_h: float) -> pd.DataFrame | None:
    """Two or more beams as one strip. Beams at the ceiling become a strip across the whole wall."""
    beams = rows[rows["type"] == "beam"]
    if len(beams) < 2 or not _rows_ok(beams, wall_w, wall_h):
        return None
    left, floor = beams["x"].min(), beams["y"].min()
    right, top = (beams["x"] + beams["width"]).max(), (beams["y"] + beams["height"]).max()
    if top >= wall_h - 6:
        left, right, top = 0.0, wall_w, wall_h
    strip = pd.DataFrame([{"type": "beam", "x": left, "y": floor, "width": right - left, "height": top - floor}])
    return pd.concat([rows[rows["type"] != "beam"], strip], ignore_index=True)


def to_openings(rows: pd.DataFrame, confidence: list[float] | None = None) -> list[dict]:
    """Turn the table into confirmed openings in the shared format."""
    confidence = confidence or []
    openings = []
    for index, (label, row) in enumerate(rows.iterrows(), start=1):
        known = isinstance(label, int) and 0 <= label < len(confidence)
        openings.append({"id": f"O{index}", "type": str(row["type"]),
                         **{k: float(row[k]) for k in ("x", "y", "width", "height")},
                         "confidence": float(confidence[label]) if known else 1.0, "confirmed": True})
    return openings


def render_vision(wall: dict) -> list | None:
    """Show the whole photo screen. Returns the openings once the user has confirmed them."""
    wall_w, wall_h = float(wall.get("width", 0)), float(wall.get("height", 0))
    if wall_w <= 0 or wall_h <= 0:
        st.error("Enter a wall width and height above zero before starting.")
        return None
    photo = _get_photo()
    if photo is None:
        return None
    st.session_state.setdefault("vision_corners", [])

    left, right, _ = st.columns([1.2, 1.2, 1.6])
    left.button(t("Mark corners again"), key="vision_restart", on_click=_restart_corners,
                disabled=not st.session_state.vision_corners, width="stretch", icon=":material/restart_alt:")
    right.button(t("Use another photo"), key="vision_new_photo", on_click=_new_photo, width="stretch",
                 icon=":material/image:")

    if len(st.session_state.vision_corners) < 4:
        _mark_corners(photo)
        return None
    ordered = _ordered_corners(st.session_state.vision_corners)
    if ordered is None:
        st.error(t("Those 4 points do not make a proper wall shape. Press **Mark corners again**."))
        return None

    # Straighten again if the user changes the wall size.
    if st.session_state.get("vision_wall") != (wall_w, wall_h) or "vision_straight" not in st.session_state:
        st.session_state.vision_straight = straighten(photo, ordered, wall)
        st.session_state.vision_photo_notes = photo_notes(photo, ordered, wall)
        st.session_state.vision_wall = (wall_w, wall_h)
    straight = st.session_state.vision_straight
    for note in st.session_state.get("vision_photo_notes") or []:
        st.warning(message(note))

    picture, form = st.columns([1.1, 1], gap="large")
    with form:
        return _confirm_openings(straight, wall, picture)


def _confirm_openings(straight: Image.Image, wall: dict, picture) -> list | None:
    """AI detection, the table and the confirm button, next to the picture of the wall."""
    wall_w, wall_h = float(wall["width"]), float(wall["height"])
    with picture, st.container(key="wall_photo"):
        photo_place = st.empty()
    if st.button(t("Find openings with AI"), key="vision_find_openings", type="primary", icon=":material/search:"):
        with photo_place.container():
            st.image(straight, width="stretch")
            st.html('<span class="sw-scanning"></span>')            # style.css moves a light over the photo
        with st.spinner(t("Looking for doors, windows, shelves, beams and more...")):
            result = detect_openings(straight, wall)
        if result["openings"]:
            _set_rows(pd.DataFrame([{k: item[k] for k in _COLUMNS} for item in result["openings"]]),
                      [item["confidence"] for item in result["openings"]])
        st.session_state.vision_questions = result["questions"] or (
            [] if result["openings"] else ["AI found no openings. Add any that it missed in the table."])
    for question in st.session_state.get("vision_questions") or []:
        st.warning(message(question))

    if "vision_rows" not in st.session_state:
        _set_rows(_empty_rows(), [])
    edited = openings_editor(st.session_state.vision_rows,
                             f"vision_editor_{st.session_state.vision_editor_version}")
    with photo_place.container():
        st.image(_draw_wall(straight, edited, wall), width="stretch",
                 caption=t("Your wall, straightened. Red boxes need no sheet."))
        st.html("<span></span>")                                    # replaces the moving light
    if beams_joined(edited, wall_w, wall_h) is not None:
        st.button(t("Stop the sheets below the beams"), key="vision_join", icon=":material/horizontal_rule:",
                  on_click=lambda: _set_rows(beams_joined(edited, wall_w, wall_h), []),
                  help=t("One straight cut below all the beams needs far fewer pieces than cutting around each one."))
    st.info(t("AI sizes are estimates. Measure each opening with a tape and correct the numbers before you confirm."))

    if not _rows_ok(edited, wall_w, wall_h):
        st.error(t("Every opening needs a type and a size above zero, and must fit inside the wall."))
        return None
    openings = to_openings(edited, st.session_state.get("vision_ai_confidence"))
    if not openings:
        st.info(t("No openings yet. Press **Find openings with AI**, or add at least one row in the table."))
    if st.button(t("Confirm openings"), key="vision_confirm", disabled=not openings, icon=":material/check:"):
        st.session_state.vision_confirmed = openings
    if not openings or st.session_state.get("vision_confirmed") != openings:
        return None                     # not confirmed yet, or changed since then
    st.success(t("{n} opening(s) confirmed.", n=len(openings)))
    return openings
