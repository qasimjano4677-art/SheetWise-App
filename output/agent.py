"""Cutting steps, and the Guide agent that answers questions about them.

The steps are written by Python from the plan, so they are instant and always exact.
The Guide agent reads the same steps, the cutting plan, the material rules and the
installation notes. Every number in its answer is checked before it is shown.
"""
from __future__ import annotations

import json
import re

from core.llm import ai_ready, has_hindi_script
from core.units import decimals, inches

from .llm import ask_llm

STEP = {
    "en": "From sheet {sheet}, cut piece {piece}. Mark {sx} in from the sheet's left edge and {sy} in from its bottom "
          "edge. Cut it {w} in wide and {h} in high. Install it on the wall at {wx} in from the left and {wy} in above "
          "the floor.",
    "ur": "شیٹ {sheet} سے ٹکڑا {piece} کاٹیں۔ نشان شیٹ کے بائیں کنارے سے {sx} انچ اور نیچے سے {sy} انچ پر لگائیں۔ "
          "کٹ کی چوڑائی {w} انچ اور اونچائی {h} انچ ہے۔ اسے دیوار پر بائیں طرف سے {wx} انچ اور فرش سے {wy} انچ پر لگائیں۔",
}
MEASURE = {"en": "Measure again before you cut.", "ur": "کاٹنے سے پہلے پیمائش دوبارہ کریں۔"}
NOTHING = {"en": "There are no pieces to cut in this plan.", "ur": "منصوبے میں کاٹنے کے لیے کوئی ٹکڑا موجود نہیں۔"}
MESSAGES = {
    "off": {"en": "Add a free API key to ask questions. The cut list and steps have all the sizes.",
            "ur": "سوال پوچھنے کے لیے مفت API key شامل کریں۔ تمام سائز کٹ لسٹ اور ہدایات میں موجود ہیں۔"},
    "busy": {"en": "AI is busy right now. Please ask again in a minute.",
             "ur": "اے آئی اس وقت مصروف ہے۔ ایک منٹ بعد دوبارہ پوچھیں۔"},
    "unsafe": {"en": "I got an answer, but its numbers did not match your plan, so I will not show it. "
                     "Please ask in another way, or check the cut list.",
               "ur": "جواب کے نمبر آپ کے منصوبے سے نہیں ملے، اس لیے وہ نہیں دکھایا گیا۔ سوال دوسرے الفاظ میں پوچھیں یا کٹ لسٹ دیکھیں۔"},
}


def _fmt(value) -> str:
    return inches(value)


def _piece_dimensions(piece: dict) -> tuple[float, float]:
    width, height = float(piece["width"]), float(piece["height"])
    return (height, width) if piece.get("rotated") else (width, height)


def get_steps(plan: dict, rules: dict | None = None, language: str = "en") -> list[str]:
    """Return the cutting steps in English ('en') or Urdu ('ur')."""
    if language not in STEP:
        raise ValueError("language must be 'en' or 'ur'")
    if not plan.get("pieces"):
        return [NOTHING[language]]
    steps = []
    for p in plan["pieces"]:
        w, h = _piece_dimensions(p)
        steps.append(STEP[language].format(
            sheet=p["sheet_no"], piece=p["id"], sx=_fmt(p["sheet_x"]), sy=_fmt(p["sheet_y"]),
            w=_fmt(w), h=_fmt(h), wx=_fmt(p["wall_x"]), wy=_fmt(p["wall_y"])))
    return steps + [MEASURE[language]]


# ------------------------------------------------------------------ checking numbers
_SIZE = re.compile(r"(\d+)(?:\s*-\s*|\s+)(\d+)/(\d+)|(\d+)/(\d+)|(\d+(?:\.\d+)?)")


def _values(text: str) -> set[float]:
    """Every number in a text as a plain value: '17 1/4', '17-1/4' and '17.25' all give 17.25."""
    text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).replace(",", "")
    found = set()
    for whole, top, bottom, a, b, plain in _SIZE.findall(text):
        if whole and int(bottom):
            found.add(int(whole) + int(top) / int(bottom))
        elif a and int(b):
            found.add(int(a) / int(b))
        elif plain:
            found.add(float(plain))
    return found


def _same_size_in_other_units(value: float) -> set[float]:
    """Ways of saying a size: whole inches, the fraction, feet, soot (1/8 inch), mm and cm."""
    whole, part = divmod(value, 1)
    feet, rest = divmod(value, 12)
    return {value, whole, part, part * 8, value * 8, feet, rest, divmod(rest, 1)[0], round(value / 12, 1),
            round(value / 12, 2), round(value * 25.4), round(value * 25.4, 1), round(value * 2.54),
            round(value * 2.54, 1), round(value * 2.54, 2), round(value, 1), round(value, 2)}


def _numbers_ok(answer: str, trusted_text: str, count: int) -> bool:
    allowed = {float(n) for n in range(count + 1)} | {8, 12, 16, 100, 25.4, 2.54, 1 / 2, 1 / 4, 3 / 4, 1 / 8, 1 / 16}
    for value in _values(trusted_text):
        allowed |= _same_size_in_other_units(value)
    return all(any(abs(n - a) < 0.006 for a in allowed) for n in _values(answer))


def explain_size(text: str, language: str = "en") -> str:
    """Explain a size such as 17.25 or 17 1/4 without AI. Returns '' if the text has no such size."""
    match = re.search(r"\b(\d+)\.(\d+)\b", decimals(text))
    if not match:
        return ""
    size, whole = match.group(0), int(match.group(1))
    soot = (float(size) - whole) * 8
    if language == "ur":
        extra = f"، یعنی {whole} انچ اور {soot:g} سوت" if soot == int(soot) else ""
        return f"{size} انچ ایک ہی سائز ہے{extra}۔"
    extra = f": {whole} inches and {soot:g} soot" if soot == int(soot) else ""
    return f"{size} in is one size{extra}. On a tape, 1 soot is 0.125 inch."


# ------------------------------------------------------------------ Guide agent
def _facts(plan: dict, rules: dict | None, notes: list[dict] | None) -> str:
    """Everything the agent may use, written short so that the answer comes quickly."""
    sheet, wall = plan["sheet"], plan["wall"]
    lines = [
        f"WALL: {_fmt(wall['width'])} in wide, {_fmt(wall['height'])} in high.",
        f"SHEET: {sheet['material']}, {_fmt(sheet['width'])} in wide, {_fmt(sheet['height'])} in high. "
        f"The blade removes {_fmt(sheet['kerf'])} in at each cut.",
        f"RESULT: buy {plan['sheets_needed']} sheets. The rough method needs {plan['rough_sheets']}. Waste is "
        f"{plan['waste_percent']}%, against {plan['rough_waste_percent']}% for the rough method. "
        f"There are {len(plan['pieces'])} pieces.",
        "OPENINGS (no sheet here):",
    ]
    lines += [f"- {o['id']} {o['type']}: {_fmt(o['x'])} in from the left, {_fmt(o['y'])} in from the floor, "
              f"{_fmt(o['width'])} in wide, {_fmt(o['height'])} in high" for o in plan["openings"]] or ["- none"]
    for number in range(1, int(plan["sheets_needed"]) + 1):
        names = [p["id"] for p in plan["pieces"] if p["sheet_no"] == number]
        lines.append(f"SHEET {number} gives {len(names)} pieces: {', '.join(names)}")
    lines.append("STEPS SHOWN TO THE USER:")
    lines += [f"Step {i}: {s}" for i, s in enumerate(get_steps(plan, rules, "en"), start=1)]
    warnings = list((rules or {}).get("warnings") or []) + list(plan.get("notes") or [])
    lines += ["WARNINGS:"] + [f"- {w}" for w in warnings] if warnings else []
    guide = [(r.get("text", ""), r.get("source", "")) for r in list((rules or {}).get("rules") or []) + list(notes or [])]
    if guide:
        lines.append("INSTALLATION GUIDES:")
        lines += [f"- {text} [{source}]" for text, source in dict.fromkeys(guide)]
    return "\n".join(lines)


HOW_TO_READ = """HOW TO READ THE STEPS:
- Sizes are inches with a decimal point. 17.25 in means 17 and a quarter inches. If the user writes 17 1/4 or 17-1/4, \
it is the same size, never a subtraction.
- 0.125 inch is called 1 soot in Pakistan, so 0.25 inch is 2 soot and 0.5 inch is 4 soot. 12 inches make 1 foot.
- P1, P2 are names of pieces. O1, O2 are openings, such as a door or window.
- "Mark 0 in from the left edge" means start exactly at the edge of the sheet.
- "From the sheet's left edge" is where to mark on the sheet. "On the wall from the left" is where to fix the piece.
- Leftover is unused sheet that can be kept for another job."""

REPLY_IN = {
    "auto": "the same language and script as the question. If the question is in Roman Urdu (Urdu in English letters) "
            "or in Hindi script, reply in Roman Urdu",
    "en": "simple English",
    "ur": "simple Urdu in Urdu script",
}


def ask_guide(question: str, plan: dict, rules: dict | None, language: str = "auto",
              notes: list[dict] | None = None, history: list[tuple[str, str]] | None = None) -> str:
    """Answer a question about the plan, the steps or the material. language: 'auto', 'en' or 'ur'."""
    if language not in REPLY_IN:
        raise ValueError("language must be 'auto', 'en' or 'ur'")
    urdu = language == "ur" or (language == "auto" and bool(re.search(r"[\u0600-\u06ff]", question)))
    say = "ur" if urdu else "en"
    if not ai_ready():
        return explain_size(question, say) or MESSAGES["off"][say]

    facts = _facts(plan, rules, notes)
    earlier = "\n".join(f"User: {q}\nYou: {a}" for q, a in (history or [])[-3:])
    prompt = (
        "You are the SheetWise guide. You help a person who is cutting and fixing wall sheets and may be confused.\n"
        "Use only the FACTS and HOW TO READ below. You may explain any word, size or step in simple words. "
        "Never invent or calculate a new size: copy sizes exactly from the facts. If you use an installation guide, "
        "name it. If the answer is really not there, say so and suggest what to check.\n"
        f"Reply in {REPLY_IN[language]}. Never use Hindi (Devanagari) script. Use the digits 0-9. "
        "Always write sizes with a decimal point (68.875), never as a fraction. "
        "Keep it to 1 to 4 short sentences, with no headings.\n\n"
        f"{HOW_TO_READ}\n\nFACTS:\n{facts}\n\n"
        + (f"EARLIER QUESTIONS:\n{earlier}\n\n" if earlier else "")
        + f"QUESTION: {json.dumps(question, ensure_ascii=False)}\nANSWER:")
    trusted = "\n".join([facts, question, earlier])
    count = max(len(plan["pieces"]) + 1, int(plan["rough_sheets"]))
    problem = "busy"
    for extra in ("", "\nYour last answer used a number that is not in the facts, or Hindi script. "
                      "Answer again without that."):
        answer = ask_llm(prompt + extra, prefer="gemini" if urdu else "")
        if not answer:
            break
        if _numbers_ok(answer, trusted, count) and not has_hindi_script(answer):
            return decimals(answer)
        problem = "unsafe"
    return explain_size(question, say) or MESSAGES[problem][say]
