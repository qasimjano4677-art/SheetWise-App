"""The photo part on its own. Run:  python -m streamlit run vision/demo.py"""
import streamlit as st

from vision.ui import render_vision

st.set_page_config(page_title="SheetWise Vision Demo", page_icon="🧱", layout="wide")
st.title("SheetWise vision demo")
a, b = st.columns(2)
wall = {"width": a.number_input("Wall width (inches)", min_value=0.5, value=120.0, step=0.5),
        "height": b.number_input("Wall height (inches)", min_value=0.5, value=96.0, step=0.5)}
openings = render_vision(wall)
if st.button("Confirm", disabled=openings is None):
    st.json(openings)
