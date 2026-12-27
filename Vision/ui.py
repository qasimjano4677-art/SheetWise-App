"""Streamlit UI for selecting a wall, detecting openings, and confirming dimensions."""
from __future__ import annotations

import hashlib
import math
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw

from vision.agent import detect_openings
from vision.photo import load_photo, straighten

_TYPES = ["door", "window", "ac", "switchboard", "rack", "other"]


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
    for index, row in rows.iterrows():
        try:
            x, y, w, h = [float(row[k]) for k in ("x", "y", "width", "height")]
            if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
                continue
            left = int(round(x / W * result.width))
            right = int(round((x + w) / W * result.width))
            top = int(round((H - y - h) / H * result.height))
            bottom = int(round((H - y) / H * result.height))
            draw.rectangle((left, top, right, bottom), outline=(255, 40, 40), width=max(2, result.width // 500))
            draw.text((left + 4, top + 4), f"O{index+1}: {row['type']}", fill=(255, 40, 40), stroke_width=1, stroke_fill="white")
        except (KeyError, TypeError, ValueError):
            continue
    return result


def render_vision(wall: dict) -> list | None:
    """Render the complete Vision workflow; return confirmed openings or None."""
    st.header("SheetWise · Wall Vision")
    wall_w, wall_h = float(wall.get("width", 0)), float(wall.get("height", 0))
    if wall_w <= 0 or wall_h <= 0:
        st.error("Enter a wall width and height above zero before starting.")
        return None

    uploaded = st.file_uploader("Upload a wall photo", type=["jpg", "jpeg", "png"], key="vision_upload")
    camera = st.camera_input("Or take a photo", key="vision_camera")
    source = camera if camera is not None else uploaded
    if source is None:
        st.info("Upload a photo or take one with your phone camera to begin.")
        return None

    try:
        raw = source.getvalue()
        digest = hashlib.sha256(raw).hexdigest()
        if st.session_state.get("vision_photo_hash") != digest:
            photo = load_photo(raw)
            st.session_state.vision_photo_hash = digest
            st.session_state.vision_photo = photo
            for key in ("vision_corners", "vision_straight", "vision_rows", "vision_questions", "vision_confirmed"):
                st.session_state.pop(key, None)
            st.session_state.vision_corner_widget_key = 0
        photo = st.session_state.vision_photo
    except Exception as exc:
        st.error(f"Could not read this photo: {exc}")
        return None

    if "vision_corners" not in st.session_state:
        st.session_state.vision_corners = []
    corners = st.session_state.vision_corners
    if len(corners) < 4:
        labels = ["top-left", "top-right", "bottom-right", "bottom-left"]
        st.subheader("1. Mark the four wall corners")
        st.write(f"Click the **{labels[len(corners)]}** corner next.")
        try:
            from streamlit_image_coordinates import image_coordinates
            display_width = min(760, photo.width)
            display_height = max(1, round(photo.height * display_width / photo.width))
            display = photo.resize((display_width, display_height), Image.Resampling.LANCZOS)
            overlay = display.copy()
            draw = ImageDraw.Draw(overlay)
            scaled = [(x * display_width / photo.width, y * display_height / photo.height) for x, y in corners]
            if len(scaled) > 1:
                draw.line(scaled, fill=(30, 220, 70), width=3)
            for i, (x, y) in enumerate(scaled, start=1):
                r = 13
                draw.ellipse((x-r, y-r, x+r, y+r), fill=(255, 60, 40), outline="white", width=2)
                draw.text((x+14, y-10), str(i), fill="white", stroke_width=2, stroke_fill="black")
            click = image_coordinates(
                overlay, key=f"vision_corner_{st.session_state.vision_corner_widget_key}"
            )
            if click and "x" in click and "y" in click:
                # The widget receives the explicitly resized image, so map back to photo pixels.
                px = float(click["x"]) * photo.width / display_width
                py = float(click["y"]) * photo.height / display_height
                if not corners or math.hypot(px-corners[-1][0], py-corners[-1][1]) > 4:
                    corners.append((px, py))
                    st.session_state.vision_corners = corners
                    st.session_state.vision_corner_widget_key += 1
                    st.rerun()
        except ImportError:
            st.error("Install streamlit-image-coordinates from vision/requirements.txt to mark corners.")
            return None
        if st.button("Start again", key="vision_restart_corners"):
            st.session_state.vision_corners = []
            st.session_state.vision_corner_widget_key += 1
            st.rerun()
        return None

    ordered = _ordered_corners(corners)
    if ordered is None:
        st.error("Those points do not form a proper four-sided wall shape. Start again and click each corner clearly.")
        if st.button("Start again", key="vision_restart_invalid"):
            st.session_state.vision_corners = []
            st.session_state.vision_corner_widget_key += 1
            st.rerun()
        return None

    if "vision_straight" not in st.session_state:
        try:
            st.session_state.vision_straight = straighten(photo, ordered, wall)
        except Exception as exc:
            st.error(f"Could not straighten the wall: {exc}")
            return None
    straight = st.session_state.vision_straight
    st.subheader("2. Straightened wall")
    st.image(straight, use_container_width=True)

    if "vision_rows" not in st.session_state:
        st.session_state.vision_rows = pd.DataFrame(columns=["type", "x", "y", "width", "height"])
    if st.button("Find openings with AI", key="vision_find_openings"):
        with st.spinner("Looking for doors, windows, ACs and other openings..."):
            result = detect_openings(straight, wall)
        st.session_state.vision_rows = pd.DataFrame([
            {k: item[k] for k in ("type", "x", "y", "width", "height")}
            for item in result["openings"]
        ], columns=["type", "x", "y", "width", "height"])
        st.session_state.vision_questions = result["questions"]
        st.session_state.vision_ai_confidence = [item["confidence"] for item in result["openings"]]
        st.session_state.vision_ai_used = True
        st.rerun()

    st.subheader("3. Review and edit openings")
    if st.session_state.get("vision_questions"):
        st.warning("Please review these uncertain detections:")
        for question in st.session_state.vision_questions:
            st.write(f"• {question}")
    edited = st.data_editor(
        st.session_state.vision_rows,
        key="vision_openings_editor",
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "type": st.column_config.SelectboxColumn("type", options=_TYPES, required=True),
            "x": st.column_config.NumberColumn("x (in)", min_value=0.0, step=0.5),
            "y": st.column_config.NumberColumn("y (in)", min_value=0.0, step=0.5),
            "width": st.column_config.NumberColumn("width (in)", min_value=0.0, step=0.5),
            "height": st.column_config.NumberColumn("height (in)", min_value=0.0, step=0.5),
        },
    )
    st.session_state.vision_rows = edited.copy()
    st.image(_draw_wall(straight, edited, wall), caption="Opening positions (red boxes)", use_container_width=True)
    st.info("AI sizes are estimates. Measure each opening with a tape and correct the numbers before you confirm.")

    valid = True
    for _, row in edited.iterrows():
        try:
            x, y, w, h = [float(row[k]) for k in ("x", "y", "width", "height")]
            if not all(math.isfinite(v) for v in (x, y, w, h)) or x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > wall_w + 1e-6 or y+h > wall_h + 1e-6:
                valid = False
                break
            if str(row["type"]) not in _TYPES:
                valid = False
                break
        except (TypeError, ValueError, KeyError):
            valid = False
            break
    if not valid:
        st.error("Each opening must have a valid type, positive size, and fit completely inside the wall.")

    if st.button("Confirm openings", key="vision_confirm", disabled=not valid):
        final = []
        old_conf = st.session_state.get("vision_ai_confidence", [])
        for index, (_, row) in enumerate(edited.iterrows(), start=1):
            final.append({
                "id": f"O{index}", "type": str(row["type"]),
                "x": float(row["x"]), "y": float(row["y"]),
                "width": float(row["width"]), "height": float(row["height"]),
                "confidence": float(old_conf[index-1]) if index-1 < len(old_conf) else 1.0,
                "confirmed": True,
            })
        st.session_state.vision_confirmed = final
        st.success("Openings confirmed.")
        st.json(final)
        return final

    return None
