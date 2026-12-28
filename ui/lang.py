"""English and Urdu for the whole interface.

t("English text") returns the Urdu text when Urdu is chosen. The English text is the key, so a
missing translation shows English instead of breaking the page.
message() does the same for notes and errors that come from the cutting engine and the agents.
"""
from __future__ import annotations

import re

import streamlit as st

from core.units import feet

URDU = {
    # header and steps
    "Know how many wall sheets to buy, and exactly where to cut them":
        "جانیں کہ دیوار کے لیے کتنی شیٹیں خریدنی ہیں اور انہیں کہاں سے کاٹنا ہے",
    "Take a photo of your wall. SheetWise plans around the doors and windows, so less sheet goes to waste.":
        "اپنی دیوار کی تصویر لیں۔ SheetWise دروازوں اور کھڑکیوں کو چھوڑ کر پلان بناتا ہے، تاکہ شیٹ کم ضائع ہو۔",
    "Start with my wall": "اپنی دیوار سے شروع کریں",
    "Wall and sheet": "دیوار اور شیٹ",
    "Openings": "خالی جگہیں",
    "Cutting plan": "کٹنگ پلان",
    "Door": "دروازہ", "Window": "کھڑکی", "AC": "اے سی", "Switchboard": "سوئچ بورڈ", "Rack or shelf": "شیلف",
    "Beam": "بیم", "Other": "دیگر",
    "A 10 × 8 ft wall": "10 × 8 فٹ کی دیوار",
    "Sheet {n}": "شیٹ {n}",
    "AI is off because no API key has been added. You can still type or edit the openings, and get the full cutting plan and PDF.":
        "اے آئی بند ہے کیونکہ کوئی API key شامل نہیں۔ آپ پھر بھی خالی جگہیں خود لکھ کر مکمل کٹنگ پلان اور PDF لے سکتے ہیں۔",
    # step 1
    "Measure the wall, then choose the sheet that your market sells.": "دیوار ناپیں، پھر وہ شیٹ چنیں جو آپ کی مارکیٹ میں ملتی ہے۔",
    "Wall width: feet": "دیوار کی چوڑائی: فٹ",
    "Wall height: feet": "دیوار کی اونچائی: فٹ",
    "and inches": "اور انچ",
    "Material": "میٹیریل",
    "Sheet size in your market": "مارکیٹ میں شیٹ کا سائز",
    "Other size": "کوئی اور سائز",
    "4 × 8 ft": "4 × 8 فٹ", "4 × 10 ft": "4 × 10 فٹ", "3 × 8 ft": "3 × 8 فٹ", "2 × 8 ft": "2 × 8 فٹ",
    "Sheet width (inches)": "شیٹ کی چوڑائی (انچ)",
    "Sheet height (inches)": "شیٹ کی اونچائی (انچ)",
    "Blade thickness": "بلیڈ کی موٹائی",
    "Each cut turns this much sheet into dust.": "ہر کٹ میں شیٹ کا اتنا حصہ برادہ بن جاتا ہے۔",
    "0.125 in (common saw)": "0.125 انچ (عام آری)",
    "0.0625 in (thin blade)": "0.0625 انچ (باریک بلیڈ)",
    "0.1875 in (thick blade)": "0.1875 انچ (موٹا بلیڈ)",
    "0 (knife or score-and-snap)": "0 (کٹر یا چاقو)",
    "Pieces can be turned sideways": "ٹکڑے گھما کر کاٹے جا سکتے ہیں",
    "Tick this only if the sheet is plain, with no pattern or grain direction.":
        "صرف تب چنیں جب شیٹ سادہ ہو اور اس پر کوئی ڈیزائن یا لکیریں نہ ہوں۔",
    "Without a plan: {n} full sheets": "پلان کے بغیر: {n} پوری شیٹیں",
    "Without a plan: 1 full sheet": "پلان کے بغیر: 1 پوری شیٹ",
    "Enter the wall's width and height to continue.": "آگے بڑھنے کے لیے دیوار کی چوڑائی اور اونچائی لکھیں۔",
    "{size} wide": "چوڑائی {size}", "{size} high": "اونچائی {size}",
    # step 2
    "Doors, windows and other openings": "دروازے، کھڑکیاں اور دوسری خالی جگہیں",
    "Mark every part of the wall that needs no sheet.": "دیوار کے ہر اس حصے پر نشان لگائیں جہاں شیٹ نہیں لگنی۔",
    "How do you want to add them?": "آپ انہیں کیسے شامل کرنا چاہتے ہیں؟",
    "Use a wall photo": "دیوار کی تصویر سے",
    "Type the sizes": "سائز خود لکھیں",
    "Add one row for each door, window, AC, switchboard, shelf or beam. All sizes are in inches.":
        "ہر دروازے، کھڑکی، اے سی، سوئچ بورڈ، شیلف یا بیم کے لیے ایک قطار بنائیں۔ تمام سائز انچ میں ہیں۔",
    "This is a plain wall with nothing on it": "یہ سادہ دیوار ہے، اس پر کچھ نہیں",
    "Add at least one opening to continue.": "آگے بڑھنے کے لیے کم از کم ایک خالی جگہ شامل کریں۔",
    "Fill in every box in the row to continue.": "آگے بڑھنے کے لیے قطار کے تمام خانے بھریں۔",
    "Row {n}: width and height must be above zero.": "قطار {n}: چوڑائی اور اونچائی صفر سے زیادہ ہونی چاہیے۔",
    "Row {n} goes past the edge of the wall. Check the numbers.": "قطار {n} دیوار کے کنارے سے باہر جا رہی ہے۔ نمبر دوبارہ دیکھیں۔",
    "Your wall": "آپ کی دیوار",
    "Photo": "تصویر", "Upload a photo": "تصویر اپ لوڈ کریں", "Use the camera": "کیمرا استعمال کریں",
    "Upload a wall photo": "دیوار کی تصویر اپ لوڈ کریں", "Take a photo": "تصویر کھینچیں",
    "Stand back so that all 4 corners of the wall are in the photo.": "پیچھے ہٹ کر تصویر لیں تاکہ دیوار کے چاروں کونے نظر آئیں۔",
    "Could not read this photo: {error}": "یہ تصویر نہیں کھل سکی: {error}",
    "Tap the <b>{corner}</b> corner of the wall ({n} of 4)": "دیوار کا <b>{corner}</b> کونا دبائیں (4 میں سے {n})",
    "top-left": "اوپر بائیں", "top-right": "اوپر دائیں", "bottom-right": "نیچے دائیں", "bottom-left": "نیچے بائیں",
    "Mark corners again": "کونے دوبارہ لگائیں", "Use another photo": "دوسری تصویر لیں",
    "Those 4 points do not make a proper wall shape. Press **Mark corners again**.":
        "یہ 4 نقطے دیوار کی صحیح شکل نہیں بناتے۔ **کونے دوبارہ لگائیں** دبائیں۔",
    "Find openings with AI": "اے آئی سے خالی جگہیں ڈھونڈیں",
    "Looking for doors, windows, shelves, beams and more...": "دروازے، کھڑکیاں، شیلف، بیم اور باقی چیزیں ڈھونڈ رہے ہیں...",
    "AI found no openings. Add any that it missed in the table.": "اے آئی کو کچھ نہیں ملا۔ جو رہ گیا ہو اسے ٹیبل میں خود شامل کریں۔",
    "Your wall, straightened. Red boxes need no sheet.": "آپ کی دیوار، سیدھی کی ہوئی۔ سرخ خانوں میں شیٹ نہیں لگے گی۔",
    "AI sizes are estimates. Measure each opening with a tape and correct the numbers before you confirm.":
        "اے آئی کے سائز اندازے ہیں۔ تصدیق سے پہلے ہر جگہ فیتے سے ناپیں اور نمبر درست کریں۔",
    "Every opening needs a type and a size above zero, and must fit inside the wall.":
        "ہر خالی جگہ کی قسم اور سائز لکھیں۔ سائز صفر سے زیادہ ہو اور دیوار کے اندر ہو۔",
    "No openings yet. Press **Find openings with AI**, or add at least one row in the table.":
        "ابھی کوئی خالی جگہ نہیں۔ **اے آئی سے خالی جگہیں ڈھونڈیں** دبائیں، یا ٹیبل میں کم از کم ایک قطار شامل کریں۔",
    "Confirm openings": "خالی جگہوں کی تصدیق کریں",
    "{n} opening(s) confirmed.": "{n} خالی جگہوں کی تصدیق ہو گئی۔",
    "Stop the sheets below the beams": "شیٹیں بیم کے نیچے ختم کریں",
    "One straight cut below all the beams needs far fewer pieces than cutting around each one.":
        "تمام بیم کے نیچے ایک سیدھا کٹ لگانے سے ہر بیم کے گرد کاٹنے کی نسبت بہت کم ٹکڑے بنتے ہیں۔",
    "Beam also means a ceiling design that comes down over the wall.": "بیم میں چھت کا وہ ڈیزائن بھی شامل ہے جو دیوار پر نیچے آتا ہو۔",
    "Type": "قسم", "From left": "بائیں سے", "From floor": "فرش سے", "Width": "چوڑائی", "Height": "اونچائی",
    "Distance from the wall's left edge, in inches": "دیوار کے بائیں کنارے سے فاصلہ، انچ میں",
    "Distance from the floor, in inches. A door is usually 0.": "فرش سے فاصلہ، انچ میں۔ دروازہ عموماً 0 ہوتا ہے۔",
    "Width of the opening, in inches": "خالی جگہ کی چوڑائی، انچ میں",
    "Height of the opening, in inches": "خالی جگہ کی اونچائی، انچ میں",
    # step 3
    "Finish step 2 first. Your plan will appear here.": "پہلے مرحلہ 2 مکمل کریں۔ آپ کا پلان یہاں نظر آئے گا۔",
    "Finish step 2 first.": "پہلے مرحلہ 2 مکمل کریں۔",
    "Make my cutting plan": "میرا کٹنگ پلان بنائیں",
    "Working on your plan...": "آپ کا پلان بن رہا ہے...",
    "**Rules agent:** reading the {material} installation guides": "**رولز ایجنٹ:** {material} لگانے کی گائیڈز پڑھ رہا ہے",
    "Found {n} rules, each with its source.": "{n} اصول ملے، ہر ایک کا حوالہ موجود ہے۔",
    "**Planner agent:** trying different ways to cut the sheets": "**پلانر ایجنٹ:** شیٹیں کاٹنے کے مختلف طریقے آزما رہا ہے",
    "Checked {checked} plans and rejected {rejected}. Best plan: {sheets} sheet(s).":
        "{checked} پلان چیک کیے، {rejected} رد کیے۔ بہترین پلان: {sheets} شیٹیں۔",
    "Your plan is ready": "آپ کا پلان تیار ہے",
    "AI did not answer, so the plan was explained without it. ({error})": "اے آئی نے جواب نہیں دیا، اس لیے پلان اس کے بغیر سمجھایا گیا۔ ({error})",
    "You changed something. Press **Make my cutting plan** again to update the plan.":
        "آپ نے کچھ بدلا ہے۔ پلان اپ ڈیٹ کرنے کے لیے **میرا کٹنگ پلان بنائیں** دوبارہ دبائیں۔",
    "Plan": "پلان",
    "{sheets} sheets, {pieces} pieces, {joints} of joints": "{sheets} شیٹیں، {pieces} ٹکڑے، {joints} جوڑ",
    "(recommended)": "(بہترین)",
    "Fewer pieces means less cutting and fewer joints on the wall.": "کم ٹکڑوں کا مطلب ہے کم کٹائی اور دیوار پر کم جوڑ۔",
    "{material} rules and sources": "{material} کے اصول اور حوالے",
    # result
    "Buy {n} sheets": "{n} شیٹیں خریدیں", "Buy 1 sheet": "1 شیٹ خریدیں",
    "That is {n} sheets fewer than covering the wall with full sheets.": "یہ پوری شیٹیں لگانے سے {n} شیٹیں کم ہیں۔",
    "That is 1 sheet fewer than covering the wall with full sheets.": "یہ پوری شیٹیں لگانے سے 1 شیٹ کم ہے۔",
    "No sheet is saved on this wall, but the plan still shows exactly where to cut.":
        "اس دیوار پر کوئی شیٹ نہیں بچتی، لیکن پلان بتاتا ہے کہ کہاں سے کاٹنا ہے۔",
    "It uses {n} pieces, the simplest of the plans that need the fewest sheets.":
        "اس میں {n} ٹکڑے ہیں، جو سب سے کم شیٹوں والے پلانز میں سب سے آسان ہے۔",
    "Rough method": "عام طریقہ", "SheetWise": "SheetWise",
    "{n} sheets, {waste}% waste": "{n} شیٹیں، {waste}% ضائع", "1 sheet, {waste}% waste": "1 شیٹ، {waste}% ضائع",
    "Check before cutting": "کاٹنے سے پہلے دیکھیں",
    "Download PDF": "PDF ڈاؤن لوڈ کریں", "Making the PDF...": "PDF بن رہی ہے...",
    "Cutting map": "کٹنگ کا نقشہ", "Cut list": "کٹ لسٹ", "Steps": "مراحل",
    "Point at a piece, or tap it, to see where to mark, cut and fix it.":
        "کسی ٹکڑے کو چھوئیں تاکہ پتا چلے کہ نشان کہاں لگانا ہے، کتنا کاٹنا ہے اور کہاں لگانا ہے۔",
    "<b>{name}</b> comes from sheet {sheet}. Mark {sx} in from the left and {sy} in from the bottom. Cut {w} in wide and "
    "{h} in high. Fix it {wx} in from the wall's left and {wy} in above the floor.":
        "ٹکڑا <b>{name}</b> شیٹ {sheet} سے نکلے گا۔ نشان بائیں سے {sx} انچ اور نیچے سے {sy} انچ پر لگائیں۔ چوڑائی {w} انچ اور "
        "اونچائی {h} انچ کاٹیں۔ اسے دیوار پر بائیں سے {wx} انچ اور فرش سے {wy} انچ پر لگائیں۔",
    "Sheet {n} of {total}": "شیٹ {n} (کل {total})",
    "Leftover": "بچا ہوا",
    "All sizes are in inches. The numbers along a sheet's edges show where each piece starts. Striped red areas need no "
    "sheet, and striped grey areas are leftover.":
        "تمام سائز انچ میں ہیں۔ شیٹ کے کناروں کے نمبر بتاتے ہیں کہ ہر ٹکڑا کہاں سے شروع ہوتا ہے۔ سرخ دھاری والی جگہ پر شیٹ نہیں "
        "لگے گی، اور سرمئی دھاری والی جگہ بچی ہوئی شیٹ ہے۔",
    "Piece": "ٹکڑا", "Sheet": "شیٹ", "Cut width": "کٹ کی چوڑائی", "Cut height": "کٹ کی اونچائی",
    "From sheet's left": "شیٹ کے بائیں سے", "From sheet's bottom": "شیٹ کے نیچے سے", "From wall's left": "دیوار کے بائیں سے",
    "Turned sideways": "گھمایا ہوا", "Yes": "ہاں", "No": "نہیں",
    "{n} pieces. All sizes are in inches.": "{n} ٹکڑے۔ تمام سائز انچ میں ہیں۔",
    "**Measure again before you cut.** 17.25 in means 17 and a quarter inches (17 inches and 2 soot). If a step is not "
    "clear, ask below.":
        "**کاٹنے سے پہلے دوبارہ ناپیں۔** 17.25 انچ کا مطلب ہے سوا سترہ انچ (17 انچ اور 2 سوت)۔ کوئی مرحلہ سمجھ نہ آئے تو نیچے پوچھیں۔",
    "Language": "زبان",
    # ask
    "Ask about your plan": "اپنے پلان کے بارے میں پوچھیں",
    "Type your question, or press the microphone and speak in Urdu or English. You can ask about any step, size, piece or "
    "installation rule.":
        "سوال لکھیں، یا مائیک دبا کر اردو یا انگریزی میں بولیں۔ آپ کسی بھی مرحلے، سائز، ٹکڑے یا اصول کے بارے میں پوچھ سکتے ہیں۔",
    "Type your question. You can ask about any step, size, piece or installation rule.":
        "اپنا سوال لکھیں۔ آپ کسی بھی مرحلے، سائز، ٹکڑے یا اصول کے بارے میں پوچھ سکتے ہیں۔",
    "Answer in": "جواب کی زبان", "Same as my question": "سوال والی زبان",
    "Example: What does 17.25 mean in step 2?": "مثال: مرحلہ 2 میں 17.25 کا کیا مطلب ہے؟",
    "Listening...": "سن رہے ہیں...", "Checking your plan...": "آپ کا پلان دیکھ رہے ہیں...",
    "I could not hear the question. Please speak again, or type it.": "سوال سنائی نہیں دیا۔ دوبارہ بولیں، یا لکھ دیں۔",
    # rules
    "**Turning panels sideways:** a guide says it is fine.": "**پینل گھمانا:** گائیڈ کے مطابق ٹھیک ہے۔",
    "**Turning panels sideways:** not confirmed by the guides, so do it only with plain sheets.":
        "**پینل گھمانا:** گائیڈز میں اس کی تصدیق نہیں، اس لیے صرف سادہ شیٹ کے ساتھ کریں۔",
    "**Gap around {name}:** {value} in": "**{name} کے گرد فاصلہ:** {value} انچ",
    "**Gap around {name}:** not in the guides, so check it by hand.": "**{name} کے گرد فاصلہ:** گائیڈز میں نہیں ملا، اس لیے خود دیکھ لیں۔",
    "No guides have been added yet. Add real source notes in rag/docs/.": "ابھی کوئی گائیڈ شامل نہیں کی گئی۔",
    # footer
    "Exact cutting plans for PVC and WPC wall sheets.": "PVC اور WPC وال شیٹس کے لیے درست کٹنگ پلان۔",
    "Before you cut": "کاٹنے سے پہلے",
    "Measure every opening again with a tape. Sizes from a photo are estimates.":
        "ہر خالی جگہ فیتے سے دوبارہ ناپیں۔ تصویر والے سائز اندازے ہیں۔",
    "Switch off the power before you work near a switchboard.": "سوئچ بورڈ کے قریب کام سے پہلے بجلی بند کریں۔",
    "Keep the leftover pieces. They can cover small gaps on the next wall.": "بچے ہوئے ٹکڑے سنبھال لیں۔ یہ اگلی دیوار پر کام آ سکتے ہیں۔",
    "Progress": "پیش رفت",
}

_THING = {"AC": "اے سی", "ac": "اے سی", "switchboard": "سوئچ بورڈ", "door": "دروازہ", "window": "کھڑکی", "rack": "شیلف",
          "beam": "بیم", "other": "دوسری چیز"}
_PLACE = {"top": "اوپر", "middle": "درمیان", "bottom": "نیچے", "left": "بائیں", "center": "بیچ", "right": "دائیں"}
_QUESTION = {"a door": "دروازہ", "a window": "کھڑکی", "an AC": "اے سی", "a switchboard": "سوئچ بورڈ", "a rack or shelf": "شیلف",
             "a beam or ceiling design": "بیم یا چھت کا ڈیزائن", "something that needs no panel": "ایسی جگہ جہاں شیٹ نہیں لگنی"}

_MANY = {"beams": "بیم", "ACs": "اے سی", "shelves": "شیلفیں", "switchboards": "سوئچ بورڈ", "windows": "کھڑکیاں",
         "doors": "دروازے"}

# Notes and errors written by the engine and the agents.
_MESSAGES = [
    (r"No clearance (?:is known|found) for (?:the )?(AC|switchboard).*",
     lambda m: f"{_THING[m[1]]} کے گرد محفوظ فاصلہ معلوم نہیں۔ کاٹنے سے پہلے خود دیکھ لیں۔"),
    (r"Switch off the power and ask an electrician.*",
     lambda m: "سوئچ بورڈ کے قریب پینل کاٹنے یا لگانے سے پہلے بجلی بند کریں اور الیکٹریشن سے پوچھیں۔"),
    (r"The openings cover the whole wall.*", lambda m: "خالی جگہیں پوری دیوار پر ہیں، اس لیے شیٹ کی ضرورت نہیں۔"),
    (r"This wall gives no sheet saving.*", lambda m: "اس دیوار پر شیٹ نہیں بچتی، کیونکہ شیٹ پوری ہی ملتی ہے۔"),
    (r"This plan needs more sheets than the rough method.*",
     lambda m: "بلیڈ کے ضائع حصے کی وجہ سے اس پلان میں عام طریقے سے زیادہ شیٹیں لگتی ہیں۔ یہاں پوری شیٹیں لگانا بہتر ہے۔"),
    (r"(\d+) piece\(s\) are thinner than 2 inches.*", lambda m: f"{m[1]} ٹکڑے 2 انچ سے پتلے ہیں۔ انہیں آہستہ اور احتیاط سے کاٹیں۔"),
    (r"Some pieces are turned sideways.*", lambda m: "کچھ ٹکڑے شیٹ پر گھما کر رکھے گئے ہیں۔ ایسا صرف سادہ شیٹ کے ساتھ کریں۔"),
    (r"(O\d+) \((\w+)\) is completely outside.*", lambda m: f"{m[1]} ({_THING.get(m[2], m[2])}) دیوار سے باہر ہے، اس لیے اسے چھوڑ دیا گیا۔"),
    (r"(O\d+) \((\w+)\) went past the edge.*", lambda m: f"{m[1]} ({_THING.get(m[2], m[2])}) کا دیوار سے باہر والا حصہ چھوڑ دیا گیا۔"),
    (r"No material guides have been added.*", lambda m: "ابھی کوئی گائیڈ شامل نہیں کی گئی۔"),
    (r"This wall needs too many sheets.*", lambda m: "اس دیوار کے لیے بہت زیادہ شیٹیں چاہییں۔ سائز دیکھیں، یا دیوار کو حصوں میں بانٹیں۔"),
    (r"Is the box near the (\w+) (\w+) really (.+)\?",
     lambda m: f"کیا {_PLACE.get(m[1], m[1])} {_PLACE.get(m[2], m[2])} والا خانہ واقعی {_QUESTION.get(m[3], m[3])} ہے؟"),
    (r"(\d+) (\w+) look the same, so all of them are set to ([\d.]+) × ([\d.]+) in\..*",
     lambda m: f"{m[1]} {_MANY.get(m[2], 'چیزیں')} ایک جیسی لگتی ہیں، اس لیے سب کا سائز ایک رکھا گیا ہے: چوڑائی {m[3]} انچ، "
               f"اونچائی {m[4]} انچ۔ ایک کو ناپ لیں اور ضرورت ہو تو سائز درست کریں۔"),
    (r"A door is ([\d.]+) in above the floor.*",
     lambda m: f"ایک دروازہ فرش سے {m[1]} انچ اوپر ہے۔ دیکھیں کہ تصویر میں فرش کی لکیر نظر آ رہی ہے یا نہیں۔"),
    (r"A door is ([\d.]+) in high, but most.*",
     lambda m: f"ایک دروازے کی اونچائی {m[1]} انچ ہے، جبکہ عام دروازے 78 سے 84 انچ کے ہوتے ہیں۔ دیوار کی چوڑائی، اونچائی اور "
               "چاروں کونے دوبارہ دیکھیں۔"),
    (r"The boxes cover almost the whole wall.*", lambda m: "خانے تقریباً پوری دیوار پر ہیں۔ دیکھیں کہ کوئی خانہ زیادہ بڑا تو نہیں۔"),
    (r"The shape near the (\w+) (\w+) is curved or sloping.*",
     lambda m: f"{_PLACE.get(m[1], m[1])} {_PLACE.get(m[2], m[2])} والی شکل گول یا ترچھی ہے۔ پلان اس کے گرد چوکور جگہ چھوڑتا ہے، "
               "اس لیے کھلے کونے ہاتھ سے پورے کریں۔"),
    (r"The photo is very dark.*", lambda m: "تصویر بہت اندھیری ہے۔ بہتر سائز کے لیے لائٹ جلا کر دوبارہ تصویر لیں۔"),
    (r"The photo looks blurred.*", lambda m: "تصویر دھندلی ہے۔ بہتر سائز کے لیے فون سیدھا پکڑ کر دوبارہ تصویر لیں۔"),
    (r"The photo was taken from a steep angle.*",
     lambda m: "تصویر بہت ترچھے زاویے سے لی گئی ہے۔ بہتر سائز کے لیے دیوار کے بیچ کے سامنے کھڑے ہو کر تصویر لیں۔"),
    (r"In the photo the wall looks about ([\d.]+) times .* make it ([\d.]+) times.*",
     lambda m: f"تصویر میں دیوار کی چوڑائی اونچائی سے تقریباً {m[1]} گنا لگتی ہے، لیکن آپ کے لکھے ہوئے سائز میں یہ {m[2]} گنا ہے۔ "
               "دیوار کی چوڑائی، اونچائی اور چاروں کونے دوبارہ دیکھیں۔"),
    (r"No API key has been added, so AI detection.*", lambda m: "کوئی API key شامل نہیں، اس لیے اے آئی بند ہے۔ خالی جگہیں ٹیبل میں خود لکھیں۔"),
    (r"AI could not read this photo\. Try again, or add the openings by hand in the table\.(.*)",
     lambda m: "اے آئی یہ تصویر نہیں پڑھ سکا۔ دوبارہ کوشش کریں، یا خالی جگہیں ٹیبل میں خود لکھیں۔" + m[1]),
]


def urdu() -> bool:
    return st.session_state.get("lang") == "ur"


# Choices with translated options. The browser remembers the option text, so each language needs
# its own widget; change_language() carries the chosen value over.
CHOICES = ("sheet_size", "blade", "how", "vision_source", "chosen_plan", "ask_language")


def choice_key(name: str) -> str:
    return f"{name}_ur" if urdu() else name


def change_language() -> None:
    """Runs when the switch is pressed, before the page is drawn again."""
    state = st.session_state
    new, old = ("_ur", "") if urdu() else ("", "_ur")
    for name in CHOICES:
        if name + old in state:
            state[name + new] = state[name + old]
    # The steps and the answers follow the language of the page.
    state.output_steps_language = "اردو" if urdu() else "English"
    state[choice_key("ask_language")] = "اردو" if urdu() else "Same as my question"


_PAIR = re.compile(r"\d[\d.]* × \d[\d.]*")


def t(text: str, **values) -> str:
    """The text in the chosen language, with values filled in."""
    if not urdu():
        return text.format(**values) if values else text
    chosen = URDU.get(text, text)
    chosen = chosen.format(**values) if values else chosen
    # Keep "10 × 8" in this order inside right-to-left text.
    return _PAIR.sub(lambda m: f"\u2066{m.group(0)}\u2069", chosen)


def message(text: str) -> str:
    """Translate a note, question or error that another part of the app wrote in English."""
    if not urdu():
        return text
    if text in URDU:
        return URDU[text]
    for pattern, write in _MESSAGES:
        match = re.fullmatch(pattern, text, flags=re.S)
        if match:
            return write(match)
    return text


def size(value) -> str:
    """'8 ft 4.5 in' or '8 فٹ 4.5 انچ'."""
    text = feet(value)
    return text.replace("ft", "فٹ").replace("in", "انچ") if urdu() else text
