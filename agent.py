"""Plan-grounded installation steps and guide answers."""
from __future__ import annotations

import json
import re
from typing import Any

from .llm import ask_llm

URDU_TEMPLATES = {
    "sheet": "شیٹ {sheet} سے ٹکڑا {piece} کاٹیں۔ شیٹ کے بائیں کنارے سے {sx} انچ اور نیچے سے {sy} انچ نشان لگائیں۔ کٹ کا سائز {w} × {h} انچ ہے۔ اسے دیوار پر بائیں طرف سے {wx} انچ اور فرش سے {wy} انچ پر لگائیں۔",
    "measure": "کاٹنے سے پہلے پیمائش دوبارہ کریں۔",
    "none": "منصوبے میں کاٹنے کے لیے کوئی ٹکڑا موجود نہیں۔",
}
EN_TEMPLATES = {
    "sheet": "From sheet {sheet}, cut piece {piece}. Mark {sx} in from the sheet's left edge and {sy} in from its bottom edge. Cut size: {w} × {h} in. Install it on the wall at {wx} in from the left and {wy} in above the floor.",
    "measure": "Measure again before you cut.",
    "none": "There are no pieces to cut in this plan.",
}


def _fmt(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _piece_dimensions(piece: dict) -> tuple[float, float]:
    width, height = float(piece["width"]), float(piece["height"])
    return (height, width) if piece.get("rotated") else (width, height)


def _make_original_steps(plan: dict, language: str) -> list[str]:
    pieces = plan.get("pieces") or []
    if not pieces:
        return [EN_TEMPLATES["none"] if language == "en" else URDU_TEMPLATES["none"]]
    template = EN_TEMPLATES["sheet"] if language == "en" else URDU_TEMPLATES["sheet"]
    steps = []
    for piece in pieces:
        cut_w, cut_h = _piece_dimensions(piece)
        values = {
            "sheet": _fmt(piece.get("sheet_no", "?")),
            "piece": str(piece.get("id", "?")),
            "sx": _fmt(piece.get("sheet_x", 0)),
            "sy": _fmt(piece.get("sheet_y", 0)),
            "w": _fmt(cut_w),
            "h": _fmt(cut_h),
            "wx": _fmt(piece.get("wall_x", 0)),
            "wy": _fmt(piece.get("wall_y", 0)),
        }
        steps.append(template.format(**values))
    steps.append(EN_TEMPLATES["measure"] if language == "en" else URDU_TEMPLATES["measure"])
    return steps


def _protected_tokens(text: str) -> set[str]:
    # Preserve every numeric token and piece identifier (P1, P2, ...).
    numbers = re.findall(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?", text)
    ids = re.findall(r"\bP\d+\b", text, flags=re.IGNORECASE)
    return set(numbers + ids)


def _rewrite_steps(original: list[str], language: str) -> list[str]:
    if not original:
        return original
    lang_name = "simple friendly English" if language == "en" else "simple Urdu written in Urdu script (not Hindi)"
    prompt = (
        f"Rewrite each numbered installation instruction in {lang_name}. "
        "Return only a JSON array of strings in the same order. Do not add, remove, "
        "or change any number, measurement, or piece ID. Keep every fact unchanged.\n"
        + json.dumps(original, ensure_ascii=False)
    )
    for _ in range(2):
        raw = ask_llm(prompt)
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) == len(original) and all(isinstance(x, str) for x in parsed):
                valid = all(_protected_tokens(src).issubset(_protected_tokens(dst))
                            and _protected_tokens(dst).issubset(_protected_tokens(src))
                            for src, dst in zip(original, parsed))
                if valid:
                    return parsed
        except Exception:
            pass
    return original


def get_steps(plan: dict, rules: dict | None, language: str) -> list[str]:
    """Return plan-derived steps in English ('en') or Urdu ('ur')."""
    if language not in ("en", "ur"):
        raise ValueError("language must be 'en' or 'ur'")
    original = _make_original_steps(plan, language)
    return _rewrite_steps(original, language)


def ask_guide(question: str, plan: dict, rules: dict | None, language: str) -> str:
    """Answer only from supplied plan/rules; explicitly say when information is absent."""
    if language not in ("en", "ur"):
        raise ValueError("language must be 'en' or 'ur'")
    context = {"plan": plan, "rules": rules}
    prompt = (
        "Answer the user's question using ONLY the JSON facts below. Do not infer "
        "missing dimensions, installation advice, or material rules. If the answer "
        "is not explicitly available, say that the supplied plan/rules do not contain it. "
        f"Reply in {'English' if language == 'en' else 'Urdu script, not Hindi'}.\n"
        f"DATA:\n{json.dumps(context, ensure_ascii=False, default=str)}\n"
        f"QUESTION: {question}"
    )
    answer = ask_llm(prompt)
    if answer:
        # Refuse unsupported numeric claims by requiring all answer numbers to exist in source.
        source_numbers = set(re.findall(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?",
                                        json.dumps(context, ensure_ascii=False, default=str)))
        answer_numbers = set(re.findall(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?", answer))
        if answer_numbers.issubset(source_numbers):
            return answer
    if language == "ur":
        return "معذرت، فراہم کردہ منصوبے اور قواعد میں اس سوال کا جواب موجود نہیں ہے۔"
    return "The supplied plan and rules do not contain that information."
