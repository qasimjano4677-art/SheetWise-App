"""Standalone Streamlit demo using the supplied sample plan and rules."""
from __future__ import annotations

import streamlit as st
from output.ui import render_ask, render_output

st.set_page_config(page_title="SheetWise Output Demo", page_icon="📐", layout="wide")

SAMPLE_PLAN = {
    "wall": {"width": 120, "height": 96},
    "sheet": {"material": "PVC", "width": 48, "height": 96, "kerf": 0.125, "allow_rotation": False},
    "openings": [
        {"id": "O1", "type": "door", "x": 0, "y": 0, "width": 36, "height": 84, "confidence": 0.95, "confirmed": True},
        {"id": "O2", "type": "window", "x": 60, "y": 36, "width": 48, "height": 48, "confidence": 0.9, "confirmed": True},
    ],
    "pieces": [
        {"id": "P1", "wall_x": 0, "wall_y": 84, "width": 36, "height": 12, "sheet_no": 2, "sheet_x": 0, "sheet_y": 48.25, "rotated": False},
        {"id": "P2", "wall_x": 36, "wall_y": 0, "width": 24, "height": 96, "sheet_no": 1, "sheet_x": 0, "sheet_y": 0, "rotated": False},
        {"id": "P3", "wall_x": 60, "wall_y": 0, "width": 48, "height": 36, "sheet_no": 2, "sheet_x": 0, "sheet_y": 0, "rotated": False},
        {"id": "P4", "wall_x": 60, "wall_y": 84, "width": 48, "height": 12, "sheet_no": 2, "sheet_x": 0, "sheet_y": 36.125, "rotated": False},
        {"id": "P5", "wall_x": 108, "wall_y": 0, "width": 12, "height": 96, "sheet_no": 1, "sheet_x": 24.125, "sheet_y": 0, "rotated": False},
    ],
    "sheets_needed": 2,
    "rough_sheets": 3,
    "used_area": 6192,
    "waste_area": 3024,
    "waste_percent": 32.8,
    "rough_waste_percent": 55.2,
    "notes": [],
}
SAMPLE_RULES = {
    "material": "PVC",
    "allow_rotation": False,
    "clearances": {"switchboard": None, "ac": None},
    "rules": [
        {"text": "SAMPLE ONLY: example rule text", "source": "Sample guide", "url": "https://example.com"}
    ],
    "warnings": ["No clearance found for switchboard. Check it manually."],
}

render_output(SAMPLE_PLAN, SAMPLE_RULES)
render_ask(SAMPLE_PLAN, SAMPLE_RULES)
