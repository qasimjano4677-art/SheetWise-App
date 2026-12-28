"""Header, tape measure, section titles, footer and page style."""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from .drawings import opening_show, show

STEPS = [("wall", "Wall and sheet"), ("openings", "Openings"), ("plan", "Cutting plan")]
LOGO = ('<svg viewBox="0 0 34 34" aria-hidden="true"><rect x="2" y="2" width="30" height="30" rx="3" fill="#FFC928"/>'
        '<path d="M2 21h17V2" fill="none" stroke="#17233B" stroke-width="2.6"/>'
        '<path d="M19 21h13" stroke="#17233B" stroke-width="2.6" stroke-dasharray="3 2.4"/></svg>')
TICK = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 8.5l3.6 3.6 7.4-8" fill="none" stroke="currentColor" '
        'stroke-width="2.6"/></svg>')


def apply_style() -> None:
    st.html(f"<style>{Path(__file__).with_name('style.css').read_text(encoding='utf-8')}</style>")


def header(on_sample) -> None:
    with st.container(key="top"):
        show(f'<div class="sw-brand">{LOGO}SheetWise</div>')
        text, picture = st.columns([1, 1.12], gap="large", vertical_alignment="center")
        with text:
            st.html('<div class="sw-hero"><h1>Know how many wall sheets to buy, and exactly where to cut them</h1>'
                    "<p>Take a photo of your wall. SheetWise plans around the doors and windows, so less sheet "
                    "goes to waste.</p></div>")
            st.button("Try a sample wall", on_click=on_sample, key="sample")
        with picture:
            show(opening_show())


def tape(place, done: int) -> None:
    """Pull the tape out as far as the steps that are finished. done is 0 to 3."""
    before = st.session_state.get("tape_done", 0)
    st.session_state.tape_done = done
    width = lambda n: f"{min(100, (n + 1) * 100 / 3):.2f}%"
    items = ""
    for i, (anchor, name) in enumerate(STEPS):
        state = ' class="on"' if i <= done else ""
        current = ' aria-current="step"' if i == min(done, 2) else ""
        items += f'<li{state}><a href="#{anchor}"{current}>{TICK if i < done else ""}{name}</a></li>'
    show(f'<nav class="sw-tape" aria-label="Progress"><div class="blade" style="--from:{width(before)};'
               f'--to:{width(done)}"></div><ol>{items}</ol></nav>', place)


def section(number: int, title: str, lead: str = "") -> None:
    st.html(f'<div id="{STEPS[number - 1][0]}" class="sw-head"><span class="n">{number}</span><h2>{escape(title)}</h2></div>'
            + (f'<p class="sw-lead">{escape(lead)}</p>' if lead else ""))


def scroll_to(anchor: str) -> None:
    """Bring a section into view after a button press."""
    count = st.session_state.scroll_count = st.session_state.get("scroll_count", 0) + 1
    st.html(f"<script>/* {count} */ setTimeout(() => document.getElementById('{anchor}')"
            "?.scrollIntoView({behavior: 'smooth', block: 'start'}), 250);</script>", unsafe_allow_javascript=True)


def footer() -> None:
    show(f'<footer class="sw-foot"><div><div class="sw-brand">{LOGO}SheetWise</div>'
            "<p>Sizes from a photo are estimates. Measure every opening with a tape before you cut, and switch off the "
            "power before you work near a switchboard.</p></div>"
            "<dl><dt>Wall photo</dt><dd>Shayan</dd><dt>Material rules</dt><dd>Haleema Sadia</dd>"
            "<dt>Cutting engine</dt><dd>Qasim</dd><dt>Drawings and PDF</dt><dd>Kashaf ul Eman</dd></dl></footer>")
