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
    "Start with my wall": "اپنی دیوار سے شروع کریں",
    "Cutting plan": "کٹنگ پلان",
    "Door": "دروازہ", "Window": "کھڑکی", "AC": "اے سی", "Switchboard": "سوئچ بورڈ", "Rack or shelf": "شیلف",
    "Beam": "بیم", "Mirror": "آئینہ", "Other": "دیگر",
    "A 10 × 8 ft wall": "10 × 8 فٹ کی دیوار",
    "Sheet {n}": "شیٹ {n}",
    # step 1
    "Material": "میٹیریل",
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
    "Tick this only if the sheet is plain, with no pattern or grain direction.":
        "صرف تب چنیں جب شیٹ سادہ ہو اور اس پر کوئی ڈیزائن یا لکیریں نہ ہوں۔",
    "Without a plan: {n} full sheets": "پلان کے بغیر: {n} پوری شیٹیں",
    "Without a plan: 1 full sheet": "پلان کے بغیر: 1 پوری شیٹ",
    "Enter the wall's width and height to continue.": "آگے بڑھنے کے لیے دیوار کی چوڑائی اور اونچائی لکھیں۔",
    "{size} wide": "چوڑائی {size}", "{size} high": "اونچائی {size}",
    # step 2
    "Type the sizes": "سائز خود لکھیں",
    "Your wall": "آپ کی دیوار",
    "Photo": "تصویر", "Upload a photo": "تصویر اپ لوڈ کریں", "Use the camera": "کیمرا استعمال کریں",
    "Upload a wall photo": "دیوار کی تصویر اپ لوڈ کریں", "Take a photo": "تصویر کھینچیں",
    "Could not read this photo: {error}": "یہ تصویر نہیں کھل سکی: {error}",
    "Tap the <b>{corner}</b> corner of the wall ({n} of 4)": "دیوار کا <b>{corner}</b> کونا دبائیں (4 میں سے {n})",
    "top-left": "اوپر بائیں", "top-right": "اوپر دائیں", "bottom-right": "نیچے دائیں", "bottom-left": "نیچے بائیں",
    "Mark corners again": "کونے دوبارہ لگائیں", "Use another photo": "دوسری تصویر لیں",
    "Those 4 points do not make a proper wall shape. Press **Mark corners again**.":
        "یہ 4 نقطے دیوار کی صحیح شکل نہیں بناتے۔ **کونے دوبارہ لگائیں** دبائیں۔",
    "Stop the sheets below the beams": "شیٹیں بیم کے نیچے ختم کریں",
    "One straight cut below all the beams needs far fewer pieces than cutting around each one.":
        "تمام بیم کے نیچے ایک سیدھا کٹ لگانے سے ہر بیم کے گرد کاٹنے کی نسبت بہت کم ٹکڑے بنتے ہیں۔",
    "Type": "قسم", "From left": "بائیں سے", "From floor": "فرش سے", "Width": "چوڑائی", "Height": "اونچائی",
    # step 3
    "Working on your plan...": "آپ کا پلان بن رہا ہے...",
    "**Rules agent:** reading the {material} installation guides": "**رولز ایجنٹ:** {material} لگانے کی گائیڈز پڑھ رہا ہے",
    "Found {n} rules, each with its source.": "{n} اصول ملے، ہر ایک کا حوالہ موجود ہے۔",
    "**Planner agent:** trying different ways to cut the sheets": "**پلانر ایجنٹ:** شیٹیں کاٹنے کے مختلف طریقے آزما رہا ہے",
    "AI did not answer, so the plan was explained without it. ({error})": "اے آئی نے جواب نہیں دیا، اس لیے پلان اس کے بغیر سمجھایا گیا۔ ({error})",
    "Plan": "پلان",
    "{sheets} sheets, {pieces} pieces, {joints} of joints": "{sheets} شیٹیں، {pieces} ٹکڑے، {joints} جوڑ",
    "(recommended)": "(بہترین)",
    "Fewer pieces means less cutting and fewer joints on the wall.": "کم ٹکڑوں کا مطلب ہے کم کٹائی اور دیوار پر کم جوڑ۔",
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
    "Language": "زبان",
    # ask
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
    # added for the step-by-step pages
    'Covering a wall with PVC or WPC panels? SheetWise plans around the doors and windows, so less sheet goes to waste.':
        'دیوار پر PVC یا WPC پینل لگا رہے ہیں؟ SheetWise دروازوں اور کھڑکیوں کو چھوڑ کر پلان بناتا ہے، تاکہ شیٹ کم ضائع ہو۔',
    'How it works':
        'یہ کیسے کام کرتا ہے',
    'Measure the wall':
        'دیوار ناپیں',
    'Type its width and height, and choose the sheet your shop sells.':
        'چوڑائی اور اونچائی لکھیں، اور وہ شیٹ چنیں جو دکان پر ملتی ہے۔',
    'AI marks the doors, windows and shelves. You check the sizes.':
        'اے آئی دروازوں، کھڑکیوں اور شیلفوں پر نشان لگاتا ہے۔ آپ سائز چیک کرتے ہیں۔',
    'Buy and cut':
        'خریدیں اور کاٹیں',
    'See how many sheets to buy and where to cut each one. Save it as a PDF.':
        'دیکھیں کتنی شیٹیں خریدنی ہیں اور ہر شیٹ کہاں سے کاٹنی ہے۔ PDF محفوظ کریں۔',
    'Wall':
        'دیوار',
    'On the wall':
        'دیوار پر کیا ہے',
    'Back':
        'واپس',
    'How big is your wall?':
        'آپ کی دیوار کتنی بڑی ہے؟',
    'Measure the whole wall with a tape, from one side to the other and from the floor to the ceiling. Include the doors and windows.':
        'پوری دیوار فیتے سے ناپیں، ایک طرف سے دوسری طرف تک اور فرش سے چھت تک۔ دروازے اور کھڑکیاں بھی شامل کریں۔',
    'Width, side to side':
        'چوڑائی، ایک طرف سے دوسری طرف تک',
    'Height, floor to ceiling':
        'اونچائی، فرش سے چھت تک',
    'Feet':
        'فٹ',
    'Inches':
        'انچ',
    'The person is 5 ft 6 in tall. If your wall looks wrong beside them, check the numbers.':
        'تصویر میں شخص کا قد 5 فٹ 6 انچ ہے۔ اگر دیوار اس کے ساتھ ٹھیک نہ لگے تو نمبر دوبارہ دیکھیں۔',
    'Next: choose the sheet':
        'آگے: شیٹ چنیں',
    'Next: what is on the wall':
        'آگے: دیوار پر کیا ہے',
    'Which sheet will you buy?':
        'آپ کون سی شیٹ خریدیں گے؟',
    'These are the panels that cover the wall. Ask your shop which ones they have.':
        'یہ وہ پینل ہیں جو دیوار پر لگتے ہیں۔ دکان سے پوچھیں کہ ان کے پاس کون سے ہیں۔',
    'Plastic sheet. Light, and water does not harm it. Good for kitchens, bathrooms and damp walls.':
        'پلاسٹک کی شیٹ۔ ہلکی ہوتی ہے اور پانی سے خراب نہیں ہوتی۔ کچن، باتھ روم اور نمی والی دیوار کے لیے اچھی ہے۔',
    'Wood powder mixed with plastic. Stronger and heavier, and looks like wood. Good for living rooms and shops.':
        'لکڑی کا برادہ اور پلاسٹک ملا کر بنتی ہے۔ زیادہ مضبوط اور بھاری ہوتی ہے اور لکڑی جیسی لگتی ہے۔ ڈرائنگ روم اور دکان کے لیے اچھی ہے۔',
    'I am not sure':
        'مجھے معلوم نہیں',
    'No problem. The number of sheets and the cuts are the same for both.':
        'کوئی بات نہیں۔ شیٹوں کی تعداد اور کٹ دونوں کے لیے ایک جیسے ہیں۔',
    'PVC':
        'PVC (پلاسٹک)',
    'WPC':
        'WPC (لکڑی اور پلاسٹک)',
    'Size of one sheet':
        'ایک شیٹ کا سائز',
    'Common':
        'سب سے عام',
    'For high walls':
        'اونچی دیوار کے لیے',
    'Narrow':
        'کم چوڑی',
    'Very narrow':
        'بہت کم چوڑی',
    'Type it':
        'خود لکھیں',
    'Saw and pattern (you can skip this)':
        'آری اور ڈیزائن (اسے چھوڑ سکتے ہیں)',
    'My sheet is plain, so pieces can be turned sideways':
        'میری شیٹ سادہ ہے، اس لیے ٹکڑے گھمائے جا سکتے ہیں',
    'Next, we leave out the doors and windows to try to save sheets.':
        'اگلے مرحلے میں دروازے اور کھڑکیاں نکال کر شیٹیں بچانے کی کوشش ہوگی۔',
    'What is on your wall?':
        'آپ کی دیوار پر کیا کیا ہے؟',
    'Doors, windows, mirrors, shelves and similar things need no sheet, so we plan around them.':
        'دروازے، کھڑکی، آئینے، شیلف اور ایسی چیزوں کی جگہ شیٹ نہیں لگتی، اس لیے پلان انہیں چھوڑ کر بنتا ہے۔',
    'Use a photo':
        'تصویر استعمال کریں',
    'AI finds the doors, windows and shelves for you. You only check them.':
        'اے آئی خود دروازے، کھڑکیاں اور شیلف ڈھونڈتا ہے۔ آپ صرف چیک کریں۔',
    'Pick a door, window or shelf from a list and type its size.':
        'فہرست سے دروازہ، کھڑکی یا شیلف چنیں اور اس کا سائز لکھیں۔',
    'Plain wall':
        'سادہ دیوار',
    'Nothing is on the wall, so sheets cover all of it.':
        'دیوار پر کچھ نہیں، اس لیے شیٹیں پوری دیوار پر لگیں گی۔',
    'My wall is plain':
        'میری دیوار سادہ ہے',
    'AI is off because no API key has been added. Choose **Type the sizes** to get the full plan and PDF.':
        'اے آئی بند ہے کیونکہ کوئی API key شامل نہیں۔ مکمل پلان اور PDF کے لیے **سائز خود لکھیں** چنیں۔',
    'Choose another way':
        'دوسرا طریقہ چنیں',
    'A plain wall. Sheets will cover all of it.':
        'سادہ دیوار۔ شیٹیں پوری دیوار پر لگیں گی۔',
    'Before you go on, measure each thing with a tape and correct its numbers. Sizes from a photo are only estimates.':
        'آگے بڑھنے سے پہلے ہر چیز فیتے سے ناپیں اور اس کے نمبر درست کریں۔ تصویر والے سائز صرف اندازے ہیں۔',
    'Sizes are correct, make my plan':
        'سائز درست ہیں، پلان بنائیں',
    'Make my plan':
        'پلان بنائیں',
    'Tap what you have on the wall':
        'جو چیز دیوار پر ہے اسے دبائیں',
    'It is added with its usual size. Then type your own size.':
        'وہ عام سائز کے ساتھ شامل ہو جائے گی۔ پھر اپنا سائز لکھیں۔',
    'On your wall: {n}':
        'آپ کی دیوار پر: {n}',
    'You have not chosen a material yet, so these are the rules for PVC.':
        'آپ نے ابھی میٹیریل نہیں چنا، اس لیے یہ PVC کے اصول ہیں۔',
    'Ask a question':
        'سوال پوچھیں',
    'Fixing rules':
        'لگانے کے اصول',
    'Checked {checked} plans and rejected {rejected}.':
        '{checked} پلان چیک کیے، {rejected} رد کیے۔',
    'Plan another wall':
        'نئی دیوار کا پلان',
    '{name}: the width and height must be above zero.':
        '{name}: چوڑائی اور اونچائی صفر سے زیادہ ہونی چاہیے۔',
    '{name} goes past the edge of the wall. Make it smaller or move it.':
        '{name} دیوار کے کنارے سے باہر جا رہا ہے۔ اسے چھوٹا کریں یا جگہ بدلیں۔',
    'What is it?':
        'یہ کیا ہے؟',
    'Width (inches)':
        'چوڑائی (انچ)',
    'Height (inches)':
        'اونچائی (انچ)',
    'From the left wall edge':
        'دیوار کے بائیں کنارے سے',
    'Up from the floor':
        'فرش سے اوپر',
    "Distance from the wall's left edge to this thing, in inches.":
        'دیوار کے بائیں کنارے سے اس چیز تک کا فاصلہ، انچ میں۔',
    'Distance from the floor to the bottom of this thing, in inches. A door is usually 0.':
        'فرش سے اس چیز کے نچلے حصے تک کا فاصلہ، انچ میں۔ دروازہ عموماً 0 ہوتا ہے۔',
    'Add another one like this':
        'ایسی ہی ایک اور شامل کریں',
    'Remove':
        'ہٹائیں',
    'A good photo':
        'اچھی تصویر',
    'Show the whole wall, with all 4 corners.':
        'پوری دیوار اور اس کے چاروں کونے نظر آئیں۔',
    'Stand in front of its middle.':
        'دیوار کے بیچ کے سامنے کھڑے ہوں۔',
    'Turn the lights on.':
        'لائٹ جلا لیں۔',
    'Looking for doors, windows, mirrors, shelves and more. This takes a few seconds...':
        'دروازے، کھڑکیاں، آئینے، شیلف اور باقی چیزیں ڈھونڈ رہے ہیں۔ چند سیکنڈ لگیں گے...',
    'AI found nothing on this wall. Add anything that it missed.':
        'اے آئی کو اس دیوار پر کچھ نہیں ملا۔ جو رہ گیا ہو اسے خود شامل کریں۔',
    'Adding: <b>{name}</b>. Tap one corner of it on the photo.':
        '<b>{name}</b> شامل کر رہے ہیں۔ تصویر پر اس کا ایک کونا دبائیں۔',
    'Now tap the <b>opposite corner</b> of it.':
        'اب اس کا <b>سامنے والا کونا</b> دبائیں۔',
    'Cancel':
        'منسوخ کریں',
    '{n} found on your wall':
        'دیوار پر {n} چیزیں ملیں',
    'Nothing marked yet':
        'ابھی کوئی نشان نہیں',
    'Tap a box on the photo, or a name here, to check its size.':
        'سائز دیکھنے کے لیے تصویر پر کوئی خانہ یا یہاں کوئی نام دبائیں۔',
    'Let the AI look again, or add things yourself.':
        'اے آئی سے دوبارہ ڈھونڈوائیں، یا خود چیزیں شامل کریں۔',
    'Add something it missed':
        'جو رہ گیا اسے شامل کریں',
    'What did it miss?':
        'کیا رہ گیا ہے؟',
    'Look again with AI':
        'اے آئی سے دوبارہ ڈھونڈیں',
    'Please check':
        'یہ دیکھ لیں',
    'Piece {n} of {total}':
        'ٹکڑا {n} (کل {total})',
    'Previous piece':
        'پچھلا ٹکڑا',
    'Next piece':
        'اگلا ٹکڑا',
    'All steps in one list':
        'تمام مراحل ایک فہرست میں',
    'Cut piece by piece':
        'ایک ایک ٹکڑا کاٹیں',
    '1. Cut it from sheet {n} of {total}':
        '1. اسے شیٹ {n} سے کاٹیں (کل {total})',
    '2. Fix it here on the wall':
        '2. اسے دیوار پر یہاں لگائیں',
    'Without a plan':
        'پلان کے بغیر',
    '**Measure again before you cut.** 17.25 in means 17 and a quarter inches (17 inches and 2 soot).':
        '**کاٹنے سے پہلے دوبارہ ناپیں۔** 17.25 انچ کا مطلب ہے سوا سترہ انچ (17 انچ اور 2 سوت)۔',
}

_THING = {"AC": "اے سی", "ac": "اے سی", "switchboard": "سوئچ بورڈ", "door": "دروازہ", "window": "کھڑکی", "rack": "شیلف",
          "beam": "بیم", "mirror": "آئینہ", "other": "دوسری چیز"}
_PLACE = {"top": "اوپر", "middle": "درمیان", "bottom": "نیچے", "left": "بائیں", "center": "بیچ", "right": "دائیں"}
_QUESTION = {"a door": "دروازہ", "a window": "کھڑکی", "a mirror": "آئینہ", "an AC": "اے سی", "a switchboard": "سوئچ بورڈ", "a rack or shelf": "شیلف",
             "a beam or ceiling design": "بیم یا چھت کا ڈیزائن", "something that needs no panel": "ایسی جگہ جہاں شیٹ نہیں لگنی"}

_MANY = {"beams": "بیم", "ACs": "اے سی", "shelves": "شیلفیں", "switchboards": "سوئچ بورڈ", "windows": "کھڑکیاں", "mirrors": "آئینے",
         "doors": "دروازے"}

# Notes and errors written by the engine and the agents.
_MESSAGES = [
    (r"No clearance (?:is known|found) for (?:the )?(AC|switchboard).*",
     lambda m: f"{_THING[m[1]]} کے گرد محفوظ فاصلہ معلوم نہیں۔ کاٹنے سے پہلے خود دیکھ لیں۔"),
    (r"Switch off the power and ask an electrician.*",
     lambda m: "سوئچ بورڈ کے قریب پینل کاٹنے یا لگانے سے پہلے بجلی بند کریں اور الیکٹریشن سے پوچھیں۔"),
    (r"The openings cover the whole wall.*", lambda m: "خالی جگہیں پوری دیوار پر ہیں، اس لیے شیٹ کی ضرورت نہیں۔"),
    (r"This wall gives no sheet saving.*", lambda m: "اس دیوار پر شیٹ نہیں بچتی، کیونکہ شیٹ پوری ہی ملتی ہے۔"),
    (r"This plan needs more sheets than covering.*",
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
CHOICES = ("material", "sheet_size", "blade", "how", "vision_source", "chosen_plan", "ask_language")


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
