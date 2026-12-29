"""Rules agent: retrieve evidence, validate it, and format shared RULES data."""
from __future__ import annotations
import copy
import json
import re
from core.units import decimals
from .search import _terms, notes_version, search
from .llm import ask_llm
from core.llm import has_hindi_script

OPENING_TYPES = ["door", "window", "mirror", "ac", "switchboard", "rack", "beam", "other"]
TOPICS = [
    "panel sheet rotation permission and pattern direction",
    "required edge gaps and expansion clearances for wall panels",
    "recommended fixing method and spacing for this material",
    "cutting advice, blade type and kerf considerations for this material",
]


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _number_in_source(value: object, text: str) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    number = str(value).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return bool(re.search(r"(?<![\w.])" + re.escape(number) + r"(?![\w.])", text))


_KIND_WORDS = {"door": ("door",), "window": ("window",), "ac": ("air condition",),
               "switchboard": ("switchboard", "electrical board"), "rack": ("rack", "shel"), "beam": (), "mirror": (), "other": ()}


def _clearance_in_source(kind: str, value: object, unit: str, text: str) -> bool:
    """The number, its unit and the opening must be in the same sentence of the guide."""
    unit_words = {"mm": ("mm",), "cm": ("cm",), "in": ("inch",)}.get(unit.lower(), ())
    for sentence in re.split(r"(?<=[.!?])\s+", text.lower()):
        if (_number_in_source(value, sentence) and any(u in sentence for u in unit_words)
                and any(word in sentence for word in _KIND_WORDS.get(kind, ()))
                and "ceiling panel" not in sentence):
            return True
    return False


def _to_inches(value: float, unit: str) -> float:
    unit = unit.lower()
    if unit in ("mm", "millimeter", "millimeters"):
        return value / 25.4
    if unit in ("cm", "centimeter", "centimeters"):
        return value / 2.54
    return value


def _gather(material: str, opening_types: list[str]) -> list[dict]:
    topics = list(TOPICS)
    topics.extend(f"safe clearance or safe distance around a {kind} opening" for kind in opening_types)
    found: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for topic in topics:
        hits = search(f"{material} {topic}", material=material, k=4)
        # Reword and retry once if the initial evidence is absent or very weak.
        if not hits or max((h["score"] for h in hits), default=0) < 0.08:
            retry = search(f"{material} installation guide: {topic.replace('safe ', '').replace('required ', '')}",
                           material=material, k=4)
            hits = retry or hits
        for hit in hits:
            if hit["applies_to"] != "wall":
                continue
            key = (hit["source"], hit["text"])
            if key not in seen:
                seen.add(key)
                found.append(hit)
    return found


_RISKY = {"ac": "AC", "switchboard": "switchboard"}


def _gap_warning(kind: str) -> str:
    return f"No clearance found for {_RISKY[kind]} in the guides. Check the safe gap by hand before cutting."


def _fallback(material: str, opening_types: list[str], chunks: list[dict]) -> dict:
    rules = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks[:8]]
    warnings = []
    clearances = {kind: None for kind in opening_types}
    if not chunks:
        warnings.append("No material guides have been added yet. Add real notes to rag/docs.")
    else:
        warnings.extend(_gap_warning(kind) for kind in opening_types if kind in _RISKY)
    if "switchboard" in opening_types:
        warnings.append("Switch off the power and ask an electrician before cutting or fixing panels near the switchboard.")
    return {"material": material, "allow_rotation": False, "clearances": clearances,
            "rules": rules, "warnings": warnings}


_REMEMBERED: dict[tuple, dict] = {}


def get_rules(material: str, opening_types: list[str]) -> dict:
    """Return the material rules. The same material and openings are only worked out once."""
    key = (material.strip().upper(), tuple(sorted(set(opening_types))), notes_version())
    if key not in _REMEMBERED:
        rules, from_ai = _find_rules(material, opening_types)
        if not from_ai:
            return rules                    # try the AI again next time
        _REMEMBERED[key] = rules
    return copy.deepcopy(_REMEMBERED[key])


_IN_URDU: dict[str, str] = {}


def rules_in_urdu(rules: list[dict]) -> list[dict]:
    """The same rules in Urdu. A rule stays in English if its translation changes any number."""
    missing = [r["text"] for r in rules if r["text"] not in _IN_URDU]
    if missing:
        reply = ask_llm("Translate each installation rule into simple Urdu, in Urdu script. Keep every number and unit "
                        "exactly, with the digits 0-9. Never use Hindi script. Return only a JSON array of strings, in "
                        "the same order.\n" + json.dumps(missing, ensure_ascii=False), prefer="gemini")
        match = re.search(r"\[.*\]", reply or "", flags=re.S)
        try:
            translated = json.loads(match.group(0)) if match else []
        except json.JSONDecodeError:
            translated = []
        if isinstance(translated, list) and len(translated) == len(missing):
            for source, urdu in zip(missing, map(str, translated)):
                if _numbers(source) == _numbers(urdu) and re.search(r"[\u0600-\u06ff]", urdu) and not has_hindi_script(urdu):
                    _IN_URDU[source] = urdu
    return [{**r, "text": _IN_URDU.get(r["text"], r["text"])} for r in rules]


def _find_rules(material: str, opening_types: list[str]) -> tuple[dict, bool]:
    """Return material rules in the shared RULES format; never invent advice."""
    material = material.strip().upper()
    opening_types = [t.lower() for t in opening_types if t.lower() in OPENING_TYPES]
    chunks = _gather(material, opening_types)
    fallback = _fallback(material, opening_types, chunks)
    if not chunks:
        return fallback, False

    evidence = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks]
    prompt = """Use ONLY the guide excerpts below. Do not use general knowledge. Return JSON only, with this shape:
{"material":"PVC","allow_rotation":false,"rotation_source":null,"clearances":{"switchboard":null,"ac":null},"rules":[{"text":"...","source":"exact source title","url":"exact source URL"}],"warnings":[]}
A clearance must be an object {"value": number, "unit":"mm|cm|in", "source":"exact source title"}, or null. Include only facts explicitly supported by excerpts. Set allow_rotation true only when an excerpt clearly permits rotation; otherwise false. Do not calculate dimensions. Give at most 6 short rules, the most useful ones for cutting and fixing panels on a wall. Every rule must cite an exact source title from the excerpts.
MATERIAL: """ + material + "\nREQUESTED OPENINGS: " + json.dumps(opening_types) + "\nEXCERPTS: " + json.dumps(evidence, ensure_ascii=False)
    raw = ask_llm(prompt)
    try:
        match = re.search(r"\{.*\}", raw, flags=re.S)
        data = json.loads(match.group(0)) if match else None
        if not isinstance(data, dict):
            return fallback, False
        # One guide can give several chunks, so check claims against all of them together.
        allowed_sources: dict[str, dict] = {}
        for c in chunks:
            entry = allowed_sources.setdefault(c["source"], {"text": "", "url": c["url"]})
            entry["text"] += "\n" + c["text"]
        clean_rules: list[dict] = []
        for rule in data.get("rules", []):
            if not isinstance(rule, dict) or rule.get("source") not in allowed_sources:
                continue
            source = allowed_sources[rule["source"]]
            text = decimals(str(rule.get("text", "")))
            # Numeric claims must be literally present in the cited excerpt.
            if not _numbers(text) <= _numbers(source["text"]):
                continue
            clean_rules.append({"text": text, "source": rule["source"], "url": source["url"]})
        clearances = {}
        # Warnings are written by code, so that the AI cannot add an unchecked claim here.
        warnings = []
        for kind in opening_types:
            item = data.get("clearances", {}).get(kind)
            valid = None
            if isinstance(item, dict) and item.get("source") in allowed_sources:
                source_text = allowed_sources[item["source"]]["text"]
                value, unit = item.get("value"), str(item.get("unit", "in"))
                if (_clearance_in_source(kind, value, unit, source_text)
                        and unit.lower() in ("mm", "cm", "in")):
                    valid = round(_to_inches(float(value), unit), 4)
            clearances[kind] = valid
            if valid is None and kind in _RISKY:
                warnings.append(_gap_warning(kind))
        rotation = False
        rotation_source = data.get("rotation_source")
        if data.get("allow_rotation") is True and rotation_source in allowed_sources:
            excerpt = allowed_sources[rotation_source]["text"].lower()
            if any(phrase in excerpt for phrase in ("rotation is allowed", "may be rotated", "can be rotated", "rotation is permitted", "rotate the panels")):
                rotation = True
        if "switchboard" in opening_types:
            warnings.append("Switch off the power and ask an electrician before cutting or fixing panels near the switchboard.")
        clean_rules = clean_rules or fallback["rules"]
        return {"material": material, "allow_rotation": rotation, "clearances": clearances,
                "rules": clean_rules, "warnings": list(dict.fromkeys(warnings))}, True
    except Exception:
        return fallback, False


def ask_rules(question: str, material: str | None = None) -> dict:
    """Answer only from retrieved guide notes."""
    not_found = {"answer": "I could not find this in the guides.", "sources": [], "found": False}
    chunks = search(question, material=material, k=5)
    if not chunks or max((c["score"] for c in chunks), default=0) < 0.08:
        return not_found
    evidence = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks]
    prompt = "Answer the question using ONLY these guide excerpts. If they do not answer it, output exactly: NOT_FOUND. Do not use general knowledge. Answer in one to three simple sentences. If a guide is only for ceilings, decking or one product, say so. End with a line that starts with SOURCES: and lists the exact source titles you used, separated by a | sign.\nQUESTION: " + question + "\nEXCERPTS: " + json.dumps(evidence, ensure_ascii=False)
    answer = ask_llm(prompt)
    if not answer:
        # AI is off or busy: show the closest note only if it shares real words with the question.
        wanted = _terms(question)
        close = [c for c in chunks if wanted and len(wanted & _terms(c["text"])) >= max(1, len(wanted) / 2)]
        if not close:
            return not_found
        return {"answer": "AI is not available right now. The closest note says: " + close[0]["text"],
                "sources": [{"source": close[0]["source"], "url": close[0]["url"]}], "found": True}
    if "NOT_FOUND" in answer.upper():
        return not_found
    # Only cite sources actually retrieved. Reject unsupported numeric claims.
    used = []
    for c in chunks:
        if c["source"] in answer or c["url"] and c["url"] in answer:
            used.append({"source": c["source"], "url": c["url"]})
    unique = list({(s["source"], s["url"]): s for s in used}.values())
    shown = re.split(r"\n?\s*\**SOURCES?:", answer, flags=re.IGNORECASE)[0].strip()
    shown = decimals(shown)
    if not shown or not used or not _numbers(shown) <= _numbers(" ".join(c["text"] for c in chunks)):
        return not_found
    return {"answer": shown, "sources": unique, "found": True}
