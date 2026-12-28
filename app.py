"""SheetWise: from a wall photo to an exact sheet cutting plan.

Run:  python -m streamlit run app.py
"""
from __future__ import annotations

import json
import math

import pandas as pd
import streamlit as st

import core.llm
import rag.search
from core.llm import ai_ready, last_error
from core.units import feet
from engine.agent import run_planner
from output.ui import render_ask, render_output
from rag.agent import get_rules
from rag.ui import render_rules
from ui import theme
from ui.drawings import show, wall_svg
from vision.ui import openings_editor, render_vision, to_openings

st.set_page_config(page_title="SheetWise", page_icon="static/icon.png", layout="wide")
theme.apply_style()


@st.cache_resource
def warm_up() -> None:
    """Load slow parts in the background as soon as the app opens."""
    core.llm.warm_up()
    rag.search.warm_up()


warm_up()

SAMPLE = pd.DataFrame([
    {"type": "door", "x": 0.0, "y": 0.0, "width": 36.0, "height": 84.0},
    {"type": "window", "x": 60.0, "y": 36.0, "width": 48.0, "height": 48.0},
])
SHEET_SIZES = {"4 × 8 ft": (48.0, 96.0), "4 × 10 ft": (48.0, 120.0), "3 × 8 ft": (36.0, 96.0),
               "2 × 8 ft": (24.0, 96.0), "Other size": None}
BLADES = {"0.125 in (common saw)": 0.125, "0.0625 in (thin blade)": 0.0625, "0.1875 in (thick blade)": 0.1875,
          "0 (knife or score-and-snap)": 0.0}


def load_sample() -> None:
    st.session_state.update(wall_w_ft=10, wall_w_in=0.0, wall_h_ft=8, wall_h_in=0.0, sheet_size="4 × 8 ft",
                            how="Type the sizes", typed_rows=SAMPLE, make_now=True,
                            typed_version=st.session_state.get("typed_version", 0) + 1)


def typed_openings(wall: dict) -> list | None:
    """Manual entry, for when there is no photo. The wall is drawn live beside the table."""
    form, picture = st.columns([1.15, 1], gap="large")
    with form:
        st.write("Add one row for each door, window, AC, switchboard or rack. All sizes are in inches.")
        if "typed_rows" not in st.session_state:
            st.session_state.typed_rows = SAMPLE.iloc[0:0]
        rows = openings_editor(st.session_state.typed_rows, f"typed_{st.session_state.get('typed_version', 0)}")
        st.session_state.typed_any = not rows.empty
        openings = check_typed(rows, wall)
    with picture:
        show(f'<div class="sw-draw"><p class="sw-cap">Your wall</p>{wall_svg(wall, rows.to_dict("records"))}</div>')
    return openings


def check_typed(rows: pd.DataFrame, wall: dict) -> list | None:
    if rows.empty:
        plain = st.checkbox("This is a plain wall with nothing on it", key="plain_wall")
        if not plain:
            st.info("Add at least one opening to continue.")
            return None
        return []
    if rows.isnull().values.any():
        st.info("Fill in every box in the row to continue.")
        return None
    for i, (_, r) in enumerate(rows.iterrows(), start=1):
        if r["width"] <= 0 or r["height"] <= 0:
            st.error(f"Row {i}: width and height must be above zero.")
            return None
        if r["x"] + r["width"] > wall["width"] + 1e-6 or r["y"] + r["height"] > wall["height"] + 1e-6:
            st.error(f"Row {i} ({r['type']}) goes past the edge of the wall. Check the numbers.")
            return None
    return to_openings(rows)


def size_input(label: str, name: str, default_ft: int) -> float:
    st.session_state.setdefault(f"{name}_ft", default_ft)
    st.session_state.setdefault(f"{name}_in", 0.0)
    a, b = st.columns(2)
    whole = a.number_input(f"{label}: feet", 0, 200, step=1, key=f"{name}_ft")
    rest = b.number_input("and inches", 0.0, 11.9375, step=0.125, key=f"{name}_in")
    return whole * 12 + rest


# ------------------------------------------------------------------ header
theme.header(load_sample)
with st.container(key="tape"):
    progress = st.empty()
if not ai_ready():
    st.info("AI is off because no API key has been added. You can still type or edit the openings, "
            "and get the full cutting plan and PDF.")

# ------------------------------------------------------------------ 1. sizes
theme.section(1, "Wall and sheet", "Measure the wall, then choose the sheet that your market sells.")
with st.container(key="panel_sizes"):
    form, picture = st.columns([1.15, 1], gap="large")
    with form:
        wall = {"width": size_input("Wall width", "wall_w", 10), "height": size_input("Wall height", "wall_h", 8)}
        a, b = st.columns(2)
        material = a.selectbox("Material", ["PVC", "WPC"])
        size_name = b.selectbox("Sheet size in your market", list(SHEET_SIZES), key="sheet_size")
        if SHEET_SIZES[size_name] is None:
            a, b = st.columns(2)
            sheet_w = a.number_input("Sheet width (inches)", 1.0, 240.0, 48.0, 0.5)
            sheet_h = b.number_input("Sheet height (inches)", 1.0, 480.0, 96.0, 0.5)
        else:
            sheet_w, sheet_h = SHEET_SIZES[size_name]
        a, b = st.columns(2, vertical_alignment="bottom")
        kerf = BLADES[a.selectbox("Blade thickness", list(BLADES), help="Each cut turns this much sheet into dust.")]
        turn = b.checkbox("Pieces can be turned sideways", help="Tick this only if the sheet is plain, "
                                                               "with no pattern or grain direction.")
    sheet = {"material": material, "width": sheet_w, "height": sheet_h, "kerf": kerf, "allow_rotation": turn}
    if min(wall.values()) >= 1:
        full = math.ceil(wall["width"] / sheet_w - 1e-9) * math.ceil(wall["height"] / sheet_h - 1e-9)
        show(f'<div class="sw-draw"><p class="sw-cap">Without a plan: {full} full sheet{"s" * (full != 1)}</p>'
                     f'{wall_svg(wall, sheet=sheet)}</div>', picture)
if min(wall.values()) < 1:
    theme.tape(progress, 0)
    st.error("Enter the wall's width and height to continue.")
    st.stop()

# ------------------------------------------------------------------ 2. openings
theme.section(2, "Doors, windows and other openings", "Mark every part of the wall that needs no sheet.")
with st.container(key="panel_openings"):
    how = st.radio("How do you want to add them?", ["Use a wall photo", "Type the sizes"], horizontal=True, key="how")
    openings = render_vision(wall) if how == "Use a wall photo" else typed_openings(wall)
started = "vision_photo" in st.session_state if how == "Use a wall photo" else st.session_state.get("typed_any")

# ------------------------------------------------------------------ 3. plan
theme.section(3, "Cutting plan", "" if openings is not None else "Finish step 2 first. Your plan will appear here.")
inputs = json.dumps([wall, sheet, openings], sort_keys=True)
saved = st.session_state.get("result")
ready = bool(saved and openings is not None and saved["inputs"] == inputs)
theme.tape(progress, 3 if ready else 2 if openings is not None else 1 if started else 0)
make = st.button("Make my cutting plan", type="primary", disabled=openings is None,
                 help="Finish step 2 first." if openings is None else None)
make = st.session_state.pop("make_now", False) or make
messages = st.container()       # always here, so the tabs below keep their place on every click
if make and openings is not None:
    with messages:
        theme.scroll_to("plan")
    try:
        with messages.status("Working on your plan...", expanded=True) as status:
            st.write(f"**Rules agent:** reading the {material} installation guides")
            rules = get_rules(material, sorted({o["type"] for o in openings}))
            st.write(f"Found {len(rules['rules'])} rules, each with its source.")
            st.write("**Planner agent:** trying different ways to cut the sheets")
            result = run_planner(wall, openings, sheet, rules)
            st.write(f"Checked {result['checked']} plans and rejected {result['rejected']}. "
                     f"Best plan: {result['best']['sheets_needed']} sheet(s).")
            status.update(label="Your plan is ready", state="complete", expanded=False)
        st.session_state.result = {"inputs": inputs, "rules": rules, "plan": result}
        st.session_state.pop("chosen_plan", None)
        theme.tape(progress, 3)
        if ai_ready() and last_error():
            messages.warning(f"AI did not answer, so the plan was explained without it. ({last_error()})")
    except (ValueError, RuntimeError) as exc:
        st.session_state.pop("result", None)
        messages.error(str(exc))

saved = st.session_state.get("result")
if saved and openings is not None and saved["inputs"] != inputs:
    st.warning("You changed something. Press **Make my cutting plan** again to update the plan.")
elif saved and openings is not None:
    options, best = saved["plan"]["options"], saved["plan"]["best"]
    plan = best
    with st.container(key="panel_plan"):
        result_place = st.container()
        if len(options) > 1:
            def describe(i: int) -> str:
                p = options[i]
                name = f"{p['sheets_needed']} sheets, {len(p['pieces'])} pieces, {feet(p['joint_length'])} of joints"
                return name + (" (recommended)" if p is best else "")
            chosen = st.selectbox("Plan", range(len(options)), index=options.index(best), format_func=describe,
                                  key="chosen_plan", help="Fewer pieces means less cutting and fewer joints on the wall.")
            plan = options[chosen]
        render_output(plan, saved["rules"], saved["plan"]["reason"] if plan is best else "", result_place)
    with st.container(key="panel_ask"):
        render_ask(plan, saved["rules"], lambda question: rag.search.search(question, material, k=6))
    with st.expander(f"{material} rules and sources"):
        render_rules(saved["rules"], show_warnings=False)

theme.footer()
