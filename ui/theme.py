"""Header, tape measure, section titles, footer and page style."""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from .drawings import measure_picture, opening_show, photo_picture, plan_picture, show
from .lang import change_language, t, urdu

STEPS = ["Wall", "Sheet", "On the wall", "Plan"]
LOGO = ('<svg viewBox="0 0 34 34" aria-hidden="true"><rect x="2" y="2" width="30" height="30" rx="3" fill="#FFC928"/>'
        '<path d="M2 21h17V2" fill="none" stroke="#17233B" stroke-width="2.6"/>'
        '<path d="M19 21h13" stroke="#17233B" stroke-width="2.6" stroke-dasharray="3 2.4"/></svg>')
def apply_style() -> None:
    st.html(f"<style>{Path(__file__).with_name('style.css').read_text(encoding='utf-8')}</style>")


def header(home: bool, go) -> None:
    """The dark band: large with a picture on the start page, slim on every step."""
    if urdu():
        st.html('<span class="sw-rtl" lang="ur"></span>')      # turns the page right-to-left in style.css
    with st.container(key="top"):
        brand, choice = st.columns([3, 1], vertical_alignment="center")
        with brand:
            show(f'<div class="sw-brand">{LOGO}SheetWise</div>')
        with choice.container(key="lang_box"):
            st.radio("Language / زبان", ["en", "ur"], format_func={"en": "English", "ur": "اردو"}.get, horizontal=True,
                     key="lang", label_visibility="collapsed", on_change=change_language)
        if home:
            text, picture = st.columns([1, 1.12], gap="large", vertical_alignment="center")
            with text:
                st.html(f'<div class="sw-hero"><h1>{t("Know how many wall sheets to buy, and exactly where to cut them")}</h1>'
                        f'<p>{t("Covering a wall with PVC or WPC panels? SheetWise plans around the doors and windows, so less sheet goes to waste.")}</p></div>')
                st.button(t("Start with my wall"), key="start", type="primary", on_click=go, args=(1,), icon=":material/straighten:")
            with picture:
                show(opening_show())


def start_page() -> None:
    """What the app does, in three pictures."""
    st.html(f'<h2 class="sw-how">{t("How it works")}</h2>')
    parts = [(measure_picture, "Measure the wall", "Type its width and height, and choose the sheet your shop sells."),
             (photo_picture, "Take a photo", "AI marks the doors, windows and shelves. You check the sizes."),
             (plan_picture, "Buy and cut", "See how many sheets to buy and where to cut each one. Save it as a PDF.")]
    show('<ol class="sw-parts">' + "".join(
        f'<li>{picture()}<div><p class="name"><b>{n}</b>{t(name)}</p><p class="say">{t(text)}</p></div></li>'
        for n, (picture, name, text) in enumerate(parts, start=1)) + "</ol>")


def ready() -> None:
    """Tell the opening screen that the page is loaded."""
    st.html('<span class="sw-ready"></span>')


def tape(step: int, reach: int, go) -> None:
    """The tape is pulled out as far as the current step. Finished steps can be opened again."""
    before = st.session_state.get("tape_at", 0)
    st.session_state.tape_at = step
    width = lambda n: f"{n * 100 / len(STEPS):.2f}%"
    with st.container(key="tape"):
        show(f'<div class="sw-tape"><div class="blade" style="--from:{width(before)};--to:{width(step)}"></div></div>')
        with st.container(key="tape_steps", horizontal=True, gap=None):
            for n, name in enumerate(STEPS, start=1):
                kind = "now" if n == step else "done" if n < step else "later"
                with st.container(key=f"tape_{kind}_{n}"):
                    st.button(f"{n}. {t(name)}", key=f"tape_go_{n}", on_click=go, args=(n,), disabled=n > reach, type="tertiary",
                              width="stretch")


def title(text: str, lead: str = "") -> None:
    st.html(f'<div class="sw-head"><h2>{escape(t(text))}</h2></div>' + (f'<p class="sw-lead">{escape(t(lead))}</p>' if lead else ""))


def buttons(back: tuple | None = None, forward: tuple | None = None, ready: bool = True, quiet: bool = False) -> None:
    """Back and Next, always in the same place at the end of a step."""
    with st.container(key="steps_nav", horizontal=True, horizontal_alignment="distribute"):
        if back:
            step, go = back
            st.button(t("Back"), key="nav_back", on_click=go, args=(step,))
        if forward:
            label, action, *values = forward
            st.button(label, key="nav_next", on_click=action, args=tuple(values), type="secondary" if quiet else "primary",
                      disabled=not ready)


def scroll_to_top() -> None:
    """A new step starts at its top."""
    count = st.session_state.scroll_count = st.session_state.get("scroll_count", 0) + 1
    st.html(f"<script>/* {count} */ document.querySelector('[data-testid=stMain]')?.scrollTo({{top: 0}});</script>",
            unsafe_allow_javascript=True)


def footer() -> None:
    checks = "".join(f"<li>{t(text)}</li>" for text in (
        "Measure every opening again with a tape. Sizes from a photo are estimates.",
        "Switch off the power before you work near a switchboard.",
        "Keep the leftover pieces. They can cover small gaps on the next wall."))
    show(f'<footer class="sw-foot"><div><div class="sw-brand">{LOGO}SheetWise</div>'
         f'<p>{t("Exact cutting plans for PVC and WPC wall sheets.")}</p></div>'
         f'<div><p class="sw-foot-title">{t("Before you cut")}</p><ul>{checks}</ul></div></footer>')
