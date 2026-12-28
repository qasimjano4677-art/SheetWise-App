"""Streamlit results screen for SheetWise output."""
from __future__ import annotations

import html
import io
import json
import re
from collections.abc import Callable

import streamlit as st

from core.llm import last_error, transcribe, voice_ready
from core.units import inches

from .agent import ask_guide, get_steps
from .drawings import _piece_size_on_sheet, draw_sheets, draw_wall
from .pdf import make_pdf


# Streamlit reruns the page on every click, so slow work is done once for each plan.
@st.cache_data(show_spinner="Drawing the plan...", max_entries=20)
def _pictures(plan_json: str) -> tuple[bytes, list[bytes]]:
    def png(fig) -> bytes:
        buffer = io.BytesIO()
        fig.savefig(buffer, format="png", dpi=150)
        return buffer.getvalue()
    plan = json.loads(plan_json)
    return png(draw_wall(plan)), [png(fig) for fig in draw_sheets(plan)]


@st.cache_data(show_spinner="Making the PDF...", max_entries=20)
def _pdf(plan_json: str, rules_json: str, steps_en: list[str], steps_ur: list[str]) -> bytes:
    return make_pdf(json.loads(plan_json), json.loads(rules_json), steps_en, steps_ur)


def _cut_rows(plan: dict) -> list[dict]:
    rows = []
    for p in plan.get("pieces", []):
        cw, ch = _piece_size_on_sheet(p)
        rows.append({
            "Piece": p.get("id"), "Sheet": p.get("sheet_no"),
            "Cut width": inches(cw), "Cut height": inches(ch),
            "From sheet's left": inches(p.get("sheet_x")), "From sheet's bottom": inches(p.get("sheet_y")),
            "From wall's left": inches(p.get("wall_x")), "From floor": inches(p.get("wall_y")),
            "Turned sideways": "Yes" if p.get("rotated") else "No",
        })
    return rows


def _urdu(text: str) -> None:
    safe = html.escape(text)
    st.markdown(f"<div dir='rtl' lang='ur' style='text-align:right;line-height:2'>{safe}</div>",
                unsafe_allow_html=True)


LANGUAGES = {"Same as my question": "auto", "English": "en", "اردو": "ur"}


def _show(text: str) -> None:
    """Urdu is shown right-to-left, everything else as normal text."""
    _urdu(text) if re.search(r"[\u0600-\u06ff]", text) else st.write(text)


@st.fragment        # only this box reruns when someone asks, so the answer comes faster
def render_ask(plan: dict, rules: dict | None, find_notes: Callable[[str], list[dict]] | None = None) -> None:
    """Ask by typing or by voice about the plan, the steps or the material."""
    st.subheader("Ask about your plan")
    voice = voice_ready()
    st.caption("Type your question" + (", or press the microphone and speak in Urdu or English. " if voice else ". ")
               + "You can ask about any step, size, piece or installation rule.")
    plan_id = json.dumps(plan, sort_keys=True)
    if st.session_state.get("ask_plan") != plan_id:
        st.session_state.ask_plan, st.session_state.ask_history = plan_id, []
    history = st.session_state.ask_history
    language = st.radio("Answer in", list(LANGUAGES), horizontal=True, key="ask_language")
    messages = st.container()
    with messages:
        for question, answer in history:
            with st.chat_message("user"):
                _show(question)
            with st.chat_message("assistant"):
                _show(answer)
    entry = st.chat_input("Example: What does 17.25 mean in step 2?", key="ask_input", accept_audio=voice)
    if not entry:
        return
    question = (entry if isinstance(entry, str) else entry.text or "").strip()
    audio = None if isinstance(entry, str) else getattr(entry, "audio", None)
    with messages:
        if audio is not None:
            with st.spinner("Listening..."):
                spoken = transcribe(audio.getvalue())
            if not spoken and not question:
                st.error("I could not hear the question. Please speak again, or type it."
                         + (f" ({last_error()})" if last_error() else ""))
                return
            question = f"{question} {spoken}".strip()
        if not question:
            return
        with st.chat_message("user"):
            _show(question)
        with st.chat_message("assistant"):
            with st.spinner("Checking your plan..."):
                notes = find_notes(question) if find_notes else []
                answer = ask_guide(question, plan, rules, LANGUAGES[language], notes, history)
            _show(answer)
    history.append((question, answer))


def render_output(plan: dict, rules: dict | None) -> None:
    """Render all result tabs, warnings, steps, guide, and PDF download."""
    sheets, rough = int(plan.get("sheets_needed", 0)), int(plan.get("rough_sheets", 0))
    saved = rough - sheets
    c1, c2, c3 = st.columns(3)
    c1.metric("Sheets to buy", sheets, border=True)
    c2.metric("Rough method", f"{rough} sheets", border=True)
    c3.metric("Waste", f"{plan.get('waste_percent', 0)}%", border=True,
              help=f"The rough method wastes {plan.get('rough_waste_percent', 0)}%. Part of our waste is "
                   "leftover that you can reuse.")
    if saved > 0:
        st.success(f"SheetWise saves {saved} sheet(s). Waste drops from "
                   f"{plan.get('rough_waste_percent')}% to {plan.get('waste_percent')}%.")
    else:
        st.info("No sheet is saved on this wall, but the plan still shows exactly where to cut.")

    notes = list(dict.fromkeys(list((rules or {}).get("warnings", []) or []) + list(plan.get("notes", []) or [])))
    if notes:
        st.warning("**Check before cutting**\n\n" + "\n".join(f"- {n}" for n in notes))
    if not plan.get("pieces"):
        return

    plan_json, rules_json = json.dumps(plan, sort_keys=True), json.dumps(rules, sort_keys=True)
    steps_en, steps_ur = get_steps(plan, rules, "en"), get_steps(plan, rules, "ur")
    wall_png, sheet_pngs = _pictures(plan_json)
    st.download_button("Download PDF", data=_pdf(plan_json, rules_json, steps_en, steps_ur),
                       file_name="sheetwise_cutting_plan.pdf", mime="application/pdf", type="primary",
                       on_click="ignore")

    tabs = st.tabs(["Wall", "Sheets", "Cut list", "Steps"])
    with tabs[0]:
        st.image(wall_png, width="stretch")
    with tabs[1]:
        for start in range(0, len(sheet_pngs), 2):
            for column, png in zip(st.columns(2), sheet_pngs[start:start + 2]):
                column.image(png, width="stretch")
    with tabs[2]:
        st.dataframe(_cut_rows(plan), width="stretch", hide_index=True)
        st.caption(f"{len(plan['pieces'])} pieces. All sizes are in inches.")
    with tabs[3]:
        st.markdown("**Measure again before you cut.** 17.25 in means 17 and a quarter inches (17 inches and 2 soot). "
                    "If a step is not clear, ask below.")
        language = st.radio("Language", ["English", "اردو"], horizontal=True, key="output_steps_language")
        for i, step in enumerate(steps_en if language == "English" else steps_ur, 1):
            st.markdown(f"{i}. {step}") if language == "English" else _urdu(f"{i}۔ {step}")
