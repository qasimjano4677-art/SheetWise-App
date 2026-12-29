"""Streamlit results screen for SheetWise output."""
from __future__ import annotations

import html
import json
import re
from collections.abc import Callable

import streamlit as st

from core.llm import last_error, transcribe, voice_ready
from core.units import inches
from ui.drawings import cutting_map, one_piece, show
from ui.lang import choice_key, message, size as feet, t, urdu

from .agent import ask_guide, get_steps
from .drawings import PALETTE, _piece_size_on_sheet
from .pdf import make_pdf


# Streamlit reruns the page on every click, so the PDF is made once for each plan.
@st.cache_data(show_spinner=False, max_entries=20)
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
            "Turned sideways": t("Yes" if p.get("rotated") else "No"),
        })
    return [{t(name): value for name, value in row.items()} for row in rows]


def _urdu(text: str) -> None:
    safe = html.escape(text)
    st.markdown(f"<div class='sw-urdu' dir='rtl' lang='ur'>{safe}</div>",
                unsafe_allow_html=True)


LANGUAGES = {"Same as my question": "auto", "English": "en", "اردو": "ur"}


def _show(text: str) -> None:
    """Urdu is shown right-to-left, everything else as normal text."""
    _urdu(text) if re.search(r"[\u0600-\u06ff]", text) else st.write(text)


@st.fragment        # only this box reruns when someone asks, so the answer comes faster
def render_ask(plan: dict, rules: dict | None, find_notes: Callable[[str], list[dict]] | None = None) -> None:
    """Ask by typing or by voice about the plan, the steps or the material."""
    voice = voice_ready()
    st.caption(t("Type your question, or press the microphone and speak in Urdu or English. You can ask about any step, "
                 "size, piece or installation rule.") if voice else
               t("Type your question. You can ask about any step, size, piece or installation rule."))
    plan_id = json.dumps(plan, sort_keys=True)
    if st.session_state.get("ask_plan") != plan_id:
        st.session_state.ask_plan, st.session_state.ask_history = plan_id, []
    history = st.session_state.ask_history
    language = st.radio(t("Answer in"), list(LANGUAGES), horizontal=True, key=choice_key("ask_language"),
                        format_func=t)
    messages = st.container()
    with messages:
        for question, answer in history:
            with st.chat_message("user", avatar=":material/person:"):
                _show(question)
            with st.chat_message("assistant", avatar=":material/handyman:"):
                _show(answer)
    entry = st.chat_input(t("Example: What does 17.25 mean in step 2?"), key="ask_input", accept_audio=voice)
    if not entry:
        return
    question = (entry if isinstance(entry, str) else entry.text or "").strip()
    audio = None if isinstance(entry, str) else getattr(entry, "audio", None)
    with messages:
        if audio is not None:
            with st.spinner(t("Listening...")):
                spoken = transcribe(audio.getvalue())
            if not spoken and not question:
                st.error(t("I could not hear the question. Please speak again, or type it.")
                         + (f" ({last_error()})" if last_error() else ""))
                return
            question = f"{question} {spoken}".strip()
        if not question:
            return
        with st.chat_message("user", avatar=":material/person:"):
            _show(question)
        with st.chat_message("assistant", avatar=":material/handyman:"):
            with st.spinner(t("Checking your plan...")):
                notes = find_notes(question) if find_notes else []
                answer = ask_guide(question, plan, rules, LANGUAGES[language], notes, history)
            _show(answer)
    history.append((question, answer))


def _pile(count: int, used: float, color: str, gone: int = 0) -> str:
    """Little sheets, coloured up to the part that ends up on the wall."""
    count = min(count, 40)
    return (f'<div class="pile" style="--fill:{color};--used:{max(0, min(100, used)):.0f}%">'
            + "".join(f'<i style="--k:{k}"{"" if k < count else ' class="gone"'}></i>' for k in range(count + min(gone, 40)))
            + "</div>")


def _result(plan: dict, reason: str) -> None:
    """The answer first: how many sheets to buy, next to the rough method."""
    sheets, rough = int(plan["sheets_needed"]), int(plan["rough_sheets"])
    waste, rough_waste = plan["waste_percent"], plan["rough_waste_percent"]
    size = f"{feet(plan['sheet']['width'])} × {feet(plan['sheet']['height'])} {plan['sheet']['material']}"
    saved = rough - sheets
    told = (t("That is 1 sheet fewer than covering the wall with full sheets.") if saved == 1 else
            t("That is {n} sheets fewer than covering the wall with full sheets.", n=saved) if saved > 0 else
            t("No sheet is saved on this wall, but the plan still shows exactly where to cut."))
    if reason and urdu():           # the AI explains in English, so the Urdu reason is written from the plan
        reason = t("It uses {n} pieces, the simplest of the plans that need the fewest sheets.", n=len(plan["pieces"]))
    buy = t("Buy 1 sheet") if sheets == 1 else t("Buy {n} sheets", n=sheets)
    line = lambda n, lost: (t("1 sheet, {waste}% waste", waste=lost) if n == 1 else
                            t("{n} sheets, {waste}% waste", n=n, waste=lost))
    st.html(
        f'<div class="sw-result"><div><p class="big">{buy}</p>'
        f'<p class="why">{html.escape(size)}{"۔" if urdu() else "."} {told} {html.escape(reason)}</p></div>'
        f'<div class="sw-vs"><div><p><b>{t("Without a plan")}</b><br><small>{line(rough, rough_waste)}</small></p>'
        f'{_pile(rough, 100 - rough_waste, "#C4CBD6")}</div>'
        f'<div><p><b>SheetWise</b><br><small>{line(sheets, waste)}</small></p>'
        f'{_pile(sheets, 100 - waste, "#FFC928", max(0, saved))}</div></div></div>')


def _step_list(plan: dict, steps: list[str], urdu: bool) -> None:
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(plan["pieces"]))]
    items = "".join(f'<li><b style="background:{color}">{html.escape(str(p["id"]))}</b><span>{html.escape(step)}</span></li>'
                    for p, color, step in zip(plan["pieces"], colors, steps))
    st.html(f'<ol class="sw-steps" {"dir=rtl lang=ur" if urdu else "dir=ltr"}>{items}</ol>')


@st.fragment        # only this part reruns when the user moves to the next piece
def _one_by_one(plan: dict, steps: list[str], urdu_steps: bool) -> None:
    """Follow the plan one piece at a time, for use beside the saw."""
    state, pieces = st.session_state, plan["pieces"]
    plan_id = json.dumps(plan, sort_keys=True)
    if state.get("piece_plan") != plan_id:
        state.piece_plan, state.piece_at = plan_id, 0
    at = min(state.piece_at, len(pieces) - 1)

    def move(by: int) -> None:
        state.piece_at = at + by
    piece = pieces[at]
    color = PALETTE[at % len(PALETTE)]
    st.html(f'<div class="sw-now"><b style="background:{color}">{html.escape(str(piece["id"]))}</b><div><p class="sw-cap">'
            f'{t("Piece {n} of {total}", n=at + 1, total=len(pieces))}</p><p {"dir=rtl lang=ur" if urdu_steps else "dir=ltr"}>'
            f'{html.escape(steps[at])}</p></div></div>')
    with st.container(horizontal=True, horizontal_alignment="distribute", key="piece_nav"):
        st.button(t("Previous piece"), key="piece_back", on_click=move, args=(-1,), disabled=at == 0)
        st.button(t("Next piece"), key="piece_next", on_click=move, args=(1,), disabled=at == len(pieces) - 1, type="primary")
    show(one_piece(plan, piece))


def render_output(plan: dict, rules: dict | None, reason: str = "", before_map: Callable[[], None] | None = None,
                  more_tabs: list[tuple[str, Callable[[], None]]] = ()) -> None:
    """The result, warnings and PDF button, then the map, the steps and the cut list in tabs."""
    pieces = plan.get("pieces")
    with st.container(key="panel_plan"):
        _result(plan, reason)
        if pieces:
            plan_json, rules_json = json.dumps(plan, sort_keys=True), json.dumps(rules, sort_keys=True)
            steps_en, steps_ur = get_steps(plan, rules, "en"), get_steps(plan, rules, "ur")
            with st.spinner(t("Making the PDF...")):
                pdf = _pdf(plan_json, rules_json, steps_en, steps_ur)
            st.download_button(t("Download PDF"), data=pdf, key="download_pdf",
                               file_name="sheetwise_cutting_plan.pdf", mime="application/pdf", type="primary",
                               on_click="ignore", icon=":material/download:")
    notes = list(dict.fromkeys(list((rules or {}).get("warnings", []) or []) + list(plan.get("notes", []) or [])))
    if notes:
        st.html('<div class="sw-warn"><p>' + t("Check before cutting") + '</p><ul>'
                + "".join(f"<li>{html.escape(message(str(n)))}</li>" for n in notes) + "</ul></div>")
    if not pieces:
        return
    tabs = st.tabs([t("Cutting map"), t("Cut piece by piece"), t("Cut list"), *(name for name, _ in more_tabs)])
    with tabs[0]:
        if before_map:
            before_map()
        cutting_map(plan)
        st.caption(t("All sizes are in inches. The numbers along a sheet's edges show where each piece starts. Striped red "
                     "areas need no sheet, and striped grey areas are leftover."))
    with tabs[1]:
        st.markdown(t("**Measure again before you cut.** 17.25 in means 17 and a quarter inches (17 inches and 2 soot)."))
        language = st.radio(t("Language"), ["English", "اردو"], horizontal=True, key="output_steps_language")
        steps, in_urdu = (steps_en, False) if language == "English" else (steps_ur, True)
        _one_by_one(plan, steps, in_urdu)
        with st.expander(t("All steps in one list")):
            _step_list(plan, steps, in_urdu)
    with tabs[2]:
        st.dataframe(_cut_rows(plan), width="stretch", hide_index=True)
        st.caption(t("{n} pieces. All sizes are in inches.", n=len(pieces)))
    for tab, (_, draw) in zip(tabs[3:], more_tabs):
        with tab:
            draw()
