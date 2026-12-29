"""Planner agent: tries every strategy, checks each plan, and picks the best one.

Python makes, checks and ranks the plans. The AI only chooses between plans that
already need the fewest sheets, and explains the choice in simple words.
"""
from __future__ import annotations

import json
import re

from engine.checker import check_plan
from engine.llm import ask_llm
from engine.solver import list_strategies, solve

MAX_ROUNDS = 3


def _signature(plan: dict):
    return tuple((p["wall_x"], p["wall_y"], p["width"], p["height"]) for p in plan["pieces"])


def _narrow(plan: dict) -> int:
    return sum(min(p["width"], p["height"]) < 2 for p in plan["pieces"])


def _rank(plan: dict):
    return (plan["sheets_needed"], _narrow(plan), len(plan["pieces"]),
            plan["joint_length"], -plan["biggest_leftover"])


def _summary(number: int, plan: dict) -> dict:
    return {
        "option": number, "sheets": plan["sheets_needed"], "pieces": len(plan["pieces"]),
        "joint_length_feet": round(plan["joint_length"] / 12, 1),
        "biggest_leftover_square_feet": round(plan["biggest_leftover"] / 144, 1),
        "pieces_thinner_than_2_inches": _narrow(plan),
    }


def _code_reason(plan: dict) -> str:
    saved = plan["rough_sheets"] - plan["sheets_needed"]
    first = f"This plan needs {plan['sheets_needed']} sheet(s), the fewest of all the plans we checked"
    first += f", and saves {saved} compared with covering the wall with full sheets." if saved > 0 else "."
    return first + f" It uses {len(plan['pieces'])} pieces, which keeps cutting and joints as simple as possible."


def _numbers(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def _ask_ai(options: list[dict]) -> tuple[int, str] | None:
    """Let the AI choose one option. Returns None if the reply cannot be trusted."""
    table = [_summary(i, p) for i, p in enumerate(options, start=1)]
    prompt = (
        "You help a wall panel installer choose between cutting plans. All of these plans are already checked "
        "and need the same number of sheets. Prefer fewer pieces, then shorter joints, then a bigger leftover "
        "that can be reused.\n" + json.dumps(table) + "\n"
        'Reply with JSON only: {"option": 1, "reason": "two short sentences in simple English"}. '
        "Do not use any number that is not in the data."
    )
    match = re.search(r"\{.*\}", ask_llm(prompt) or "", flags=re.S)
    try:
        reply = json.loads(match.group(0)) if match else {}
        choice, reason = int(reply["option"]), str(reply["reason"]).strip()
    except (ValueError, KeyError, TypeError):
        return None
    if not 1 <= choice <= len(options) or not reason or len(reason) > 500:
        return None
    if not _numbers(reason) <= _numbers(json.dumps(table)):
        return None
    return choice - 1, reason


def run_planner(wall: dict, openings: list, sheet: dict, rules: dict | None = None) -> dict:
    """Return {"best": PLAN, "options": [PLAN, ...], "reason": str}."""
    valid: list[dict] = []
    problems: list[str] = []
    rejected = 0
    for round_number in range(MAX_ROUNDS):
        for strategy in list_strategies():
            plan = solve(wall, openings, sheet, rules, strategy, seed=round_number)
            found = check_plan(plan)
            if found:
                rejected += 1
                problems += found
            else:
                valid.append(plan)
        if valid:
            break
    if not valid:
        raise RuntimeError("No safe cutting plan was found. First problem: " + problems[0])

    valid.sort(key=_rank)
    options, seen = [], set()
    for plan in valid:
        if _signature(plan) not in seen:
            seen.add(_signature(plan))
            options.append(plan)

    top = [p for p in options if p["sheets_needed"] == options[0]["sheets_needed"]][:3]
    best, reason, used_ai = top[0], _code_reason(top[0]), False
    if len(top) > 1:
        answer = _ask_ai(top)
        if answer:
            best, reason, used_ai = top[answer[0]], answer[1], True
    return {"best": best, "options": options, "reason": reason, "used_ai": used_ai,
            "checked": len(valid) + rejected, "rejected": rejected}
