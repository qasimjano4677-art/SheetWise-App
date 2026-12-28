"""AI-assisted opening detection. All dimensional arithmetic stays in Python."""
from __future__ import annotations

import io
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps, ImageStat

from core.llm import ai_ready, last_error
from vision.cleanup import tidy
from vision.llm import ask_llm

_ALLOWED = {"door", "window", "ac", "switchboard", "rack", "beam", "other"}
_NAMES = {"door": "a door", "window": "a window", "ac": "an AC", "switchboard": "a switchboard",
          "rack": "a rack or shelf", "beam": "a beam or ceiling design", "other": "something that needs no panel"}
_BOX_KEYS = ("box_2d", "bbox_2d", "bbox", "box", "bounding_box")
# Other words that models use for the same things. The first match wins.
_WORDS = (("ac", ("air con", "aircon", "a/c", "split unit")),
          ("switchboard", ("switch", "socket", "outlet", "meter", "fuse", "breaker", "electric")),
          ("window", ("window", "ventilator")), ("door", ("door", "gate", "entrance")),
          ("beam", ("beam", "ceiling", "cornice", "bracket", "corbel", "rafter", "mould", "molding")),
          ("rack", ("rack", "shel", "cupboard", "cabinet", "almirah", "wardrobe", "bookcase")))

PROMPT = """This is a straight-on photo of one wall. Flat panel sheets will be fixed on this wall. Find EVERY area \
where a flat sheet cannot lie on the wall, because something is there or sticks out.
Look along the whole TOP edge first, then the left and right edges, the bottom edge, and then the middle.
Types:
- door, window: include the full frame and any sill. A doorway or arch without a door is also a door.
- ac: air conditioner. switchboard: switches, sockets, meter or fuse boxes.
- rack: shelves, cupboards and racks fixed to the wall.
- beam: ceiling beams, wooden beam ends, brackets, false ceiling, cornice or any ceiling design that comes down over \
the wall.
- other: pillars, pipes, wall lights, vents, stairs, fireplaces, wall niches and anything else fixed to the wall.
Give each separate item its own box: five beam ends are five boxes, three windows are three boxes. Make each box tight \
around the part that covers the wall, and let it touch the photo edge if the item does.
Do not include tiles, bricks, paint or patterns of the wall itself, shadows, reflections, people, or loose furniture.
Return JSON only: an array of objects with exactly "type" (door/window/ac/switchboard/rack/beam/other), \
"confidence" (0 to 1), "shape" (rectangle/arch/round/sloping) and "box_2d" ([ymin, xmin, ymax, xmax], from 0 to 1000 \
of the full image, origin at top-left). Do not estimate inches. If nothing is there, return []."""


# ------------------------------------------------------------------ reading the AI's reply
def _parse_reply(reply: str):
    if not reply:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip(), flags=re.IGNORECASE)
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
        lists = [value for value in data.values() if isinstance(value, list)]
        if any(key in data for key in _BOX_KEYS):
            data = [data]                                       # a single object without a list
        else:
            data = lists[0] if len(lists) == 1 else data.get("openings")
    return data if isinstance(data, list) else None


def _type_of(item: dict) -> str:
    """Our name for what the AI saw."""
    text = str(item.get("type") or item.get("label") or item.get("name") or "other").lower().replace("_", " ").strip()
    if text in _ALLOWED:
        return text
    return next((kind for kind, words in _WORDS if any(re.search(rf"\b{re.escape(w)}", text) for w in words)), "other")


def _confidence(item: dict) -> float:
    try:
        value = float(item.get("confidence", item.get("score", 0.5)))
    except (TypeError, ValueError):
        return 0.5
    return max(0.0, min(1.0, value)) if math.isfinite(value) else 0.5


def _read_boxes(items: list, width: int, height: int) -> list[tuple[dict, list[float]]]:
    """Every usable box as [ymin, xmin, ymax, xmax], from 0 to 1000.

    Some models answer from 0 to 1, or in pixels. Boxes slightly outside the photo are cut at its edge.
    """
    read = []
    for item in items:
        box = next((item[k] for k in _BOX_KEYS if k in item), None) if isinstance(item, dict) else None
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        try:
            values = [float(v) for v in box]
        except (TypeError, ValueError):
            continue
        if all(math.isfinite(v) for v in values) and values[2] > values[0] and values[3] > values[1]:
            read.append((item, values))
    if not read:
        return []
    largest = max(max(v) for _, v in read)
    if largest <= 1.05:
        down = across = 1000.0
    elif largest > 1060:                                        # pixels
        down, across = 1000.0 / height, 1000.0 / width
    else:
        down = across = 1.0
    clean = []
    for item, (y0, x0, y1, x1) in read:
        box = [y0 * down, x0 * across, y1 * down, x1 * across]
        if min(box) >= -60 and max(box) <= 1060:                # further out is not a small slip
            clean.append((item, [min(max(v, 0.0), 1000.0) for v in box]))
    return clean


def _location_label(box: list[float]) -> str:
    ymin, xmin, ymax, xmax = box
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    horizontal = "left" if cx < 333 else "right" if cx > 667 else "center"
    vertical = "top" if cy < 333 else "bottom" if cy > 667 else "middle"
    return f"{vertical} {horizontal}"


def _collect(boxes: list[tuple[dict, list[float]]], wall_w: float, wall_h: float, candidates: list[dict],
             questions: list[str]) -> None:
    """Turn each box into inches and add it if it is new."""
    for item, box in boxes:
        ymin, xmin, ymax, xmax = box
        kind, confidence = _type_of(item), _confidence(item)
        x = round(xmin / 1000 * wall_w * 2) / 2
        y = round((wall_h - ymax / 1000 * wall_h) * 2) / 2
        w = min(round((xmax - xmin) / 1000 * wall_w * 2) / 2, wall_w - x)
        h = min(round((ymax - ymin) / 1000 * wall_h * 2) / 2, wall_h - y)
        if w < 0.5 or h < 0.5:
            continue
        new = {"type": kind, "x": x, "y": y, "width": w, "height": h, "confidence": confidence, "_box": box}
        known = False
        for old in candidates:
            both = (max(0, min(x + w, old["x"] + old["width"]) - max(x, old["x"]))
                    * max(0, min(y + h, old["y"] + old["height"]) - max(y, old["y"])))
            area, old_area = w * h, old["width"] * old["height"]
            if both / (area + old_area - both) >= 0.7:          # the same thing found twice
                known = True
                if confidence > old["confidence"]:
                    old.update(new)
                break
            if both / area >= 0.85:                             # a part of it, such as the glass in a door
                known = True
                break
            if both / old_area >= 0.85 and kind == old["type"]:     # now with its full frame
                known = True
                old.update(new)
                break
            if kind == old["type"] and both / min(area, old_area) >= 0.4:   # two doors cannot overlap this much
                known = True
                break
        if known:
            continue
        candidates.append(new)
        if confidence < 0.6:
            questions.append(f"Is the box near the {_location_label(box)} really {_NAMES[kind]}?")
        if str(item.get("shape", "")).lower() in ("arch", "round", "curved", "sloping"):
            questions.append(f"The shape near the {_location_label(box)} is curved or sloping. The plan uses a rectangle "
                             "around it, so cover its open corners by hand.")


# ------------------------------------------------------------------ looking at the photo
def _jpeg(photo: Image.Image) -> bytes:
    buffer = io.BytesIO()
    photo.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def _parts(shape: float) -> list[tuple[float, float]]:
    """Overlapping parts of the photo, as shares of its width. shape is width divided by height."""
    count = 1 if shape < 0.8 else 2 if shape <= 2.4 else 3
    size = 1 / (count - (count - 1) * 0.3)                      # neighbours share 30% of their width
    return [(i * size * 0.7, min(1.0, i * size * 0.7 + size)) for i in range(count)]


def _look_closer(photo: Image.Image, part: tuple[float, float], found: list[dict]) -> list[tuple[dict, list[float]]]:
    """Ask for missed items in one zoomed-in part. Returns boxes measured on the whole photo."""
    left, right = part
    crop = photo.crop((round(left * photo.width), 0, round(right * photo.width), photo.height))
    here = []
    for c in found:
        y0, x0, y1, x1 = c["_box"]
        x0, x1 = ((x / 1000 - left) / (right - left) * 1000 for x in (x0, x1))
        if x1 > 0 and x0 < 1000:
            here.append({"type": c["type"], "box_2d": [round(y0), round(max(0, x0)), round(y1), round(min(1000, x1))]})
    reply = _parse_reply(ask_llm(
        PROMPT + "\n\nThis photo is a zoomed-in part of the wall. These were already found: " + json.dumps(here)
        + "\nCheck it again, above all the top edge, the corners and small things such as sockets. Return ONLY items that "
        "are missing from this list, in the same JSON format, or [] if nothing is missing.", _jpeg(crop)))
    whole = []
    for item, (y0, x0, y1, x1) in _read_boxes(reply or [], *crop.size):
        # A box that ends at the cut between two parts shows only half of the object.
        if (left > 0 and x0 < 8) or (right < 1 and x1 > 992):
            continue
        x0, x1 = ((left + x / 1000 * (right - left)) * 1000 for x in (x0, x1))
        whole.append((item, [y0, x0, y1, x1]))
    return whole


def detect_openings(straight_image: Image.Image, wall: dict) -> dict:
    """Detect openings and return normalized wall-inch boxes plus review questions."""
    wall_w, wall_h = float(wall["width"]), float(wall["height"])
    if wall_w <= 0 or wall_h <= 0:
        return {"openings": [], "questions": ["Enter a wall width and height above zero."]}

    photo = straight_image.convert("RGB")
    if ImageStat.Stat(photo.convert("L")).mean[0] < 75:         # a dark photo is easier to read when brightened
        photo = ImageOps.autocontrast(photo, cutoff=1)
    image_bytes = _jpeg(photo)
    parsed = _parse_reply(ask_llm(PROMPT, image_bytes))
    if parsed is None:
        parsed = _parse_reply(ask_llm(
            PROMPT + " Your previous response was not valid JSON. Return only a valid JSON array.", image_bytes))
    if parsed is None:
        return {"openings": [], "questions": [
            "No API key has been added, so AI detection is off. Add the openings by hand in the table."
            if not ai_ready() else
            "AI could not read this photo. Try again, or add the openings by hand in the table."
            + (f" (Details: {last_error()})" if last_error() else "")
        ]}

    candidates: list[dict] = []
    questions: list[str] = []
    _collect(_read_boxes(parsed, *photo.size), wall_w, wall_h, candidates, questions)

    # Second look, zoomed in: small things and things at the edges are easy to miss in the whole photo.
    # A long wall is split into more parts. All parts are checked at the same time, so this stays quick.
    parts = _parts(photo.width / photo.height)
    first = list(candidates)
    with ThreadPoolExecutor(max_workers=len(parts)) as pool:
        for extra in pool.map(lambda part: _look_closer(photo, part, first), parts):
            _collect(extra, wall_w, wall_h, candidates, questions)

    questions += tidy(candidates, wall_w, wall_h)
    openings = [{"id": f"O{index}", **{k: c[k] for k in ("type", "x", "y", "width", "height", "confidence")},
                 "confirmed": False} for index, c in enumerate(candidates, start=1)]
    return {"openings": openings, "questions": list(dict.fromkeys(questions))}
