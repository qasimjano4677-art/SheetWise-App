"""One way of writing sizes everywhere: inches with a decimal point, like 68.875."""
from __future__ import annotations

import re

_FRACTION = re.compile(r"(?<![\d./])(?:(\d+)(?:\s*-\s*|\s+))?(\d+)/(\d+)(?![\d/])")


def inches(value) -> str:
    """68.875 -> '68.875', 48.0 -> '48'. Rounded to the nearest 1/16 inch, as on a tape measure."""
    try:
        size = round(float(value) * 16) / 16
    except (TypeError, ValueError):
        return str(value)
    return f"{size:.4f}".rstrip("0").rstrip(".") or "0"


def feet(value) -> str:
    """96 -> '8 ft', 100.5 -> '8 ft 4.5 in'."""
    whole, rest = divmod(round(float(value) * 16), 192)
    if not rest:
        return f"{whole} ft"
    return f"{whole} ft {inches(rest / 16)} in" if whole else f"{inches(rest / 16)} in"


def decimals(text: str) -> str:
    """Write fractions inside a sentence with a decimal point: '68 7/8 in' -> '68.875 in'."""
    def change(match: re.Match) -> str:
        whole, top, bottom = match.groups()
        if int(bottom) not in (2, 4, 8, 16, 32):        # not a size, for example 24/7
            return match.group(0)
        return f"{int(whole or 0) + int(top) / int(bottom):.5f}".rstrip("0").rstrip(".")
    return _FRACTION.sub(change, text)
