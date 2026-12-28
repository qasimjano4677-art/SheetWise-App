"""Small standalone demo for the SheetWise RAG component."""
import streamlit as st
from rag.agent import get_rules
from rag.ui import render_rules, render_ask_box
from rag.search import build_index

st.set_page_config(page_title="SheetWise — Material Rules", page_icon="📐")
st.title("SheetWise: Material Rules")
st.caption("Demo for the RAG component. Add real guide notes to rag/docs to see sourced rules.")

with st.sidebar:
    material = st.selectbox("Material", ["PVC", "WPC"])
    opening_types = st.multiselect(
        "Openings on this wall",
        ["door", "window", "ac", "switchboard", "rack", "other"],
        default=["door", "window"],
    )
    if st.button("Rebuild guide index"):
        count = build_index()
        st.success(f"Index ready: {count} text chunk(s).")

rules = get_rules(material, opening_types)
render_rules(rules)
st.divider()
render_ask_box(material)
