"""SheetWise: from a wall photo to an exact sheet cutting plan.

Run:  python -m streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from ui.splash import splash

st.set_page_config(page_title="SheetWise", page_icon="static/icon.png", layout="wide")
splash()                        # shown first, so it covers the page while the parts below load

import json                     # noqa: E402
import math                     # noqa: E402

import pandas as pd             # noqa: E402

import core.llm                 # noqa: E402
import rag.search               # noqa: E402
from core.llm import ai_ready, last_error           # noqa: E402
from engine.agent import run_planner                # noqa: E402
from output.ui import render_ask, render_output     # noqa: E402
from rag.agent import get_rules                     # noqa: E402
from rag.ui import render_rules                     # noqa: E402
from ui import theme                                # noqa: E402
from ui.drawings import show, wall_svg              # noqa: E402
from ui.lang import choice_key, message, size, t                # noqa: E402
from vision.ui import openings_editor, render_vision, to_openings   # noqa: E402

theme.apply_style()


@st.cache_resource(show_spinner=False)
def warm_up() -> None:
    """Load slow parts in the background as soon as the app opens."""
    core.llm.warm_up()
    rag.search.warm_up()


warm_up()

NO_ROWS = pd.DataFrame({"type": pd.Series(dtype="str"),
                        **{k: pd.Series(dtype="float") for k in ("x", "y", "width", "height")}})
SHEET_SIZES = {"4 × 8 ft": (48.0, 96.0), "4 × 10 ft": (48.0, 120.0), "3 × 8 ft": (36.0, 96.0),
               "2 × 8 ft": (24.0, 96.0), "Other size": None}
BLADES = {"0.125 in (common saw)": 0.125, "0.0625 in (thin blade)": 0.0625, "0.1875 in (thick blade)": 0.1875,
          "0 (knife or score-and-snap)": 0.0}


def typed_openings(wall: dict) -> list | None:
    """Manual entry, for when there is no photo. The wall is drawn live beside the table."""
    form, picture = st.columns([1.15, 1], gap="large")
    with form:
        st.write(t("Add one row for each door, window, AC, switchboard, shelf or beam. All sizes are in inches."))
        rows = openings_editor(st.session_state.setdefault("typed_rows", NO_ROWS), "typed_table")
        st.session_state.typed_any = not rows.empty
        openings = check_typed(rows, wall)
    with picture:
        show(f'<div class="sw-draw"><p class="sw-cap">{t("Your wall")}</p>{wall_svg(wall, rows.to_dict("records"))}</div>')
    return openings


def check_typed(rows: pd.DataFrame, wall: dict) -> list | None:
    if rows.empty:
        plain = st.checkbox(t("This is a plain wall with nothing on it"), key="plain_wall")
        if not plain:
            st.info(t("Add at least one opening to continue."))
            return None
        return []
    if rows.isnull().values.any():
        st.info(t("Fill in every box in the row to continue."))
        return None
    for i, (_, r) in enumerate(rows.iterrows(), start=1):
        if r["width"] <= 0 or r["height"] <= 0:
            st.error(t("Row {n}: width and height must be above zero.", n=i))
            return None
        if r["x"] + r["width"] > wall["width"] + 1e-6 or r["y"] + r["height"] > wall["height"] + 1e-6:
            st.error(t("Row {n} goes past the edge of the wall. Check the numbers.", n=i))
            return None
    return to_openings(rows)


def size_input(label: str, name: str, default_ft: int) -> float:
    st.session_state.setdefault(f"{name}_ft", default_ft)
    st.session_state.setdefault(f"{name}_in", 0.0)
    a, b = st.columns(2)
    whole = a.number_input(t(label), 0, 200, step=1, key=f"{name}_ft")
    rest = b.number_input(t("and inches"), 0.0, 11.9375, step=0.125, key=f"{name}_in")
    return whole * 12 + rest


# ------------------------------------------------------------------ header
theme.header()
with st.container(key="tape"):
    progress = st.empty()
if not ai_ready():
    st.info(t("AI is off because no API key has been added. You can still type or edit the openings, and get the full "
              "cutting plan and PDF."))

# ------------------------------------------------------------------ 1. sizes
theme.section(1, "Wall and sheet", "Measure the wall, then choose the sheet that your market sells.")
with st.container(key="panel_sizes"):
    form, picture = st.columns([1.15, 1], gap="large")
    with form:
        wall = {"width": size_input("Wall width: feet", "wall_w", 10),
                "height": size_input("Wall height: feet", "wall_h", 8)}
        a, b = st.columns(2)
        material = a.selectbox(t("Material"), ["PVC", "WPC"], key="material")
        size_name = b.selectbox(t("Sheet size in your market"), list(SHEET_SIZES), key=choice_key("sheet_size"),
                                format_func=t)
        if SHEET_SIZES[size_name] is None:
            a, b = st.columns(2)
            sheet_w = a.number_input(t("Sheet width (inches)"), 1.0, 240.0, 48.0, 0.5, key="sheet_w")
            sheet_h = b.number_input(t("Sheet height (inches)"), 1.0, 480.0, 96.0, 0.5, key="sheet_h")
        else:
            sheet_w, sheet_h = SHEET_SIZES[size_name]
        a, b = st.columns(2, vertical_alignment="bottom")
        kerf = BLADES[a.selectbox(t("Blade thickness"), list(BLADES), key=choice_key("blade"), format_func=t,
                                  help=t("Each cut turns this much sheet into dust."))]
        turn = b.checkbox(t("Pieces can be turned sideways"), key="turn",
                          help=t("Tick this only if the sheet is plain, with no pattern or grain direction."))
    sheet = {"material": material, "width": sheet_w, "height": sheet_h, "kerf": kerf, "allow_rotation": turn}
    if min(wall.values()) >= 1:
        full = math.ceil(wall["width"] / sheet_w - 1e-9) * math.ceil(wall["height"] / sheet_h - 1e-9)
        title = t("Without a plan: 1 full sheet") if full == 1 else t("Without a plan: {n} full sheets", n=full)
        show(f'<div class="sw-draw"><p class="sw-cap">{title}</p>{wall_svg(wall, sheet=sheet)}</div>', picture)
theme.ready()                   # opens the splash screen
if min(wall.values()) < 1:
    theme.tape(progress, 0)
    st.error(t("Enter the wall's width and height to continue."))
    st.stop()

# ------------------------------------------------------------------ 2. openings
theme.section(2, "Doors, windows and other openings", "Mark every part of the wall that needs no sheet.")
with st.container(key="panel_openings"):
    how = st.radio(t("How do you want to add them?"), ["Use a wall photo", "Type the sizes"], horizontal=True,
                   key=choice_key("how"), format_func=t)
    openings = render_vision(wall) if how == "Use a wall photo" else typed_openings(wall)
started = "vision_photo" in st.session_state if how == "Use a wall photo" else st.session_state.get("typed_any")

# ------------------------------------------------------------------ 3. plan
theme.section(3, "Cutting plan", "" if openings is not None else "Finish step 2 first. Your plan will appear here.")
inputs = json.dumps([wall, sheet, openings], sort_keys=True)
saved = st.session_state.get("result")
ready = bool(saved and openings is not None and saved["inputs"] == inputs)
theme.tape(progress, 3 if ready else 2 if openings is not None else 1 if started else 0)
make = st.button(t("Make my cutting plan"), key="make_plan", type="primary", disabled=openings is None,
                 help=t("Finish step 2 first.") if openings is None else None)
messages = st.container()       # always here, so the tabs below keep their place on every click
if make and openings is not None:
    with messages:
        theme.scroll_to("plan")
    try:
        with messages.status(t("Working on your plan..."), expanded=True) as status:
            st.write(t("**Rules agent:** reading the {material} installation guides", material=material))
            rules = get_rules(material, sorted({o["type"] for o in openings}))
            st.write(t("Found {n} rules, each with its source.", n=len(rules["rules"])))
            st.write(t("**Planner agent:** trying different ways to cut the sheets"))
            result = run_planner(wall, openings, sheet, rules)
            st.write(t("Checked {checked} plans and rejected {rejected}. Best plan: {sheets} sheet(s).",
                       checked=result["checked"], rejected=result["rejected"], sheets=result["best"]["sheets_needed"]))
            status.update(label=t("Your plan is ready"), state="complete", expanded=False)
        st.session_state.result = {"inputs": inputs, "rules": rules, "plan": result}
        for name in ("chosen_plan", "chosen_plan_ur"):
            st.session_state.pop(name, None)
        theme.tape(progress, 3)
        if ai_ready() and last_error():
            messages.warning(t("AI did not answer, so the plan was explained without it. ({error})", error=last_error()))
    except (ValueError, RuntimeError) as exc:
        st.session_state.pop("result", None)
        messages.error(message(str(exc)))

saved = st.session_state.get("result")
if saved and openings is not None and saved["inputs"] != inputs:
    st.warning(t("You changed something. Press **Make my cutting plan** again to update the plan."))
elif saved and openings is not None:
    options, best = saved["plan"]["options"], saved["plan"]["best"]
    plan = best
    with st.container(key="panel_plan"):
        result_place = st.container()
        if len(options) > 1:
            def describe(i: int) -> str:
                p = options[i]
                name = t("{sheets} sheets, {pieces} pieces, {joints} of joints", sheets=p["sheets_needed"],
                         pieces=len(p["pieces"]), joints=size(p["joint_length"]))
                return f"{name} {t('(recommended)')}" if p is best else name
            chosen = st.selectbox(t("Plan"), range(len(options)), index=options.index(best), format_func=describe,
                                  key=choice_key("chosen_plan"),
                                  help=t("Fewer pieces means less cutting and fewer joints on the wall."))
            plan = options[chosen]
        render_output(plan, saved["rules"], saved["plan"]["reason"] if plan is best else "", result_place)
    with st.container(key="panel_ask"):
        render_ask(plan, saved["rules"], lambda question: rag.search.search(question, material, k=6))
    with st.expander(t("{material} rules and sources", material=material)):
        render_rules(saved["rules"], show_warnings=False)

theme.footer()
