"""Small page that shows the cutting engine on its own.

Run from the project folder:  python -m streamlit run engine/demo.py
"""
import streamlit as st

from engine.agent import run_planner
from engine.checker import check_plan

st.set_page_config(page_title="SheetWise Engine Demo", page_icon="📐")
st.title("SheetWise: cutting engine")
a, b, c, d = st.columns(4)
wall = {"width": a.number_input("Wall width (in)", 1.0, value=120.0), "height": b.number_input("Wall height (in)", 1.0, value=96.0)}
sheet = {"material": "PVC", "width": c.number_input("Sheet width (in)", 1.0, value=48.0),
         "height": d.number_input("Sheet height (in)", 1.0, value=96.0), "kerf": 0.125, "allow_rotation": False}
rows = st.data_editor([{"type": "door", "x": 0.0, "y": 0.0, "width": 36.0, "height": 84.0},
                       {"type": "window", "x": 60.0, "y": 36.0, "width": 48.0, "height": 48.0}], num_rows="dynamic")
try:
    result = run_planner(wall, rows, sheet)
    st.success(f"{result['best']['sheets_needed']} sheet(s) needed. {result['reason']}")
    st.write("Problems found by the checker:", check_plan(result["best"]) or "none")
    st.dataframe(result["best"]["pieces"])
    st.write(f"{len(result['options'])} different plans were possible.")
    st.json(result["best"], expanded=False)
except (ValueError, RuntimeError, TypeError) as exc:
    st.error(str(exc))
