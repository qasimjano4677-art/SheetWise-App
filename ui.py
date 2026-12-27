"""Streamlit results screen for SheetWise output."""
from __future__ import annotations

import streamlit as st
import pandas as pd

from .agent import get_steps, ask_guide
from .drawings import draw_wall, draw_sheets, _piece_size_on_sheet
from .pdf import make_pdf


def _cut_rows(plan: dict) -> list[dict]:
    rows = []
    for p in plan.get("pieces", []):
        cw, ch = _piece_size_on_sheet(p)
        rows.append({
            "Piece": p.get("id"), "Sheet": p.get("sheet_no"),
            "Wall x (in)": p.get("wall_x"), "Wall y (in)": p.get("wall_y"),
            "Width on sheet (in)": cw, "Height on sheet (in)": ch,
            "Sheet x (in)": p.get("sheet_x"), "Sheet y (in)": p.get("sheet_y"),
            "Rotated": bool(p.get("rotated")),
        })
    return rows


def render_output(plan: dict, rules: dict | None) -> None:
    """Render all result tabs, warnings, steps, guide, and PDF download."""
    st.header("SheetWise — Your cutting plan")
    sheets = plan.get("sheets_needed", 0)
    waste = plan.get("waste_percent", "N/A")
    rough = plan.get("rough_sheets", "N/A")
    rough_waste = plan.get("rough_waste_percent", "N/A")
    c1, c2, c3 = st.columns(3)
    c1.metric("Sheets to buy", sheets)
    c2.metric("Waste", f"{waste}%")
    if rough != "N/A" and rough_waste != "N/A":
        c3.metric("Rough method", f"{rough} sheets · {rough_waste}% waste")
    else:
        c3.metric("Rough method", "Not supplied")
    if isinstance(rough, (int, float)) and isinstance(sheets, (int, float)):
        if rough > sheets:
            st.success(f"SheetWise saves {rough - sheets} sheet(s) compared with the rough method.")
        else:
            st.info("There is no sheet saving compared with the rough method.")

    warnings = list((rules or {}).get("warnings", []) or []) + list(plan.get("notes", []) or [])
    if warnings:
        st.warning("Warnings and plan notes\n\n" + "\n".join(f"• {w}" for w in warnings))
    if rules and rules.get("rules"):
        st.subheader("Material rules and sources")
        for rule in rules["rules"]:
            source = rule.get("source", "Source not specified")
            url = rule.get("url", "")
            st.markdown(f"- {rule.get('text', '')} — **{source}**" +
                        (f" ([source]({url}))" if url else ""))

    steps_en = get_steps(plan, rules, "en")
    steps_ur = get_steps(plan, rules, "ur")
    tabs = st.tabs(["Wall", "Sheets", "Cut list", "Steps", "Ask the guide"])
    with tabs[0]:
        st.pyplot(draw_wall(plan), clear_figure=True)
    with tabs[1]:
        figures = draw_sheets(plan)
        if not figures:
            st.info("No sheet cutting figures are available.")
        for fig in figures:
            st.pyplot(fig, clear_figure=True)
    with tabs[2]:
        st.dataframe(_cut_rows(plan), use_container_width=True, hide_index=True)
        st.caption(f"Total pieces: {len(plan.get('pieces', []))}")
    with tabs[3]:
        st.subheader("English")
        for i, step in enumerate(steps_en, 1):
            st.write(f"{i}. {step}")
        st.subheader("اردو")
        for step in steps_ur:
            st.markdown(f"<div dir='rtl' style='text-align:right'>{step}</div>",
                        unsafe_allow_html=True)
    with tabs[4]:
        language = st.radio("Answer language", ["English", "اردو"], horizontal=True)
        question = st.text_input("Ask about this cutting plan or its supplied rules")
        if st.button("Ask", type="primary", disabled=not question.strip()):
            answer = ask_guide(question, plan, rules, "en" if language == "English" else "ur")
            if language == "اردو":
                st.markdown(f"<div dir='rtl' style='text-align:right'>{answer}</div>",
                            unsafe_allow_html=True)
            else:
                st.write(answer)

    pdf_bytes = make_pdf(plan, rules, steps_en, steps_ur)
    st.download_button("Download PDF", data=pdf_bytes,
                       file_name="sheetwise_cutting_report.pdf",
                       mime="application/pdf", type="primary")
