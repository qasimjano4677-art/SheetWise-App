"""Rules agent: retrieve evidence, validate it, and format shared RULES data."""
from __future__ import annotations
import json
import re
from .search import search
from .llm import ask_llm

OPENING_TYPES = ["door", "window", "ac", "switchboard", "rack", "other"]
TOPICS = [
    "panel sheet rotation permission and pattern direction",
    "required edge gaps and expansion clearances for wall panels",
    "recommended fixing method and spacing for this material",
    "cutting advice, blade type and kerf considerations for this material",
]


def _number_in_source(value: object, text: str) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    number = str(value).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return bool(re.search(r"(?<![\w.])" + re.escape(number) + r"(?![\w.])", text))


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
            key = (hit["source"], hit["text"])
            if key not in seen:
                seen.add(key)
                found.append(hit)
    return found


def _fallback(material: str, opening_types: list[str], chunks: list[dict]) -> dict:
    rules = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks[:8]]
    warnings = []
    clearances = {kind: None for kind in opening_types}
    if not chunks:
        warnings.append("No material guides have been added yet. Add real notes to rag/docs.")
    else:
        warnings.extend(f"No verified clearance found for {kind}. Check it manually." for kind in opening_types)
    if "switchboard" in opening_types:
        warnings.append("Switch off the power and ask an electrician before cutting or fixing panels near the switchboard.")
    return {"material": material, "allow_rotation": False, "clearances": clearances,
            "rules": rules, "warnings": warnings}


def get_rules(material: str, opening_types: list[str]) -> dict:
    """Return material rules in the shared RULES format; never invent advice."""
    material = material.strip().upper()
    opening_types = [t.lower() for t in opening_types if t.lower() in OPENING_TYPES]
    chunks = _gather(material, opening_types)
    fallback = _fallback(material, opening_types, chunks)
    if not chunks:
        return fallback

    evidence = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks]
    prompt = """Use ONLY the guide excerpts below. Do not use general knowledge. Return JSON only, with this shape:
{"material":"PVC","allow_rotation":false,"rotation_source":null,"clearances":{"switchboard":null,"ac":null},"rules":[{"text":"...","source":"exact source title","url":"exact source URL"}],"warnings":[]}
A clearance must be an object {"value": number, "unit":"mm|cm|in", "source":"exact source title"}, or null. Include only facts explicitly supported by excerpts. Set allow_rotation true only when an excerpt clearly permits rotation; otherwise false. Do not calculate dimensions. Every rule must cite an exact source title from the excerpts. Add a warning for every requested opening type whose clearance is absent.
MATERIAL: """ + material + "\nREQUESTED OPENINGS: " + json.dumps(opening_types) + "\nEXCERPTS: " + json.dumps(evidence, ensure_ascii=False)
    raw = ask_llm(prompt)
    try:
        match = re.search(r"\{.*\}", raw, flags=re.S)
        data = json.loads(match.group(0)) if match else None
        if not isinstance(data, dict):
            return fallback
        allowed_sources = {c["source"]: c for c in chunks}
        clean_rules = []
        for rule in data.get("rules", []):
            if not isinstance(rule, dict) or rule.get("source") not in allowed_sources:
                continue
            source = allowed_sources[rule["source"]]
            text = str(rule.get("text", ""))
            # Numeric claims must be literally present in the cited excerpt.
            numbers = re.findall(r"\d+(?:\.\d+)?", text)
            if any(not re.search(r"(?<![\w.])" + re.escape(n) + r"(?![\w.])", source["text"]) for n in numbers):
                continue
            clean_rules.append({"text": text, "source": rule["source"], "url": source["url"]})
        clearances = {}
        warnings = list(data.get("warnings", [])) if isinstance(data.get("warnings", []), list) else []
        for kind in opening_types:
            item = data.get("clearances", {}).get(kind)
            valid = None
            if isinstance(item, dict) and item.get("source") in allowed_sources:
                source_text = allowed_sources[item["source"]]["text"]
                value, unit = item.get("value"), str(item.get("unit", "in"))
                if _number_in_source(value, source_text) and unit.lower() in ("mm", "cm", "in"):
                    valid = round(_to_inches(float(value), unit), 4)
            clearances[kind] = valid
            if valid is None:
                warnings.append(f"No verified clearance found for {kind}. Check it manually.")
        rotation = False
        rotation_source = data.get("rotation_source")
        if data.get("allow_rotation") is True and rotation_source in allowed_sources:
            excerpt = allowed_sources[rotation_source]["text"].lower()
            if any(phrase in excerpt for phrase in ("rotation is allowed", "may be rotated", "can be rotated", "rotation is permitted", "rotate the panels")):
                rotation = True
        if "switchboard" in opening_types:
            warnings.append("Switch off the power and ask an electrician before cutting or fixing panels near the switchboard.")
        return {"material": material, "allow_rotation": rotation, "clearances": clearances,
                "rules": clean_rules, "warnings": list(dict.fromkeys(warnings))}
    except Exception:
        return fallback


def ask_rules(question: str, material: str | None = None) -> dict:
    """Answer only from retrieved guide notes."""
    chunks = search(question, material=material, k=5)
    if not chunks or max((c["score"] for c in chunks), default=0) < 0.08:
        return {"answer": "I could not find this in the guides.", "sources": [], "found": False}
    evidence = [{"text": c["text"], "source": c["source"], "url": c["url"]} for c in chunks]
    prompt = "Answer the question using ONLY these guide excerpts. If they do not answer it, output exactly: NOT_FOUND. Do not use general knowledge.\nQUESTION: " + question + "\nEXCERPTS: " + json.dumps(evidence, ensure_ascii=False)
    answer = ask_llm(prompt)
    if not answer or "NOT_FOUND" in answer.upper():
        return {"answer": "I could not find this in the guides.", "sources": [], "found": False}
    # Only cite sources actually retrieved. Reject unsupported numeric claims.
    used = []
    for c in chunks:
        if c["source"] in answer or c["url"] and c["url"] in answer:
            used.append({"source": c["source"], "url": c["url"]})
    numbers = re.findall(r"\d+(?:\.\d+)?", answer)
    combined = " ".join(c["text"] for c in chunks)
    if not used or any(not re.search(r"(?<![\w.])" + re.escape(n) + r"(?![\w.])", combined) for n in numbers):
        return {"answer": "I could not find this in the guides.", "sources": [], "found": False}
    unique = list({(s["source"], s["url"]): s for s in used}.values())
    return {"answer": answer.strip(), "sources": unique, "found": True}
