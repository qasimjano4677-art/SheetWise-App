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
    monkeypatch.setattr(vision.agent, "ask_llm", lambda *a: reply)
    found = vision.agent.detect_openings(Image.new("RGB", (100, 80)), WALL)
    door = found["openings"][0]
    assert (door["x"], door["y"], door["width"], door["height"]) == (0, 0, 36, 84)
    assert found["questions"] == ["Is the box near the top center really a rack?"]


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
    monkeypatch.setattr(rag.agent, "ask_llm", lambda p: calls.append(1) or '{"rules": [], "clearances": {}}')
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


def test_sample_button_makes_the_plan_in_one_click():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file("../app.py", default_timeout=90).run()
    app.button(key="sample").click().run()
    assert not app.exception
    assert app.session_state["result"]["plan"]["best"]["sheets_needed"] == 2
    assert app.session_state["tape_done"] == 3
