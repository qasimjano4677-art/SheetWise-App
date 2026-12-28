"""Streamlit rendering helpers for the SheetWise rules agent."""
from __future__ import annotations
import streamlit as st
from .agent import ask_rules


def render_rules(rules: dict, show_warnings: bool = True) -> None:
    st.subheader(f"{rules.get('material', 'Material')} material rules")
    st.write("**Panel rotation:** " + ("Allowed by a cited guide" if rules.get("allow_rotation") else "Not confirmed; treat as not allowed"))
    clearances = rules.get("clearances", {})
    if clearances:
        st.write("**Opening clearances (inches)**")
        for kind, value in clearances.items():
            st.write(f"- {kind}: {value if value is not None else 'Not found — check manually'}")
    st.write("**Guide notes**")
    if rules.get("rules"):
        for rule in rules["rules"]:
            st.write(f"- {rule.get('text', '')}")
            if rule.get("url"):
                st.markdown(f"  Source: [{rule.get('source', 'Guide')}]({rule['url']})")
            else:
                st.caption(f"Source: {rule.get('source', 'Guide')}")
    else:
        st.info("No guides have been added yet. Add real source notes in rag/docs/.")
    if show_warnings:
        for warning in rules.get("warnings", []):
            st.warning(warning)


def render_ask_box(material: str) -> None:
    st.subheader("Ask the installer guide")
    with st.form("rag_question_form"):
        question = st.text_input("Your question", placeholder="e.g. What fixing method does the PVC guide recommend?")
        submitted = st.form_submit_button("Search guides")
    if submitted:
        if not question.strip():
            st.info("Type a question first.")
            return
        result = ask_rules(question, material=material)
        if result["found"]:
            st.write(result["answer"])
            for source in result["sources"]:
                if source.get("url"):
                    st.markdown(f"Source: [{source['source']}]({source['url']})")
                else:
                    st.caption(f"Source: {source['source']}")
        else:
            st.info(result["answer"])
