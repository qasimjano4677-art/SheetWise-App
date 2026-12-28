"""AI-assisted opening detection. All dimensional arithmetic stays in Python."""
from __future__ import annotations

import io
import json
import math
import re
from PIL import Image
from core.llm import ai_ready, last_error
from vision.llm import ask_llm

_ALLOWED = {"door", "window", "ac", "switchboard", "rack", "other"}
_NAMES = {"door": "a door", "window": "a window", "ac": "an AC", "switchboard": "a switchboard",
          "rack": "a rack", "other": "something that needs no panel"}


def _parse_reply(reply: str):
    if not reply:
        return None
    cleaned = reply.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        data = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        # Some models add a sentence before or after the JSON list.
        match = re.search(r"\[.*\]", cleaned, flags=re.S)
        try:
            data = json.loads(match.group(0)) if match else None
        except json.JSONDecodeError:
            return None
    if isinstance(data, dict):
        data = data.get("openings")
    return data if isinstance(data, list) else None


def _location_label(box: list[float]) -> str:
    ymin, xmin, ymax, xmax = box
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    horizontal = "left" if cx < 333 else "right" if cx > 667 else "center"
    vertical = "top" if cy < 333 else "bottom" if cy > 667 else "middle"
    return f"{vertical} {horizontal}" if horizontal != "center" else f"{vertical} center"


def detect_openings(straight_image: Image.Image, wall: dict) -> dict:
    """Detect openings and return normalized wall-inch boxes plus review questions."""
    wall_w, wall_h = float(wall["width"]), float(wall["height"])
    if wall_w <= 0 or wall_h <= 0:
        return {"openings": [], "questions": ["Enter a wall width and height above zero."]}

    buffer = io.BytesIO()
    straight_image.convert("RGB").save(buffer, format="JPEG", quality=90)
    image_bytes = buffer.getvalue()
    prompt = (
        "Inspect this straight-on wall photo. Identify only openings/objects where a wall panel "
        "sheet is not needed: doors, windows, air conditioners, switchboards, racks, or other "
        "clear obstructions. Return JSON only, as an array of objects with exactly these fields: "
        '"type" (door/window/ac/switchboard/rack/other), "confidence" (number 0 to 1), '
        'and "box_2d" ([ymin, xmin, ymax, xmax]). Coordinates are integers or numbers from '
        "0 to 1000 relative to the full image, origin at top-left. Do not estimate inches. "
        "Do not include furniture or shadows. If none are visible, return []."
    )
    parsed = _parse_reply(ask_llm(prompt, image_bytes))
    if parsed is None:
        parsed = _parse_reply(ask_llm(
            prompt + " Your previous response was not valid JSON. Return only a valid JSON array.",
            image_bytes,
        ))
    if parsed is None:
        return {"openings": [], "questions": [
            "No API key has been added, so AI detection is off. Add the openings by hand in the table."
            if not ai_ready() else
            "AI could not read this photo. Try again, or add the openings by hand in the table."
            + (f" (Details: {last_error()})" if last_error() else "")
        ]}

    candidates = []
    questions = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        box = item.get("box_2d")
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        try:
            vals = [float(v) for v in box]
            confidence = float(item.get("confidence", 0.0))
        except (TypeError, ValueError):
            continue
        if not all(math.isfinite(v) for v in vals + [confidence]):
            continue
        ymin, xmin, ymax, xmax = vals
        # Reject malformed/out-of-frame geometry rather than turning it into a false edge box.
        if min(vals) < 0 or max(vals) > 1000 or ymax <= ymin or xmax <= xmin:
            continue
        typ = str(item.get("type", "other")).lower().strip()
        if typ not in _ALLOWED:
            typ = "other"

        x = round((xmin / 1000 * wall_w) * 2) / 2
        y = round((wall_h - ymax / 1000 * wall_h) * 2) / 2
        w = round(((xmax - xmin) / 1000 * wall_w) * 2) / 2
        h = round(((ymax - ymin) / 1000 * wall_h) * 2) / 2
        x = min(max(x, 0.0), wall_w)
        y = min(max(y, 0.0), wall_h)
        w = min(w, wall_w - x)
        h = min(h, wall_h - y)
        if w < 0.5 or h < 0.5:
            continue
        candidate = {"type": typ, "x": x, "y": y, "width": w, "height": h,
                     "confidence": max(0.0, min(1.0, confidence)), "_box": vals}
        # Remove near-identical detections (intersection over union >= 0.85).
        duplicate = False
        for previous in candidates:
            ax1, ay1 = candidate["x"], candidate["y"]
            ax2, ay2 = ax1 + w, ay1 + h
            bx1, by1 = previous["x"], previous["y"]
            bx2, by2 = bx1 + previous["width"], by1 + previous["height"]
            inter = max(0, min(ax2, bx2) - max(ax1, bx1)) * max(0, min(ay2, by2) - max(ay1, by1))
            union = w * h + previous["width"] * previous["height"] - inter
            if union > 0 and inter / union >= 0.85:
                duplicate = True
                if candidate["confidence"] > previous["confidence"]:
                    previous.update(candidate)
                break
        if duplicate:
            continue
        candidates.append(candidate)
        if confidence < 0.6:
            questions.append(f"Is the box near the {_location_label(vals)} really {_NAMES[typ]}?")

    openings = []
    for index, item in enumerate(candidates, start=1):
        openings.append({
            "id": f"O{index}", "type": item["type"], "x": item["x"], "y": item["y"],
            "width": item["width"], "height": item["height"],
            "confidence": item["confidence"], "confirmed": False,
        })
    return {"openings": openings, "questions": questions}
