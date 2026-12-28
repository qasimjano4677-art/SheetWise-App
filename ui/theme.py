"""Header, tape measure, section titles, footer and page style."""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from .drawings import opening_show, show
from .lang import change_language, t, urdu

STEPS = [("wall", "Wall and sheet"), ("openings", "Openings"), ("plan", "Cutting plan")]
LOGO = ('<svg viewBox="0 0 34 34" aria-hidden="true"><rect x="2" y="2" width="30" height="30" rx="3" fill="#FFC928"/>'
        '<path d="M2 21h17V2" fill="none" stroke="#17233B" stroke-width="2.6"/>'
        '<path d="M19 21h13" stroke="#17233B" stroke-width="2.6" stroke-dasharray="3 2.4"/></svg>')
TICK = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 8.5l3.6 3.6 7.4-8" fill="none" stroke="currentColor" '
        'stroke-width="2.6"/></svg>')


def apply_style() -> None:
    st.html(f"<style>{Path(__file__).with_name('style.css').read_text(encoding='utf-8')}</style>")


def header() -> None:
    if urdu():
        st.html('<span class="sw-rtl" lang="ur"></span>')      # turns the page right-to-left in style.css
    with st.container(key="top"):
        brand, choice = st.columns([3, 1], vertical_alignment="center")
        with brand:
            show(f'<div class="sw-brand">{LOGO}SheetWise</div>')
        with choice.container(key="lang_box"):
            st.radio("Language / زبان", ["en", "ur"], format_func={"en": "English", "ur": "اردو"}.get, horizontal=True,
                     key="lang", label_visibility="collapsed", on_change=change_language)
        text, picture = st.columns([1, 1.12], gap="large", vertical_alignment="center")
        with text:
            st.html(f'<div class="sw-hero"><h1>{t("Know how many wall sheets to buy, and exactly where to cut them")}</h1>'
                    f'<p>{t("Take a photo of your wall. SheetWise plans around the doors and windows, so less sheet goes to waste.")}'
                    "</p></div>")
            show(f'<a class="sw-start" href="#wall" target="_self">{t("Start with my wall")}</a>')
        with picture:
            show(opening_show())


def ready() -> None:
    """Tell the opening screen that the page is loaded."""
    st.html('<span class="sw-ready"></span>')


def tape(place, done: int) -> None:
    """Pull the tape out as far as the steps that are finished. done is 0 to 3."""
    before = st.session_state.get("tape_done", 0)
    st.session_state.tape_done = done
    width = lambda n: f"{min(100, (n + 1) * 100 / 3):.2f}%"
    items = ""
    for i, (anchor, name) in enumerate(STEPS):
        state = ' class="on"' if i <= done else ""
        current = ' aria-current="step"' if i == min(done, 2) else ""
        items += f'<li{state}><a href="#{anchor}" target="_self"{current}>{TICK if i < done else ""}{t(name)}</a></li>'
    show(f'<nav class="sw-tape" aria-label="{t("Progress")}"><div class="blade" style="--from:{width(before)};'
         f'--to:{width(done)}"></div><ol>{items}</ol></nav>', place)


def section(number: int, title: str, lead: str = "") -> None:
    st.html(f'<div id="{STEPS[number - 1][0]}" class="sw-head"><span class="n">{number}</span><h2>{escape(t(title))}</h2></div>'
            + (f'<p class="sw-lead">{escape(t(lead))}</p>' if lead else ""))


def scroll_to(anchor: str) -> None:
    """Bring a section into view after a button press."""
    count = st.session_state.scroll_count = st.session_state.get("scroll_count", 0) + 1
    st.html(f"<script>/* {count} */ setTimeout(() => document.getElementById('{anchor}')"
            "?.scrollIntoView({behavior: 'smooth', block: 'start'}), 250);</script>", unsafe_allow_javascript=True)


def footer() -> None:
    checks = "".join(f"<li>{t(text)}</li>" for text in (
        "Measure every opening again with a tape. Sizes from a photo are estimates.",
        "Switch off the power before you work near a switchboard.",
        "Keep the leftover pieces. They can cover small gaps on the next wall."))
    show(f'<footer class="sw-foot"><div><div class="sw-brand">{LOGO}SheetWise</div>'
         f'<p>{t("Exact cutting plans for PVC and WPC wall sheets.")}</p></div>'
         f'<div><p class="sw-foot-title">{t("Before you cut")}</p><ul>{checks}</ul></div></footer>')
