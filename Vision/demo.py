"""Standalone Streamlit demo for the SheetWise Vision component."""
import streamlit as st
from vision.ui import render_vision

st.set_page_config(page_title="SheetWise Vision Demo", page_icon="🧱", layout="wide")
st.title("SheetWise — Vision demo")
st.caption("Enter the real wall dimensions in inches, then mark the wall in the photo.")
col1, col2 = st.columns(2)
with col1:
    wall_width = st.number_input("Wall width (inches)", min_value=0.5, value=120.0, step=0.5)
with col2:
    wall_height = st.number_input("Wall height (inches)", min_value=0.5, value=96.0, step=0.5)
wall = {"width": float(wall_width), "height": float(wall_height)}
confirmed = render_vision(wall)
if confirmed is not None:
    st.subheader("Final openings list")
    st.json(confirmed)
