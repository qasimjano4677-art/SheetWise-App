"""The photo screen: choose a photo, tap the wall's corners, let the AI look, then check its boxes."""
from __future__ import annotations

from html import escape

import streamlit as st
from PIL import Image, ImageDraw, ImageFont
from streamlit_image_coordinates import streamlit_image_coordinates

from ui.drawings import SHORT, good_photo, show
from ui.lang import choice_key, message, t, urdu
from vision import items as things
from vision.agent import detect_openings
from vision.photo import load_photo, photo_notes, straighten

_FONT = ImageFont.load_default(size=30)
_STOP, _TAPE, _INK = "#C8372A", "#FFC928", "#17233B"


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


def _arrow(draw: ImageDraw.ImageDraw, a: tuple[int, int], b: tuple[int, int], text: str, size: tuple[int, int]) -> None:
    """A measuring line with its size, drawn on the photo."""
    draw.line((a, b), fill=_INK, width=9)
    draw.line((a, b), fill=_TAPE, width=5)
    for x, y in (a, b):
        draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill=_TAPE, outline=_INK, width=2)
    x, y = (a[0] + b[0]) // 2, (a[1] + b[1]) // 2
    half = draw.textlength(text, font=_FONT) / 2 + 8
    x, y = min(max(x, half), size[0] - half), min(max(y, 22), size[1] - 22)
    draw.rectangle((x - half, y - 20, x + half, y + 20), fill=_TAPE)
    draw.text((x, y), text, fill=_INK, font=_FONT, anchor="mm")


def draw_boxes(image: Image.Image, boxes: list[dict], wall: dict, chosen: dict | None = None) -> Image.Image:
    """The straightened photo with a red box on each thing. The picked one is yellow and shows its distances."""
    result = image.copy().convert("RGB")
    draw = ImageDraw.Draw(result)
    W, H = float(wall["width"]), float(wall["height"])
    line = max(4, result.width // 250)
    for number, c in sorted(enumerate(boxes, start=1), key=lambda pair: pair[1] is chosen):
        left, right = (round(v / W * result.width) for v in (c["x"], c["x"] + c["width"]))
        top, bottom = (round((H - v) / H * result.height) for v in (c["y"] + c["height"], c["y"]))
        if right <= left or bottom < top or c["width"] <= 0 or c["height"] <= 0:
            continue
        on = c is chosen
        back, ink = (_TAPE, _INK) if on else (_STOP, "white")
        draw.rectangle((left, top, right, max(bottom, top + line)), outline=back, width=line * 2 if on else line)
        if on:
            middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
            if c["x"] > 1:
                _arrow(draw, (0, middle_y), (left, middle_y), f"{c['x']:g}", result.size)
            if c["y"] > 1:
                _arrow(draw, (middle_x, bottom), (middle_x, result.height), f"{c['y']:g}", result.size)
        text = f"{number}. {SHORT.get(c['type'], 'Other')}"
        # Only the number, if the name is wider than the box or in Urdu (which cannot be drawn on a photo).
        if urdu() or draw.textlength(text, font=_FONT) + 20 > right - left:
            text = str(number)
        # On a thin thing, such as a shelf, the label goes above it so that it does not hide it.
        y = top if bottom - top >= 90 else top - 46 if top >= 46 else bottom
        draw.rectangle((left, y, left + draw.textlength(text, font=_FONT) + 20, y + 46), fill=back)
        draw.text((left + 10, y + 6), text, fill=ink, font=_FONT)
    return result


def _restart_corners() -> None:
    for key in ("vision_straight", "vision_questions", "vision_look", "vision_adding", "vision_tap"):
        st.session_state.pop(key, None)
    st.session_state.vision_corners = []
    st.session_state.vision_click_version = st.session_state.get("vision_click_version", 0) + 1
    things.load("photo", [])


def _new_photo() -> None:
    for key in ("vision_photo", "vision_wall"):
        st.session_state.pop(key, None)
    st.session_state.vision_upload_version = st.session_state.get("vision_upload_version", 0) + 1
    _restart_corners()


def _get_photo() -> Image.Image | None:
    """Show the upload box until there is a photo, then keep it."""
    if "vision_photo" in st.session_state:
        return st.session_state.vision_photo
    version = st.session_state.get("vision_upload_version", 0)
    form, tips = st.columns([1.2, 1], gap="large")
    with tips:
        show(f'<div class="sw-tips">{good_photo()}<p class="sw-cap">{t("A good photo")}</p><ul>'
             + "".join(f"<li>{t(tip)}</li>" for tip in ("Show the whole wall, with all 4 corners.",
                                                        "Stand in front of its middle.", "Turn the lights on.")) + "</ul></div>")
    with form:
        how = st.radio(t("Photo"), ["Upload a photo", "Use the camera"], horizontal=True, format_func=t,
                       key=choice_key("vision_source"), label_visibility="collapsed")
        if how == "Upload a photo":
            source = st.file_uploader(t("Upload a wall photo"), type=["jpg", "jpeg", "png"],
                                      key=f"vision_upload_{version}")
        else:
            source = st.camera_input(t("Take a photo"), key=f"vision_camera_{version}")
        if source is None:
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
        st.session_state.vision_look = len(corners) == 4        # the AI starts by itself after the last corner
        st.rerun()


def render_vision(wall: dict, tools=None) -> list | None:
    """Show the whole photo screen. Returns the things on the wall, or None while something is missing.

    tools is an optional place for the two small buttons above the photo.
    """
    size = (float(wall.get("width", 0)), float(wall.get("height", 0)))
    if min(size) <= 0:
        st.error(t("Enter the wall's width and height to continue."))
        return None
    photo = _get_photo()
    if photo is None:
        return None
    state = st.session_state
    state.setdefault("vision_corners", [])
    with tools or st.container(horizontal=True, gap="medium"):
        if state.vision_corners:
            st.button(t("Mark corners again"), key="vision_restart", on_click=_restart_corners, type="tertiary",
                      icon=":material/restart_alt:")
        st.button(t("Use another photo"), key="vision_new_photo", on_click=_new_photo, type="tertiary", icon=":material/image:")

    if len(state.vision_corners) < 4:
        _mark_corners(photo)
        return None
    ordered = _ordered_corners(state.vision_corners)
    if ordered is None:
        st.error(t("Those 4 points do not make a proper wall shape. Press **Mark corners again**."))
        return None
    # Straighten again if the user changes the wall size.
    if state.get("vision_wall") != size or "vision_straight" not in state:
        if "vision_straight" in state and state.get("vision_wall"):
            things.follow_wall("photo", state.vision_wall, size)
        state.vision_straight = straighten(photo, ordered, wall)
        state.vision_photo_notes = photo_notes(photo, ordered, wall)
        state.vision_wall = size
    if state.get("vision_look"):
        _look(wall)
    return _check(wall)


def _look(wall: dict) -> None:
    """The AI looks at the wall, while a light moves over the photo."""
    state = st.session_state
    with st.container(key="wall_photo"):
        st.image(state.vision_straight, width="stretch")
        st.html('<span class="sw-scanning"></span>')            # style.css moves a light over the photo
    with st.spinner(t("Looking for doors, windows, mirrors, shelves and more. This takes a few seconds...")):
        result = detect_openings(state.vision_straight, wall)
    state.vision_look = False
    if result["openings"]:
        things.load("photo", result["openings"])
    state.vision_questions = result["questions"] or (
        [] if result["openings"] else ["AI found nothing on this wall. Add anything that it missed."])
    st.rerun()


def _look_again() -> None:
    st.session_state.vision_look = True


def _start_adding(kind: str) -> None:
    st.session_state.vision_adding = {"type": kind, "from": None}
    things.pick("photo", None)


def _stop_adding() -> None:
    st.session_state.pop("vision_adding", None)


def tapped(x: float, y: float, wall: dict) -> None:
    """A tap on the photo, in wall inches from the bottom-left: mark a new thing, or pick the one under the finger."""
    state = st.session_state
    adding = state.get("vision_adding")
    if adding and adding["from"] is None:
        state.vision_adding = {**adding, "from": (x, y)}
        return
    if adding:
        (x0, y0), half = adding["from"], lambda v: round(v * 2) / 2
        left, floor = half(min(x, x0)), half(min(y, y0))
        width, height = max(1.0, half(abs(x - x0))), max(1.0, half(abs(y - y0)))    # a shelf can be very thin
        width, height = min(width, wall["width"]), min(height, wall["height"])
        things.add("photo", adding["type"], (min(left, wall["width"] - width), min(floor, wall["height"] - height), width, height))
        _stop_adding()
        return
    near = 0.015 * max(wall["width"], wall["height"])
    under = [c for c in things.items("photo") if c["x"] - near <= x <= c["x"] + c["width"] + near
             and c["y"] - near <= y <= c["y"] + c["height"] + near]
    things.pick("photo", min(under, key=lambda c: c["width"] * c["height"])["id"] if under else None)


def _photo_with_boxes(wall: dict) -> None:
    state = st.session_state
    adding = state.get("vision_adding")
    picture = draw_boxes(state.vision_straight, things.items("photo"), wall, things.picked("photo"))
    if adding and adding["from"]:
        x, y = adding["from"][0] / wall["width"] * picture.width, (1 - adding["from"][1] / wall["height"]) * picture.height
        ImageDraw.Draw(picture).ellipse((x - 16, y - 16, x + 16, y + 16), fill=_TAPE, outline=_INK, width=4)
    picture.thumbnail((1200, 1200))
    with st.container(key="wall_photo"):
        tap = streamlit_image_coordinates(picture, width="stretch", image_format="JPEG", key="vision_tap_photo",
                                          cursor="crosshair" if adding else "pointer")
    if tap and tap.get("width") and tap.get("height") and tap.get("unix_time") != state.get("vision_tap"):
        state.vision_tap = tap["unix_time"]
        tapped(tap["x"] / tap["width"] * wall["width"], (1 - tap["y"] / tap["height"]) * wall["height"], wall)
        st.rerun()


def _check(wall: dict) -> list | None:
    """The boxes on the photo, next to the list of things."""
    state = st.session_state
    found, adding = things.items("photo"), state.get("vision_adding")
    picture, side = st.columns([1.35, 1], gap="large")
    with picture:
        if adding:
            label = t(SHORT[adding["type"]])
            say = (t("Adding: <b>{name}</b>. Tap one corner of it on the photo.", name=label) if adding["from"] is None else
                   t("Now tap the <b>opposite corner</b> of it."))
            show(f'<div class="sw-corner"><p>{say}</p></div>')
        _photo_with_boxes(wall)
    with side:
        if adding:
            st.button(t("Cancel"), key="vision_cancel", on_click=_stop_adding, icon=":material/close:")
            return None
        st.html(f'<h3 class="sw-side">{t("{n} found on your wall", n=len(found)) if found else t("Nothing marked yet")}</h3>'
                f'<p class="sw-lead">{t("Tap a box on the photo, or a name here, to check its size.") if found else t("Let the AI look again, or add things yourself.")}</p>')
        things.item_list("photo")
        things.item_panel("photo", wall)
        with st.container(horizontal=True, gap="small"):
            with st.popover(t("Add something it missed"), icon=":material/add:"):
                st.write(t("What did it miss?"))
                things.type_buttons("photo", _start_adding)
            st.button(t("Look again with AI"), key="vision_again", on_click=_look_again, icon=":material/search:")
        joined = things.beams_joined(found, wall["width"], wall["height"])
        if joined:
            st.button(t("Stop the sheets below the beams"), key="vision_join", icon=":material/horizontal_rule:",
                      on_click=things.load, args=("photo", joined),
                      help=t("One straight cut below all the beams needs far fewer pieces than cutting around each one."))
    with picture:
        notes = [message(n) for n in [*(state.get("vision_photo_notes") or []), *(state.get("vision_questions") or [])]]
        if notes:
            st.html(f'<div class="sw-warn"><p>{t("Please check")}</p><ul>'
                    + "".join(f"<li>{escape(n)}</li>" for n in dict.fromkeys(notes)) + "</ul></div>")
    wrong = things.problems("photo", wall)
    for text in wrong:
        side.error(text)
    return things.to_openings("photo") if found and not wrong else None
