# SheetWise — Output module

This folder contains the SheetWise output component only: scaled wall/sheet drawings,
a PDF report, English/Urdu installation steps, a grounded guide assistant, and a
Streamlit demo.

## Run

From the directory that contains `output/`:

```bash
python -m pip install -r output/requirements.txt
python -m streamlit run output/demo.py
```

Optional AI configuration belongs in a `.env` file in the outer project directory
(never inside `output/`):

```dotenv
GEMINI_API_KEY=
GROQ_API_KEY=
GEMINI_MODEL=gemini-2.0-flash
GROQ_MODEL=llama-3.3-70b-versatile
```

The module works without API keys using deterministic Python-generated steps and
fixed English/Urdu templates. AI only rewrites wording; Python remains the source
of all dimensions and cut calculations.

## Urdu PDF font

For Urdu PDF output, place **NotoNaskhArabic-Regular.ttf** in
`output/fonts/`. Download the regular Noto Naskh Arabic TTF from the Google Fonts
Noto Naskh Arabic repository:
https://github.com/google/fonts/tree/main/ofl/notonaskharabic

If the font or Urdu shaping dependencies are unavailable, the PDF is still created
and the Urdu page is omitted with an explanatory note. Urdu remains visible
right-to-left in the Streamlit interface.

## Integration

```python
from output.agent import get_steps, ask_guide
from output.drawings import draw_wall, draw_sheets
from output.pdf import make_pdf
from output.ui import render_output
```

`render_output(plan: dict, rules: dict | None) -> None` is the public results screen.
