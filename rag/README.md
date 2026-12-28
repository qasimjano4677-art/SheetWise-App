# SheetWise RAG (material rules)

This folder contains the material-guides search and Rules agent only.

## Setup

Run these commands from the directory that contains the `rag` folder:

```bash
python -m pip install -r rag/requirements.txt
python -m streamlit run rag/demo.py
```

Put API keys in a `.env` file in that outer directory (not inside `rag`):

```env
GEMINI_API_KEY=your_key_here
GROQ_API_KEY=your_key_here
```

## Add real material guides

Add one Markdown file per source in `rag/docs/`. Each file must begin with:

```text
title: Name of the guide
url: https://...
material: PVC
---
Notes in simple words, with one topic per paragraph.
```

Use `PVC`, `WPC`, or `all` as the material value. If a guide is not about walls, add a line such as `applies_to: decking`, so it can answer questions but never makes wall rules. Files whose names start with `_` are ignored. The included `_example.md` is deliberately ignored and is not a real guide.

The app does not invent material rules. Until real notes are added, it reports that no guides have been added.

The AI models are set in one place for all parts: `core/llm.py`.
