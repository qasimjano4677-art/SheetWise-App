# SheetWise — Vision

This folder implements wall-photo loading, perspective correction, AI opening detection, and the Streamlit review screen.

## Run

From the directory containing `vision/`:

```bash
python -m pip install -r vision/requirements.txt
python -m streamlit run vision/demo.py
```

Put optional API credentials in a `.env` file in that outer directory (never inside `vision/`):

```dotenv
GEMINI_API_KEY=...
GROQ_API_KEY=...
# Optional model overrides:
GEMINI_MODEL=gemini-2.5-flash
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
```

Gemini is attempted first, then Groq. Without a working key, the screen remains usable: add openings manually in the editable table. All geometry and unit conversion is performed in Python; the language model only identifies normalized image boxes.
