"""Streamlit rendering helpers for the SheetWise rules agent."""
from __future__ import annotations

from html import escape

import streamlit as st

from ui.drawings import SHORT
from ui.lang import message, t, urdu

from .agent import ask_rules, rules_in_urdu


def render_rules(rules: dict, show_warnings: bool = True) -> None:
    """The rules used for this plan, each with a link to its guide."""
    st.write(t("**Turning panels sideways:** a guide says it is fine.") if rules.get("allow_rotation") else
             t("**Turning panels sideways:** not confirmed by the guides, so do it only with plain sheets."))
    for kind, value in rules.get("clearances", {}).items():
        name = t(SHORT.get(kind, "Other"))
        st.write(t("**Gap around {name}:** {value} in", name=name, value=value) if value is not None else
                 t("**Gap around {name}:** not in the guides, so check it by hand.", name=name))
    if rules.get("rules"):
        items = ""
        for rule in rules_in_urdu(rules["rules"]) if urdu() else rules["rules"]:
            source, url = escape(str(rule.get("source", "Guide"))), str(rule.get("url") or "")
            link = (f'<a href="{escape(url)}" target="_blank" rel="noopener">{source}</a>'
                    if url.startswith("http") else f"<span>{source}</span>")
            items += f"<li>{escape(str(rule.get('text', '')))}{link}</li>"
        st.html(f'<ul class="sw-rules">{items}</ul>')
    else:
        st.info(t("No guides have been added yet. Add real source notes in rag/docs/."))
    if show_warnings:
        for warning in rules.get("warnings", []):
            st.warning(message(warning))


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
