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
