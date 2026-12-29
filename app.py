"""SheetWise: from a wall photo to an exact sheet cutting plan.

Run:  python -m streamlit run app.py

One step is shown at a time: 0 start page, 1 wall, 2 sheet, 3 things on the wall, 4 cutting plan.
"""
from __future__ import annotations

import streamlit as st

from ui.splash import splash

st.set_page_config(page_title="SheetWise", page_icon="static/icon.png", layout="wide")
splash()                        # shown first, so it covers the page while the parts below load

import json                     # noqa: E402
import math                     # noqa: E402

import core.llm                 # noqa: E402
import rag.search               # noqa: E402
from core.llm import ai_ready, last_error           # noqa: E402
from engine.agent import run_planner                # noqa: E402
from output.ui import render_ask, render_output     # noqa: E402
from rag.agent import get_rules                     # noqa: E402
from rag.ui import render_rules                     # noqa: E402
from ui import theme                                # noqa: E402
from ui.drawings import photo_picture, plain_picture, show, type_picture, wall_svg      # noqa: E402
from ui.lang import CHOICES, choice_key, message, size, t       # noqa: E402
from vision import items as things                  # noqa: E402
from vision.ui import render_vision                 # noqa: E402

state = st.session_state
theme.apply_style()


@st.cache_resource(show_spinner=False)
def warm_up() -> None:
    """Load slow parts in the background as soon as the app opens."""
    core.llm.warm_up()
    rag.search.warm_up()


warm_up()

MATERIALS = {"PVC": "Plastic sheet. Light, and water does not harm it. Good for kitchens, bathrooms and damp walls.",
             "WPC": "Wood powder mixed with plastic. Stronger and heavier, and looks like wood. Good for living rooms and shops.",
             "I am not sure": "No problem. The number of sheets and the cuts are the same for both."}
SHEET_SIZES = {"4 × 8 ft": (48.0, 96.0), "4 × 10 ft": (48.0, 120.0), "3 × 8 ft": (36.0, 96.0),
               "2 × 8 ft": (24.0, 96.0), "Other size": None}
BLADES = {"0.125 in (common saw)": 0.125, "0.0625 in (thin blade)": 0.0625, "0.1875 in (thick blade)": 0.1875,
          "0 (knife or score-and-snap)": 0.0}
DEFAULTS = {"step": 0, "wall_w_ft": 10, "wall_w_in": 0.0, "wall_h_ft": 8, "wall_h_in": 0.0, "sheet_w": 48.0, "sheet_h": 96.0,
            "turn": False}
FIRST = {"material": "PVC", "sheet_size": "4 × 8 ft", "blade": "0.125 in (common saw)"}


# ------------------------------------------------------------------ what the user has chosen so far
def keep_choices() -> None:
    """Streamlit forgets a widget that is not on the page, so its value is stored again on every run."""
    for name, value in DEFAULTS.items():
        state.setdefault(name, value)
    for name, value in FIRST.items():
        state.setdefault(choice_key(name), value)
    for name in [*DEFAULTS, *CHOICES, *(f"{c}_ur" for c in CHOICES), "output_steps_language"]:
        if name in state:
            state[name] = state[name]


def the_wall() -> dict:
    return {"width": state.wall_w_ft * 12 + state.wall_w_in, "height": state.wall_h_ft * 12 + state.wall_h_in}


def the_sheet() -> dict:
    width, height = SHEET_SIZES[state[choice_key("sheet_size")]] or (state.sheet_w, state.sheet_h)
    material = state[choice_key("material")]
    return {"material": material if material in ("PVC", "WPC") else "PVC or WPC", "width": width, "height": height,
            "kerf": BLADES[state[choice_key("blade")]], "allow_rotation": state.turn}


def the_openings() -> list | None:
    """The things on the wall, or None while something is missing."""
    how = state.get("how")
    if how == "plain":
        return []
    if how is None or not things.items(how) or things.problems(how, the_wall()):
        return None
    return things.to_openings(how)


def go(step: int) -> None:
    state.step = step
    state.moved = True


def confirm() -> None:
    state.confirmed = json.dumps([the_wall(), the_openings()])
    go(4)


def start_again() -> None:
    for name in list(state):
        if name not in ("lang", "output_steps_language"):
            del state[name]
    state.step, state.moved = 1, True


def reach() -> int:
    """The last step that can be opened now."""
    if min(the_wall().values()) < 1:
        return 1
    openings = the_openings()
    return 4 if openings is not None and state.get("confirmed") == json.dumps([the_wall(), openings]) else 3


# ------------------------------------------------------------------ 1. wall
def wall_step() -> None:
    theme.title("How big is your wall?", "Measure the whole wall with a tape, from one side to the other and from the floor to "
                "the ceiling. Include the doors and windows.")
    form, picture = st.columns([1, 1.25], gap="large")
    with form:
        for name, label in (("wall_w", "Width, side to side"), ("wall_h", "Height, floor to ceiling")):
            st.html(f'<p class="sw-field">{t(label)}</p>')
            a, b = st.columns(2)
            a.number_input(t("Feet"), 0, 200, step=1, key=f"{name}_ft")
            b.number_input(t("Inches"), 0.0, 11.9375, step=0.5, key=f"{name}_in", format="%g")
    wall = the_wall()
    ok = min(wall.values()) >= 1
    if ok:
        show(f'<div class="sw-draw">{wall_svg(wall, person=True)}<p class="sw-note">'
             f'{t("The person is 5 ft 6 in tall. If your wall looks wrong beside them, check the numbers.")}</p></div>', picture)
    else:
        st.error(t("Enter the wall's width and height to continue."))
    theme.buttons(back=(0, go), forward=(t("Next: choose the sheet"), go, 2), ready=ok)


# ------------------------------------------------------------------ 2. sheet
def sheet_step() -> None:
    wall = the_wall()
    theme.title("Which sheet will you buy?", "These are the panels that cover the wall. Ask your shop which ones they have.")
    st.radio(t("Material"), list(MATERIALS), key=choice_key("material"), format_func=t, horizontal=True,
             captions=[t(text) for text in MATERIALS.values()])
    form, picture = st.columns([1.5, 1], gap="large")
    with form:
        chosen = st.radio(t("Size of one sheet"), list(SHEET_SIZES), key=choice_key("sheet_size"), format_func=t, horizontal=True,
                          captions=[t(c) for c in ("Common", "For high walls", "Narrow", "Very narrow", "Type it")])
        if SHEET_SIZES[chosen] is None:
            a, b = st.columns(2)
            a.number_input(t("Sheet width (inches)"), 1.0, 240.0, step=0.5, key="sheet_w", format="%g")
            b.number_input(t("Sheet height (inches)"), 1.0, 480.0, step=0.5, key="sheet_h", format="%g")
        with st.expander(t("Saw and pattern (you can skip this)"), icon=":material/tune:"):
            st.selectbox(t("Blade thickness"), list(BLADES), key=choice_key("blade"), format_func=t,
                         help=t("Each cut turns this much sheet into dust."))
            st.checkbox(t("My sheet is plain, so pieces can be turned sideways"), key="turn",
                        help=t("Tick this only if the sheet is plain, with no pattern or grain direction."))
    sheet = the_sheet()
    full = math.ceil(wall["width"] / sheet["width"] - 1e-9) * math.ceil(wall["height"] / sheet["height"] - 1e-9)
    note = t("Without a plan: 1 full sheet") if full == 1 else t("Without a plan: {n} full sheets", n=full)
    show(f'<div class="sw-draw"><p class="sw-cap">{note}</p>{wall_svg(wall, sheet=sheet)}'
         f'<p class="sw-note">{t("Next, we leave out the doors and windows to try to save sheets.")}</p></div>', picture)
    theme.buttons(back=(1, go), forward=(t("Next: what is on the wall"), go, 3))


# ------------------------------------------------------------------ 3. things on the wall
WAYS = {"photo": (photo_picture, "Use a photo", "AI finds the doors, windows and shelves for you. You only check them.", "Use a photo"),
        "typed": (type_picture, "Type the sizes", "Pick a door, window or shelf from a list and type its size.", "Type the sizes"),
        "plain": (plain_picture, "Plain wall", "Nothing is on the wall, so sheets cover all of it.", "My wall is plain")}


def choose_way(way: str | None) -> None:
    state.how = way


def openings_step() -> None:
    wall, how = the_wall(), state.get("how")
    theme.title("What is on your wall?", "Doors, windows, mirrors, shelves and similar things need no sheet, so we plan around them.")
    if how is None:
        for place, (way, (picture, name, text, button)) in zip(st.columns(3, gap="medium"), WAYS.items()):
            with place.container(key=f"way_{way}"):
                show(f'{picture()}<p class="sw-side">{t(name)}</p><p class="say">{t(text)}</p>')
                st.button(t(button), key=f"way_{way}_go", on_click=choose_way, args=(way,), width="stretch",
                          type="primary" if way == "photo" else "secondary")
        if not ai_ready():
            st.info(t("AI is off because no API key has been added. Choose **Type the sizes** to get the full plan and PDF."))
        theme.buttons(back=(2, go))
        return
    with st.container(horizontal=True, gap="medium"):
        st.button(t("Choose another way"), key="way_back", on_click=choose_way, args=(None,), type="tertiary",
                  icon=f":material/arrow_{'forward' if state.get('lang') == 'ur' else 'back'}:")
        photo_tools = st.container(horizontal=True, gap="medium", width="content")
    if how == "photo":
        render_vision(wall, photo_tools)
    elif how == "typed":
        typed_things(wall)
    else:
        show(f'<div class="sw-draw sw-small"><p class="sw-cap">{t("A plain wall. Sheets will cover all of it.")}</p>{wall_svg(wall)}</div>')
    openings = the_openings()
    if openings:
        st.html(f'<p class="sw-measure">{t("Before you go on, measure each thing with a tape and correct its numbers. Sizes from a photo are only estimates.")}</p>')
    busy = how == "photo" and bool(state.get("vision_adding") or state.get("vision_look"))
    if openings is None and not things.items(how):
        theme.buttons(back=(2, go))
        return
    theme.buttons(back=(2, go), forward=(t("Sizes are correct, make my plan") if how != "plain" else t("Make my plan"), confirm),
                  ready=openings is not None and not busy)


def typed_things(wall: dict) -> None:
    form, picture = st.columns([1.15, 1], gap="large")
    with form:
        found = things.items("typed")
        st.html(f'<h3 class="sw-side">{t("Tap what you have on the wall")}</h3>'
                f'<p class="sw-lead">{t("It is added with its usual size. Then type your own size.")}</p>')
        things.type_buttons("typed", lambda kind: things.add_usual("typed", kind, wall))
        if found:
            st.html(f'<h3 class="sw-side sw-gap">{t("On your wall: {n}", n=len(found))}</h3>')
            things.item_list("typed")
            things.item_panel("typed", wall)
        for text in things.problems("typed", wall):
            st.error(text)
    chosen = things.picked("typed")
    with picture:
        show(f'<div class="sw-draw"><p class="sw-cap">{t("Your wall")}</p>'
             f'{wall_svg(wall, found, chosen=found.index(chosen) if chosen else None)}</div>')


# ------------------------------------------------------------------ 4. plan
def plan_step() -> None:
    wall, sheet, openings = the_wall(), the_sheet(), the_openings()
    inputs = json.dumps([wall, sheet, openings], sort_keys=True)
    guide = "WPC" if sheet["material"] == "WPC" else "PVC"
    if state.get("result", {}).get("inputs") != inputs:
        place = st.empty()
        try:
            with place.status(t("Working on your plan..."), expanded=True):
                st.write(t("**Rules agent:** reading the {material} installation guides", material=guide))
                rules = get_rules(guide, sorted({o["type"] for o in openings}))
                st.write(t("Found {n} rules, each with its source.", n=len(rules["rules"])))
                st.write(t("**Planner agent:** trying different ways to cut the sheets"))
                state.result = {"inputs": inputs, "rules": rules, "plan": run_planner(wall, openings, sheet, rules),
                                "error": last_error() if ai_ready() else ""}
        except (ValueError, RuntimeError) as exc:
            state.pop("result", None)
            place.error(message(str(exc)))
            theme.buttons(back=(3, go))
            return
        place.empty()
        for name in ("chosen_plan", "chosen_plan_ur"):
            state.pop(name, None)
    saved = state.result
    options, best = saved["plan"]["options"], saved["plan"]["best"]
    chosen = state.get(choice_key("chosen_plan"), options.index(best))
    plan = options[chosen] if chosen < len(options) else best

    def other_plans() -> None:
        if len(options) < 2:
            return

        def describe(i: int) -> str:
            p = options[i]
            name = t("{sheets} sheets, {pieces} pieces, {joints} of joints", sheets=p["sheets_needed"],
                     pieces=len(p["pieces"]), joints=size(p["joint_length"]))
            return f"{name} {t('(recommended)')}" if p is best else name
        state.setdefault(choice_key("chosen_plan"), options.index(best))
        st.selectbox(t("Plan"), range(len(options)), format_func=describe, key=choice_key("chosen_plan"),
                     help=t("Fewer pieces means less cutting and fewer joints on the wall."))

    def rules_tab() -> None:
        if sheet["material"] not in ("PVC", "WPC"):
            st.info(t("You have not chosen a material yet, so these are the rules for PVC."))
        render_rules(saved["rules"], show_warnings=False)

    render_output(plan, saved["rules"], saved["plan"]["reason"] if plan is best else "", other_plans, [
        (t("Ask a question"), lambda: render_ask(plan, saved["rules"], lambda q: rag.search.search(q, guide, k=6))),
        (t("Fixing rules"), rules_tab)])
    st.caption(t("Checked {checked} plans and rejected {rejected}.", checked=saved["plan"]["checked"],
                 rejected=saved["plan"]["rejected"]))
    if saved["error"]:
        st.warning(t("AI did not answer, so the plan was explained without it. ({error})", error=saved["error"]))
    theme.buttons(back=(3, go), forward=(t("Plan another wall"), start_again), quiet=True)


# ------------------------------------------------------------------ the page
keep_choices()
state.step = min(state.step, reach())
theme.header(state.step == 0, go)
if state.step == 0:
    theme.start_page()
else:
    theme.tape(state.step, reach(), go)
    with st.container(key="page"):
        [wall_step, sheet_step, openings_step, plan_step][state.step - 1]()
if state.pop("moved", False):
    theme.scroll_to_top()
theme.ready()                   # opens the splash screen
if state.step in (0, 4):
    theme.footer()
