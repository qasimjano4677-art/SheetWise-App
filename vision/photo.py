"""Photo preparation and wall perspective correction."""
from __future__ import annotations

import io

from PIL import Image, ImageOps
import numpy as np
import cv2


def load_photo(file) -> Image.Image:
    """Load an uploaded/camera image, apply EXIF orientation, and cap its size."""
    if isinstance(file, (bytes, bytearray)):
        file = io.BytesIO(file)
    image = Image.open(file)
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return image


def straighten(image: Image.Image, corners: list, wall: dict) -> Image.Image:
    """Perspective-warp ordered TL, TR, BR, BL points to the real wall ratio."""
    width = float(wall["width"])
    height = float(wall["height"])
    if width <= 0 or height <= 0:
        raise ValueError("Wall width and height must be above zero.")
    if len(corners) != 4:
        raise ValueError("Exactly four wall corners are required.")

    # Keep output dimensions manageable while preserving the wall's exact ratio.
    out_w = 1600
    out_h = max(1, int(round(out_w * height / width)))
    if out_h > 2400:
        out_h = 2400
        out_w = max(1, int(round(out_h * width / height)))

    src = np.asarray(corners, dtype=np.float32)
    dst = np.array([
        [0, 0], [out_w - 1, 0],
        [out_w - 1, out_h - 1], [0, out_h - 1],
    ], dtype=np.float32)
    transform = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(
        np.asarray(image.convert("RGB")), transform, (out_w, out_h),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
    )
    return Image.fromarray(warped)


def wall_shape(corners: list, image_size: tuple[int, int]) -> float | None:
    """Estimate the wall's width divided by its height from its 4 corners in the photo.

    A wall seen from the side looks narrower than it is. The way its edges run together shows how far
    the camera was turned, which gives the real shape (Zhang and He, whiteboard scanning, 2003).
    """
    middle_x, middle_y = image_size[0] / 2, image_size[1] / 2
    tl, tr, br, bl = (np.array([float(x) - middle_x, float(y) - middle_y, 1.0]) for x, y in corners)
    try:
        k2 = np.dot(np.cross(tl, br), bl) / np.dot(np.cross(tr, br), bl)
        k3 = np.dot(np.cross(tl, br), tr) / np.dot(np.cross(bl, br), tr)
        across, down = k2 * tr - tl, k3 * bl - tl
        usual = 0.75 * max(image_size)                          # focal length of a normal phone camera, in pixels
        focal = usual
        if abs(across[2]) > 0.05 and abs(down[2]) > 0.05:
            squared = -(across[0] * down[0] + across[1] * down[1]) / (across[2] * down[2])
            if (0.5 * usual) ** 2 < squared < (2.5 * usual) ** 2:
                focal = squared ** 0.5
        length = lambda v: float(np.sqrt((v[0] ** 2 + v[1] ** 2) / focal ** 2 + v[2] ** 2))
        shape = length(across) / length(down)
    except (ZeroDivisionError, FloatingPointError):
        return None
    return shape if np.isfinite(shape) and 0.05 < shape < 50 else None


def photo_notes(image: Image.Image, corners: list, wall: dict) -> list[str]:
    """Problems that would make the sizes wrong, found before any AI is used."""
    notes = []
    small = image.convert("L")
    small.thumbnail((800, 800))
    gray = np.asarray(small)
    if gray.mean() < 45:
        notes.append("The photo is very dark. Turn on the lights and take it again for better sizes.")
    elif cv2.Laplacian(gray, cv2.CV_64F).var() < 12:
        notes.append("The photo looks blurred. Hold the phone still and take it again for better sizes.")
    tl, tr, br, bl = (np.array(c, dtype=float) for c in corners)
    side = lambda a, b: float(np.linalg.norm(a - b))
    if max(side(tl, bl) / side(tr, br), side(tr, br) / side(tl, bl), side(tl, tr) / side(bl, br), side(bl, br) / side(tl, tr)) > 1.8:
        notes.append("The photo was taken from a steep angle. Stand in front of the middle of the wall for better sizes.")
    shape, typed = wall_shape(corners, image.size), float(wall["width"]) / float(wall["height"])
    if shape and max(shape / typed, typed / shape) > 1.35:
        notes.append(f"In the photo the wall looks about {shape:.1f} times as wide as it is high, but the sizes you typed make it "
                     f"{typed:.1f} times. Check the wall's width and height, and the 4 corners.")
    return notes
