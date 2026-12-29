# SheetWise

Upload a photo of a wall, and SheetWise tells you how many panel sheets (PVC or WPC) to buy and exactly where to cut each one.

## How it works

1. **Photo (`vision/`)**: the user taps the 4 corners of the wall. AI finds the doors, windows, mirrors, ACs, switchboards, shelves and ceiling beams, zooms in to look again for anything it missed, and gives equal things one size. The user taps a box to correct it, or taps two corners to add something that was missed.
2. **Rules (`rag/`)**: the Rules agent searches real installation guides and shows the source of every rule.
3. **Cutting plan (`engine/`)**: the Planner agent tries many ways to cut the sheets. A separate checker rejects any wrong plan.
4. **Result (`output/`)**: drawings to scale, a guide that shows one piece at a time, a cut list, steps in English and Urdu, and a PDF. The cutting map lights up each piece on the wall and on its sheet. The Guide agent answers typed or spoken questions about the plan, the steps and the installation guides.

The AI never calculates a cut. Python does all the arithmetic, and an AI answer is hidden if its numbers do not match the plan.

The look of the app is in `ui/`: colours and layout in `style.css`, drawings in `drawings.py`, and all Urdu text in `lang.py`. The whole interface works in English and Urdu. `app.py` shows one step at a time: wall, sheet, things on the wall, plan.

## Run it

On Windows, double-click `START.bat`. On any computer:

```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Add AI (free)

Copy `.env.example`, name the copy `.env`, and paste your free keys into it. Groq gives fast answers and voice, Gemini reads the wall photos, and OpenRouter is the third backup. One key is enough to start, but voice needs Groq or Gemini. Without a key, the app still works: type the openings by hand. Never upload `.env`.

## Test it

```
python -m pip install pytest
python -m pytest -q
```

## Limits

- Openings and pieces are rectangles. Arches and sloped walls are not supported.
- Sizes from a photo are estimates, so always measure before cutting.
- The "rough method" covers the wall with full sheets and does not reuse any offcut.

## Team

| Part | Made by |
|---|---|
| Wall photo and AI detection | Shayan |
| Material rules and RAG | Haleema Sadia |
| Cutting engine and app | Qasim |
| Drawings, PDF and Urdu guide | Kashaf ul Eman |

The fonts are Archivo, Noto Nastaliq Urdu and Noto Naskh Arabic, all under the SIL Open Font License (see `static/` and `output/fonts/`).
