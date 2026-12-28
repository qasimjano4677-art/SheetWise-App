"""Run from the project folder:  python -m pytest -q"""
import json
import random

import pytest
from PIL import Image

import core.llm
import engine.agent
import output.agent
import rag.agent
import rag.search
import vision.agent
from core.units import decimals, feet, inches
from engine.agent import run_planner
from engine.checker import check_plan
from engine.solver import list_strategies, solve
from output.drawings import draw_sheets, draw_wall
from output.pdf import make_pdf
from vision.photo import load_photo, straighten

WALL = {"width": 120, "height": 96}
SHEET = {"material": "PVC", "width": 48, "height": 96, "kerf": 0.125, "allow_rotation": False}
OPENINGS = [{"id": "O1", "type": "door", "x": 0, "y": 0, "width": 36, "height": 84},
            {"id": "O2", "type": "window", "x": 60, "y": 36, "width": 48, "height": 48}]


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    for module in (engine.agent, output.agent, rag.agent, vision.agent):
        monkeypatch.setattr(module, "ask_llm", lambda *a, **k: "")
    # Use the word search, so that tests do not download the embedding model.
    monkeypatch.setitem(__import__("sys").modules, "fastembed", None)
    monkeypatch.setattr(output.agent, "ai_ready", lambda: True)
    rag.agent._REMEMBERED.clear()
    core.llm._skip_until.clear()


def test_sample_wall_needs_two_sheets():
    plan = run_planner(WALL, OPENINGS, SHEET)["best"]
    assert (plan["sheets_needed"], plan["rough_sheets"], len(plan["pieces"])) == (2, 3, 5)
    assert (plan["waste_percent"], plan["rough_waste_percent"]) == (32.8, 55.2)


def test_random_walls_always_give_correct_plans():
    rng = random.Random(7)
    for _ in range(60):
        wall = {"width": rng.choice([60, 120, 168, 200.5]), "height": rng.choice([84, 96, 120])}
        sheet = {**SHEET, "width": rng.choice([24, 36, 48]), "allow_rotation": rng.random() < 0.3}
        openings = [{"type": rng.choice(["door", "window", "ac"]), "x": rng.randint(-10, 150), "y": rng.randint(-5, 80),
                     "width": rng.choice([12, 36, 48]), "height": rng.choice([12, 30.5, 84])} for _ in range(rng.randint(0, 6))]
        rules = rng.choice([None, {"clearances": {"window": 0.1181, "ac": 2}}])
        for strategy in list_strategies():
            assert check_plan(solve(wall, openings, sheet, rules, strategy)) == []


def test_checker_catches_a_wrong_plan():
    plan = solve(WALL, OPENINGS, SHEET)
    plan["pieces"][0]["width"] += 1
    assert check_plan(plan)


@pytest.mark.parametrize("wall", [{"width": 0, "height": 96}, {"width": "x", "height": 96}, {"width": -5, "height": 96}])
def test_bad_sizes_give_a_clear_error(wall):
    with pytest.raises(ValueError):
        solve(wall, [], SHEET)


def test_planner_ignores_an_ai_reply_with_made_up_numbers(monkeypatch):
    monkeypatch.setattr(engine.agent, "ask_llm", lambda p: '{"option": 1, "reason": "It saves 9999 rupees."}')
    assert not run_planner(WALL, OPENINGS, SHEET)["used_ai"]


def test_units():
    assert (inches(24.125), inches(48), inches(0.5), feet(96), feet(100.5)) == ("24.125", "48", "0.5", "8 ft", "8 ft 4.5 in")


def test_photo_bytes_open_and_straighten():
    import io
    buffer = io.BytesIO()
    Image.new("RGB", (2000, 1500), "white").save(buffer, "JPEG")
    photo = load_photo(buffer.getvalue())
    assert max(photo.size) == 1600
    flat = straighten(photo, [[10, 10], [900, 60], [880, 700], [20, 760]], WALL)
    assert abs(flat.width / flat.height - 120 / 96) < 0.01


@pytest.mark.parametrize("wrap", ["%s", "```json\n%s\n```", "Here you go:\n%s\nDone"])
def test_ai_boxes_become_inches(monkeypatch, wrap):
    reply = wrap % json.dumps([{"type": "door", "confidence": 0.9, "box_2d": [125, 0, 1000, 300]},
                               {"type": "rack", "confidence": 0.4, "box_2d": [100, 500, 300, 700]}])
    monkeypatch.setattr(vision.agent, "ask_llm", lambda p, *a: "[]" if "zoomed-in" in p else reply)
    found = vision.agent.detect_openings(Image.new("RGB", (100, 80)), WALL)
    door = found["openings"][0]
    assert (door["x"], door["y"], door["width"], door["height"]) == (0, 0, 36, 84)
    assert found["questions"] == ["Is the box near the top center really a rack or shelf?"]


def test_rules_have_sources_and_no_decking():
    rules = rag.agent.get_rules("WPC", ["switchboard"])
    assert rules["rules"] and all(r["url"].startswith("http") for r in rules["rules"])
    assert not any("Terrace" in r["source"] for r in rules["rules"])
    assert rules["clearances"] == {"switchboard": None}


def test_rules_check_the_ai_reply(monkeypatch):
    title = "Altro Wall Cladding Installation Guide"
    monkeypatch.setattr(rag.agent, "ask_llm", lambda p: json.dumps({
        "clearances": {"window": {"value": 3, "unit": "mm", "source": title},
                       "switchboard": {"value": 18, "unit": "in", "source": "Polymershapes EZ-Liner PVC Interlocking Liner Panel - Before You Start"}},
        "rules": [{"text": "Leave a 2-3 mm gap at windows.", "source": title}, {"text": "Leave 77 mm.", "source": title},
                  {"text": "Made up.", "source": "Fake guide"}]}))
    rules = rag.agent.get_rules("PVC", ["window", "switchboard"])
    assert rules["clearances"] == {"window": 0.1181, "switchboard": None}
    assert [r["text"] for r in rules["rules"]] == ["Leave a 2-3 mm gap at windows."]
    plan = solve(WALL, OPENINGS, SHEET, rules)
    assert plan["clearances_used"] == {"window": 0.125} and check_plan(plan) == []


def test_question_box(monkeypatch):
    assert not rag.agent.ask_rules("What is the price of cement?", "PVC")["found"]
    monkeypatch.setattr(rag.agent, "ask_llm", lambda p: "Use a fine-tooth blade.\nSOURCES: Altro Wall Cladding Installation Guide")
    answer = rag.agent.ask_rules("Which blade should I use to cut?", "PVC")
    assert answer["answer"] == "Use a fine-tooth blade." and answer["sources"]


PLAN = {**solve(WALL, OPENINGS, SHEET)}


def guide(monkeypatch, *replies, question="What is this?", language="auto", **more):
    """Ask the guide with prepared AI replies. Returns the answer and the prompts it sent."""
    waiting, sent = list(replies), []
    monkeypatch.setattr(output.agent, "ask_llm", lambda p, prefer="": sent.append(p) or (waiting.pop(0) if waiting else ""))
    return output.agent.ask_guide(question, PLAN, None, language, **more), sent


def test_guide_reads_the_steps_and_can_explain_a_size(monkeypatch):
    reply = "48.25 ka matlab hai yani 48 inch aur 2 soot."
    answer, sent = guide(monkeypatch, reply, question="48-1/4 ka mtlb kia hy?")
    assert answer == reply
    assert "Step 1: From sheet 2, cut piece P1" in sent[0] and "never a subtraction" in sent[0]


@pytest.mark.parametrize("reply", ["P2 is 24 in wide and 96 in high.", "Mark it at 24.125 inches.", "That is 612.8 mm.",
                                   "P5 is 1 foot wide.", "ٹکڑا P5 کی چوڑائی ۱۲ انچ ہے۔", "Buy 2 sheets, not 3."])
def test_guide_accepts_true_numbers(monkeypatch, reply):
    assert guide(monkeypatch, reply)[0] == reply


@pytest.mark.parametrize("reply", ["Cut it 37 in wide.", "Mark 24 3/8 in from the left.", "Leave a 77 mm gap.", "यह दो इंच है"])
def test_guide_hides_wrong_numbers_and_hindi_script(monkeypatch, reply):
    answer, sent = guide(monkeypatch, reply, reply)
    assert len(sent) == 2 and "will not show it" in answer
    assert guide(monkeypatch, reply, "Cut it 36 in wide.")[0] == "Cut it 36 in wide."


def test_size_is_explained_even_without_ai(monkeypatch):
    monkeypatch.setattr(output.agent, "ai_ready", lambda: False)
    assert output.agent.ask_guide("17-1/4 ka mtlb kia hy?", PLAN, None, "en") == \
        "17.25 in is one size: 17 inches and 2 soot. On a tape, 1 soot is 0.125 inch."


def test_guide_uses_notes_and_earlier_questions(monkeypatch):
    _, sent = guide(monkeypatch, "ok", notes=[{"text": "Leave 5 mm.", "source": "Guide X"}], history=[("Hi", "Hello")])
    assert "Leave 5 mm. [Guide X]" in sent[0] and "User: Hi" in sent[0]


def test_openrouter_is_third_and_failed_models_are_skipped(monkeypatch):
    for key in core.llm.KEYS:
        monkeypatch.setenv(key, "test")
    for name in ("GROQ_MODEL", "GEMINI_MODEL", "OPENROUTER_MODEL"):
        monkeypatch.delenv(name, raising=False)
    tried = []

    def fail(name):
        def call(model, *a):
            tried.append(name)
            raise RuntimeError("Error code 429")
        return call
    monkeypatch.setattr(core.llm, "_groq", fail("groq"))
    monkeypatch.setattr(core.llm, "_gemini", fail("gemini"))
    monkeypatch.setattr(core.llm, "_openrouter", lambda *a: "hello")
    assert core.llm.ask_llm("hi") == "hello" and tried == ["groq"] * 2 + ["gemini"] * 3
    tried.clear()
    assert core.llm.ask_llm("hi") == "hello" and tried == []
    core.llm._skip_until.clear()
    core.llm.ask_llm("hi", b"photo")
    assert tried[0] == "gemini"


def test_spoken_urdu_is_not_written_in_hindi_script(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    asked = []

    class Fake:
        class audio:
            class transcriptions:
                @staticmethod
                def create(**k):
                    asked.append(k.get("language"))
                    return type("R", (), {"text": "اس کا مطلب کیا ہے" if k.get("language") else "इसका मतलब क्या है"})
    monkeypatch.setattr(core.llm, "_groq_client", lambda key: Fake)
    assert core.llm.transcribe(b"wav") == "اس کا مطلب کیا ہے" and asked == [None, "ur"]


def test_rules_are_remembered(monkeypatch):
    calls = []
    monkeypatch.setattr(rag.agent, "ask_llm", lambda p, prefer="": calls.append(1) or '{"rules": [], "clearances": {}}')
    first = rag.agent.get_rules("PVC", ["door"])
    assert rag.agent.get_rules("PVC", ["door"]) == first and len(calls) == 1


def test_drawings_and_pdf():
    plan = solve(WALL, OPENINGS, SHEET)
    assert draw_wall(plan) and len(draw_sheets(plan)) == 2
    pdf = make_pdf(plan, {"rules": [{"text": "a < b & c", "source": "S", "url": "u"}], "warnings": ["x"]},
                   output.agent.get_steps(plan, None, "en"), output.agent.get_steps(plan, None, "ur"))
    assert pdf.startswith(b"%PDF") and b"NotoNaskhArabic" in pdf


def test_no_fractions_are_shown_anywhere(monkeypatch):
    assert decimals("Cut 68 7/8 in, leave 1/4 inch or 17-1/4.") == "Cut 68.875 in, leave 0.25 inch or 17.25."
    assert decimals("Open 24/7, gap 2-3 mm") == "Open 24/7, gap 2-3 mm"
    plan = solve({"width": 200.5, "height": 120}, OPENINGS, SHEET)
    shown = output.agent.get_steps(plan, None, "en") + output.agent.get_steps(plan, None, "ur")
    shown += [r["text"] for r in rag.agent.get_rules("PVC", ["door"])["rules"]]
    shown += [t.get_text() for f in [draw_wall(plan), *draw_sheets(plan)] for t in f.axes[0].texts]
    assert not [t for t in shown if "/" in t]
    assert any(".125" in t for t in shown)
    assert guide(monkeypatch, "Mark it at 24 1/8 inches.")[0] == "Mark it at 24.125 inches."


def test_openings_must_be_added_before_a_plan():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.radio(key="how").set_value("Type the sizes").run()
    plan_button = lambda: next(b for b in app.button if b.label == "Make my cutting plan")
    assert plan_button().disabled
    app.checkbox(key="plain_wall").check().run()
    assert not plan_button().disabled and not app.exception


def test_screen_drawings_match_the_plan():
    from xml.etree import ElementTree
    from ui.drawings import opening_show, sheet_svg, wall_svg
    openings = [{**OPENINGS[0], "type": "a < b"}, OPENINGS[1], {"type": None, "x": None, "y": 0, "width": float("nan"), "height": 5}]
    wall = wall_svg(WALL, openings, PLAN)
    sheets = [sheet_svg(PLAN, n) for n in (1, 2)]
    for svg in [wall, wall_svg(WALL, sheet=SHEET), opening_show(), *sheets]:
        ElementTree.fromstring(svg)                 # correct, safe markup
    for piece in PLAN["pieces"]:
        name = f'pc-{piece["id"]}"'
        assert name in wall and name in sheets[piece["sheet_no"] - 1]
        assert inches(piece["sheet_y"]) + "</text>" in sheets[piece["sheet_no"] - 1]
        assert name not in sheets[2 - piece["sheet_no"]]


def test_whole_app_in_both_languages():
    import re
    import pandas as pd
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file("../app.py", default_timeout=90)
    app.session_state["typed_rows"] = pd.DataFrame([{k: o[k] for k in ("type", "x", "y", "width", "height")} for o in OPENINGS])
    app.session_state["how"] = "Type the sizes"
    app.run()
    app.selectbox(key="blade").set_value("0.0625 in (thin blade)").run()
    app.button(key="make_plan").click().run()
    assert not app.exception
    assert app.session_state["result"]["plan"]["best"]["sheets_needed"] == 2 and app.session_state["tape_done"] == 3

    # The switch keeps the choices, the openings and the plan, and leaves no English label behind.
    app.radio(key="lang").set_value("ur").run()
    assert not app.exception
    assert app.session_state["tape_done"] == 3
    assert app.session_state["how_ur"] == "Type the sizes" and app.session_state["ask_language_ur"] == "اردو"
    assert app.session_state["blade_ur"] == "0.0625 in (thin blade)"
    arabic = re.compile(r"[\u0600-\u06ff]")
    widgets = [*app.button, *app.selectbox, *app.number_input, *app.checkbox, *app.tabs, *app.expander]
    assert len(widgets) > 10 and not [w.label for w in widgets if not arabic.search(w.label)]


def test_every_text_is_translated():
    """Finds t("...") texts in the code that have no Urdu, and wrong {names} in the Urdu."""
    import ast
    import string
    from pathlib import Path
    from ui.lang import URDU
    names = lambda text: sorted({n for _, n, _, _ in string.Formatter().parse(text) if n})
    for english, urdu in URDU.items():
        assert names(english) == names(urdu), english
    missing = []
    for path in ("app.py", "ui/theme.py", "ui/drawings.py", "vision/ui.py", "output/ui.py", "rag/ui.py"):
        for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t" and node.args:
                if isinstance(node.args[0], ast.Constant) and node.args[0].value not in URDU:
                    missing.append(node.args[0].value)
    assert not missing


def test_notes_from_the_engine_have_urdu(monkeypatch):
    import ui.lang
    monkeypatch.setattr(ui.lang, "urdu", lambda: True)
    plans = [solve(WALL, [{"type": "ac", "x": -5, "y": 90, "width": 30, "height": 20}, {"type": "rack", "x": 900, "y": 0, "width": 5, "height": 5}], SHEET),
             solve({"width": 48, "height": 48}, [{"type": "door", "x": 0, "y": 0, "width": 48, "height": 48}], SHEET), solve({"width": 48, "height": 96}, [], SHEET)]
    notes = [n for p in plans for n in p["notes"]] + rag.agent.get_rules("PVC", ["switchboard", "ac"])["warnings"]
    notes += ["Is the box near the top left really a beam or ceiling design?"]
    assert len(notes) >= 7
    assert not [n for n in notes if ui.lang.message(n) == n]


def detect(monkeypatch, first, closer=(), size=(1000, 800), wall=WALL):
    """Run detection with prepared AI replies: one for the whole photo, then one for each zoomed-in part."""
    replies = iter(closer)
    monkeypatch.setattr(vision.agent, "ask_llm", lambda p, *a: json.dumps(next(replies, []) if "zoomed-in" in p else first))
    monkeypatch.setattr(vision.agent, "ThreadPoolExecutor", InOrder)
    return vision.agent.detect_openings(Image.new("RGB", size, "white"), wall)


class InOrder:
    """Runs the zoomed-in looks one after another, so that the prepared replies stay in order."""
    def __init__(self, max_workers): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    map = staticmethod(map)


def item(kind, *box, **more):
    return {"type": kind, "confidence": 0.9, "box_2d": list(box), **more}


def test_closer_look_adds_missed_items_in_the_right_place(monkeypatch):
    window, glass = item("window", 250, 200, 700, 530), item("window", 300, 250, 600, 400)
    # In the left part (0 to 0.588 of the width) a socket at 500 is at 0.294 of the wall. The second box is cut in half.
    left = [item("switchboard", 500, 100, 560, 200), item("beam", 0, 700, 100, 1000)]
    found = detect(monkeypatch, [window, glass], [left, [item("window", 240, 20, 690, 190)]])["openings"]
    assert [o["type"] for o in found] == ["window", "switchboard"]
    assert abs(found[1]["x"] - 0.0588 * 120) <= 0.5


@pytest.mark.parametrize("box, size", [([0.125, 0, 1, 0.3], (1000, 800)), ([100, -4, 800, 300], None), ([250, 0, 2000, 600], (2000, 2000)),
                                       ([125, 0, 1003, 300], (1000, 800))])
def test_ai_replies_in_other_formats(monkeypatch, box, size):
    door = {"label": "Main Door", "score": 0.9, "bbox": box}
    found = detect(monkeypatch, {"objects": [door]}, size=size or (1000, 800))["openings"]
    assert found[0]["type"] == "door" and (found[0]["x"], found[0]["width"]) == (0, 36)


def test_equal_windows_match_but_different_ones_do_not(monkeypatch):
    three = detect(monkeypatch, [item("window", 300, 80, 700, 280), item("window", 306, 400, 703, 610), item("window", 297, 720, 695, 918)])
    assert len({(o["width"], o["height"], o["y"]) for o in three["openings"]}) == 1
    two = detect(monkeypatch, [item("window", 300, 80, 700, 280), item("window", 300, 500, 700, 900)])["openings"]
    assert [o["width"] for o in two] == [24, 48]


def test_thin_gaps_beside_the_wall_edge_are_closed(monkeypatch):
    found = detect(monkeypatch, [item("rack", 200, 8, 500, 300), item("door", 120, 700, 980, 990)])["openings"]
    assert found[0]["x"] == 0 and found[1]["y"] == 0 and found[1]["x"] + found[1]["width"] == 120


def test_wrong_sizes_and_bad_photos_are_reported_in_both_languages(monkeypatch):
    from PIL import ImageFilter
    import ui.lang
    from vision.photo import photo_notes
    notes = detect(monkeypatch, [item("door", 500, 0, 1000, 300), item("window", 100, 400, 400, 900, shape="arch")])["questions"]
    notes += detect(monkeypatch, [item("door", 100, 0, 900, 300), item("rack", 0, 0, 1000, 1000)])["questions"]
    notes += detect(monkeypatch, [item("window", 300, 80, 700, 280), item("window", 300, 400, 700, 620)])["questions"]
    photo = Image.effect_noise((800, 640), 90).convert("RGB")
    corners = [[0, 0], [799, 0], [799, 639], [0, 639]]
    assert photo_notes(photo, corners, WALL) == []
    notes += photo_notes(photo, corners, {"width": 240, "height": 96}) + photo_notes(photo.point(lambda v: v // 8), corners, WALL)
    notes += photo_notes(photo.filter(ImageFilter.GaussianBlur(12)), [[0, 0], [799, 200], [799, 400], [0, 639]], {"width": 300, "height": 96})
    for part in ("50 in high", "curved", "above the floor", "whole wall", "windows look the same", "dark", "blurred", "steep", "2.5 times"):
        assert any(part in n if part != "50 in high" else "in high" in n for n in notes), part
    monkeypatch.setattr(ui.lang, "urdu", lambda: True)
    assert not [n for n in notes if ui.lang.message(n) == n]


def test_beams_become_one_strip():
    import pandas as pd
    from vision.ui import beams_joined
    rows = pd.DataFrame([{"type": "door", "x": 0, "y": 0, "width": 36, "height": 84},
                         {"type": "beam", "x": 5, "y": 87, "width": 9, "height": 9}, {"type": "beam", "x": 80, "y": 86, "width": 9, "height": 10}])
    joined = beams_joined(rows, 120, 96)
    assert joined.iloc[-1].tolist() == ["beam", 0, 86, 120, 10] and len(joined) == 2
    assert beams_joined(rows.iloc[:2], 120, 96) is None


def test_rules_in_urdu_keep_their_numbers(monkeypatch):
    rag.agent._IN_URDU.clear()
    rules = [{"text": "Leave a 3 mm gap.", "source": "S"}, {"text": "Use 5 screws.", "source": "S"}]
    monkeypatch.setattr(rag.agent, "ask_llm", lambda p, prefer="": '["3 mm کا فاصلہ رکھیں۔", "6 پیچ لگائیں۔"]')
    assert [r["text"] for r in rag.agent.rules_in_urdu(rules)] == ["3 mm کا فاصلہ رکھیں۔", "Use 5 screws."]


def test_similar_beams_get_one_size(monkeypatch):
    """The real wall photo: five equal beams were measured as 12, 10, 8.5, 8.5 and 8 inches wide."""
    import ui.lang
    seen = [(0.5, 85.5, 12, 10.5), (26.5, 85.5, 10, 10.5), (51.5, 85, 8.5, 11), (75.5, 85, 8.5, 11), (99.5, 85, 8, 11)]

    def boxes(beams):
        return [item("beam", (96 - y - h) / 0.096, x / 0.12, (96 - y) / 0.096, (x + w) / 0.12) for x, y, w, h in beams]
    found = detect(monkeypatch, boxes(seen))
    assert {(o["width"], o["height"], o["y"]) for o in found["openings"]} == {(8.5, 11, 85)}
    for before, after in zip(seen, found["openings"]):
        assert abs(before[0] + before[2] / 2 - after["x"] - after["width"] / 2) <= 0.5        # still in the same place
    assert "8.5 × 11 in" in found["questions"][0]
    # A beam that is really different keeps its own size.
    assert 30 in {o["width"] for o in detect(monkeypatch, boxes(seen[:4] + [(88, 85, 30, 11)]))["openings"]}
    monkeypatch.setattr(ui.lang, "urdu", lambda: True)
    assert "8.5" in ui.lang.message(found["questions"][0]) and "بیم" in ui.lang.message(found["questions"][0])
