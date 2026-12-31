"""Modern looks for Finch's websites.

Finch writes the page itself, word for word, with the person's own photos. An AI in the browser only designs the look, in one of several styles.
Edge checks every look, the person picks the one they like, and RL learns from both which styles to try first. The person's pick counts most.

    python -m finch.websites.looks try "nepal landmarks"               ChatGPT makes a look in the three most promising styles. You press its copy button for each
    python -m finch.websites.looks try "nepal landmarks" night bento   in these styles, or in "all"
    python -m finch.websites.looks try "nepal landmarks" gemini        with Gemini's website
    python -m finch.websites.looks try "nepal landmarks" huggingface   with a free AI on Hugging Face, where Finch does everything by itself
    python -m finch.websites.looks pick "nepal landmarks" "bento by gemini"   use that look for the site, and learn from the choice
    python -m finch.websites.looks learned                             what it thinks of each style so far

A photo is used by putting its file name in the site's details, as in: Phewa Lake | A calm lake | phewa.jpg
The part [Photo credits] becomes the small print at the end of the page.

ponytail: styles are learned for pages with and without photos only. Split by kind of site when there are enough choices to learn from.
"""
import base64
import copy
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from html import escape, unescape
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

from finch.websites import builder
from finch.assistant import Stop
from finch.ai.chooser import Chooser

HERE = Path(getattr(sys, '_MEIPASS', Path(__file__).parent))
LEARNED = (Path.home() / '.finch' / 'looks.json') if getattr(sys, 'frozen', False) else HERE / 'looks.json'
FONTS = {'Bricolage Grotesque': 'bricolage', 'Instrument Sans': 'instrument', 'Anek Latin': 'anek', 'Schibsted Grotesk': 'schibsted'}
PHOTO = re.compile(r'[\w -]+\.(?:jpe?g|png|webp)', re.I)
PRICE = re.compile(r'(?:\b(?:rs|npr)\b\.?|रु\.?|[₹$€£])\s?\d|\d\s?(?:[€£]|(?:euros?|rupees|rs)\b|रुपैयाँ)', re.I)
CREDITS = 'photo credits'
SCREEN = 800                    # height in pixels that 100vh stands for in pictures and checks
FROM_CHECKS, FROM_PERSON = .3, 1.5       # how much is learned from what Edge measured, and from what the person picked

STYLES = {
    'bento': 'A bento grid. Each part is a tight mosaic of tiles with generous rounded corners (24px or more) and small even gaps. The first tile is much larger. '
             'Some tiles are photo with words over it, some have a calm solid colour from the palette with the photo in one half. No holes in the mosaic.',
    'gallery': 'Photography first. The header is the photo, filling the whole first screen, with a huge title low on the left over a soft dark fade. '
               'Every card is a large photo with its words on the lower part of the photo, over a fade. Cards have different sizes: one leads each part.',
    'poster': 'Swiss poster. White or very light cool background, enormous tight grotesque type that almost fills the width, one single strong colour used in large flat areas, '
              'a strict 12 column grid, square corners, photos in different proportions, no boxes, no shadows, no lines.',
    'night': 'A night scene. Deep blue-violet background taken from dusk (not black), photos that glow against it, one warm light accent, a menu of frosted glass that stays at the top, '
             'wide calm spacing, large soft-cornered photos with the words below them.',
    'swipe': 'Swipeable rows, like a travel app. Each part is a row of tall portrait photo cards that scrolls sideways with scroll-snap, the next card peeking in from the right, '
             'words on the photo, the heading of the part very large above the row. Fresh light background, one lively accent.',
    'split': 'Big alternating bands. Each card is a full-width row about 480px high on a computer: photo on one side from edge to edge, words large on the other side, '
             'the sides swapping from row to row (:nth-child(even)). Each part has its own background colour from one harmonious palette.',
}

# Finch puts everything in its place in each style, for an AI with little room: that room is not enough for a layout and a design.
# So the AI designs the colours, the type, the cards and the buttons. The rules are weak like those of OWN below, and only count where there are photos.
_BESIDE = """header:where(:has(img)) { min-height: 0 } header img { position: relative; height: 46vh } header .words:where(img + *) { grid-area: 2 / 1; padding: 40px 24px; background: var(--deep) }
@media (min-width: 800px) { header:where(:has(img)) { grid-template-columns: 1fr 1fr; align-items: stretch } header img { grid-area: 1 / 2; height: 86vh }
header .words:where(img + *) { grid-area: 1 / 1; padding: 56px 24px 56px max(20px, calc(50vw - 590px)); align-content: end } h1:where(img + .words *) { font-size: min(clamp(46px, 7vw, 96px), var(--fit)) } }
"""
_ABOVE = """header:where(:has(img)) { min-height: 0 } header img { position: relative; grid-area: 2 / 1; height: 62vh } header .words:where(img + *) { background: none; padding-top: 72px; padding-bottom: 40px }
h1 { font-size: min(clamp(46px, 11.5vw, 150px), var(--fit)) }
"""
_ON_PHOTO = """.card:where(:has(img)) { min-height: 440px } .card img { position: absolute; inset: 0; height: 100%; aspect-ratio: auto } .card:where(:has(img)):hover img { transform: scale(1.03) }
.button:where(img + .words *) { color: #fff; background: color-mix(in srgb, var(--deep, #14213a) 72%, transparent); border-color: rgba(255,255,255,.42) }
.button:where(img + .words *):hover { background: color-mix(in srgb, var(--deep, #14213a) 90%, transparent); border-color: #fff }
.card .words:where(img + *) { position: relative; flex: 0 0 auto; margin-top: auto; padding: 120px 26px 26px; color: #fff; background: linear-gradient(transparent, color-mix(in srgb, var(--deep) 78%, transparent) 110px, color-mix(in srgb, var(--deep) 93%, transparent) 200px) }
"""
_WHITE = 'The words lie on the photo, white, over a fade to --deep. Leave their colour and background as they are.'
PLACES = {          # what the AI is told about the top of the page and about a card, and the rules
    'bento': ('On a computer the title stands beside the photo, white on a tile in the colour --deep.', _WHITE + ' One card in three is a solid tile in the colour --deep with the photo above the words.',
              _BESIDE + 'header:where(:has(img)) { padding: 0 14px 14px; gap: 14px; background: var(--page) } header img, header .words:where(img + *) { border-radius: 28px }\n' + _ON_PHOTO +
              """.card:where(:nth-child(3n + 2):has(img)) { background: var(--deep) } .card img:where(.card:nth-child(3n + 2) *) { position: relative; flex: 1 1 260px; min-height: 200px }
.card .words:where(.card:nth-child(3n + 2) img + *) { flex: 0 0 auto; margin-top: 0; padding: 24px 26px 28px; background: none } .cards { gap: 14px }
"""),
    'gallery': ('The title lies on the photo, white, over a dark fade.', _WHITE + ' The photos form one wall with narrow gaps.',
                _ON_PHOTO + '.card { border-radius: 0 } .card:where(:has(img)) { min-height: 500px } .cards { gap: 8px } header .words:where(img + *) { padding-bottom: 64px }\n'),
    'poster': ('The title stands above the photo, white on the colour --deep. It almost fills the width.', 'The words stand below the photo, directly on the page, without a box.',
               _ABOVE + """.card { background: none; border-radius: 0; overflow: visible; border-top: 2px solid color-mix(in srgb, var(--ink) 16%, transparent); padding-top: 18px } .card img { height: 340px; aspect-ratio: auto } .card .words { padding: 18px 0 0 } h3 { font-size: min(28px, var(--fit)) }
h2 { font-size: min(clamp(48px, 8vw, 110px), var(--fit)) } .cards { gap: 40px } .tags li, .button { border-radius: 0 } .button { background: var(--ink); color: var(--page); border-color: var(--ink) }
.button:hover { background: var(--deep); border-color: var(--deep); color: #fff }
"""),
    'night': ('The title lies on the photo, white, over a dark fade.', 'The words stand below the photo, directly on the dark page, without a box. The link looks like a button in the colour --strong.',
              """nav { background: color-mix(in srgb, var(--page) 78%, transparent); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); border-bottom: 1px solid color-mix(in srgb, var(--ink) 12%, transparent) }
.card { background: none; overflow: visible } .card img { border-radius: 24px; aspect-ratio: 4 / 3 } .card .words { padding: 18px 0 0 } .cards { gap: 36px } section { padding-top: 112px }
.button { padding: 10px 18px; border-radius: 99px; background: var(--strong); color: var(--page); border-color: transparent; text-decoration: none }
.button:hover { background: var(--strong); border-color: transparent; filter: brightness(1.08) }
"""),
    'swipe': ('The title stands above the photo, in the colour --strong on the page. It almost fills the width.', _WHITE + ' The cards of a part form one row that is swiped sideways.',
              _ABOVE + 'header:where(:has(img)) { background: var(--page); color: var(--ink) } h1:where(img + .words *) { color: var(--strong) }\n' + _ON_PHOTO +
              """.cards { display: flex; overflow-x: auto; scroll-snap-type: x mandatory; gap: 16px; padding-bottom: 16px; scrollbar-width: thin; scrollbar-color: color-mix(in srgb, var(--ink) 28%, transparent) transparent }
.card { flex: 0 0 min(78vw, 400px); scroll-snap-align: start; border-radius: 28px } .card:where(:has(img)) { min-height: 500px } .card:where(:only-child, :first-child:nth-last-child(2), :nth-child(2):last-child) { flex-grow: 1 }
@media (min-width: 800px) { header:where(:has(img)) img { width: min(1180px, calc(100% - 40px)); margin: 0 auto; border-radius: 28px } }
"""),
    'split': ('On a computer the title stands beside the photo, white on the colour --deep.', 'On a computer a card is a wide row, with the photo in one half and the words in the other, on --page and --card in turn.',
              _BESIDE + """section { padding: 88px 0 0 } section > :where(:not(.cards)) { padding-left: max(20px, calc(50% - 590px)); padding-right: 20px } h2 { margin-bottom: 36px } .cards { gap: 0 }
.card { grid-column: span 6; border-radius: 0; background: var(--page) } .card:where(:nth-child(even)) { background: var(--card) }
.card .words:where(:not(img + *)) { padding: 28px 20px 28px max(20px, calc(50% - 590px)) } .card .button { margin-top: 16px }
.card img:only-child { aspect-ratio: 3 / 2; max-height: 70vh }
@media (min-width: 800px) { .card { grid-column: span 6 } .card:not(:has(.words)) { grid-column: span 3; min-height: 0 } .card:not(:has(.words)):last-child:nth-child(odd) { grid-column: span 6 } .card:where(:has(img)) { flex-direction: row; min-height: 460px } .card:where(:nth-child(even):has(img)) { flex-direction: row-reverse }
.card img { width: 50%; height: auto; aspect-ratio: auto } .card:where(:has(img)):hover img { transform: scale(1.02) } .card .words:where(img + *) { width: 50%; flex: 0 0 auto; padding: 56px; align-self: center } h3 { font-size: min(40px, var(--fit)) } }
"""),
}
MOSAIC = {2: '42', 3: '422', 4: '4224', 5: '42233', 6: '422222'}         # how many of the 6 columns each card takes. With 3, 5 or 6 cards the first one is 2 rows high
TYPE = {'bento': 'Bricolage Grotesque', 'gallery': 'Schibsted Grotesk', 'poster': 'Anek Latin', 'night': 'Instrument Sans', 'swipe': 'Anek Latin', 'split': 'Schibsted Grotesk'}       # so that they differ

BASE = """*, *::before, *::after { box-sizing: border-box }
html { scroll-behavior: smooth; -webkit-text-size-adjust: 100% }
body { margin: 0; overflow-wrap: break-word }
h1, h2, h3, p, ul { margin: 0; padding: 0 }
ul { list-style: none }
img { display: block; width: 100%; height: 100%; object-fit: cover }
header { position: relative }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; scroll-behavior: auto !important } }
"""

# Finch's own look, for when the AI's cannot be used. Five colours give the whole page its mood: a small AI chooses those first. :where() keeps its rules weak, so that a simple rule of the AI after it always wins.
OWN = """body { font: 400 18px/1.6 "Instrument Sans", "Segoe UI", "Nirmala UI", sans-serif; color: var(--ink, #14213a); background: var(--page, #f3f6fb) }
nav { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 24px; padding: 14px max(20px, calc(50% - 590px)); background: color-mix(in srgb, var(--page, #f3f6fb) 88%, transparent); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border-bottom: 1px solid color-mix(in srgb, var(--ink, #14213a) 10%, transparent); font-size: 15px; font-weight: 500 }
nav a { color: inherit; text-decoration: none; text-underline-offset: 6px; transition: color .18s ease } nav a:first-child { margin-right: auto; font-size: 16px; font-weight: 700; letter-spacing: -.01em } nav a:hover { color: var(--strong, #1d3f8f); text-decoration: underline }
header { display: grid; align-items: end; min-height: 60vh; background: var(--deep, #1d3f8f); color: #fff }
header:where(:has(img)) { min-height: 88vh } header > * { grid-area: 1 / 1; min-width: 0 } header img { position: absolute; inset: 0 }
header .words { position: relative; padding: 220px max(20px, calc(50% - 590px)) 56px } header .words:where(img + *) { background: linear-gradient(transparent, color-mix(in srgb, var(--deep, #0b1530) 72%, transparent) 210px, color-mix(in srgb, var(--deep, #0b1530) 93%, transparent)) }
h1, h2 { font-family: "Bricolage Grotesque", "Segoe UI", "Nirmala UI", sans-serif; font-weight: 700; letter-spacing: -.03em; line-height: 1 }
h1 { font-size: min(clamp(46px, 10vw, 128px), var(--fit, 999px)) } .lead { margin-top: 18px; max-width: 36ch; font-size: clamp(19px, 2vw, 24px); line-height: 1.45 }
section { padding: 88px max(20px, calc(50% - 590px)) 0 } h2 { margin-bottom: 32px; font-size: min(clamp(34px, 5vw, 60px), var(--fit, 999px)) } section > p { max-width: 62ch; margin-bottom: 14px; font-size: 18px; line-height: 1.65 } main:where(:last-child) { padding-bottom: 96px }
.cards { display: grid; gap: 18px; grid-template-columns: repeat(6, 1fr) } .card { position: relative; grid-column: span 6; display: flex; flex-direction: column; border-radius: 22px; overflow: hidden; background: var(--card, #fff); transition: transform .25s ease }
.card img { aspect-ratio: 3 / 2; height: auto; transition: transform .45s ease } .card .words { padding: 24px 26px 28px; display: flex; flex-direction: column; flex: 1; gap: 10px } h3 { font-size: min(24px, var(--fit, 999px)); line-height: 1.2 }
.button { display: inline-block; margin-top: auto; align-self: flex-start; padding: 9px 18px; border-radius: 99px; border: 1.5px solid color-mix(in srgb, currentColor 34%, transparent); font-size: 15px; line-height: 1.3; font-weight: 600; color: var(--strong, #1d3f8f); text-decoration: none; transition: background-color .18s ease, border-color .18s ease, transform .18s ease }
.button:hover { background: color-mix(in srgb, currentColor 10%, transparent); border-color: currentColor; transform: translateY(-1px) }
header .button { margin: 22px 12px 0 0; padding: 12px 24px; font-size: 17px; background: none; color: inherit; border: 2px solid currentColor } .tags { display: flex; flex-wrap: wrap; gap: 10px 12px; font-size: 17px; font-weight: 600 }
.tags li { padding: 10px 18px; border-radius: 99px; background: var(--card, #fff); border: 1px solid color-mix(in srgb, var(--ink, #14213a) 12%, transparent) }
a:focus-visible { outline: 3px solid var(--strong, #1d3f8f); outline-offset: 3px } footer { margin-top: 96px; padding: 48px max(20px, calc(50% - 590px)); background: var(--deep, #14213a); color: #fff; font-size: 14px; line-height: 1.5 }
footer p { font-weight: 600; margin-bottom: 14px } footer a { color: inherit; text-underline-offset: 3px } footer ul { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 8px 24px; margin-top: 8px }
@media (max-width: 799px) { nav { flex-wrap: nowrap; overflow-x: auto; white-space: nowrap; scrollbar-width: none } nav a:first-child { flex: 0 0 auto; max-width: 62vw; overflow: hidden; text-overflow: ellipsis } }
.words .price { font-size: 21px; font-weight: 700; line-height: 1.3 }
@media (max-width: 799px) { :where([data-short]) .card { grid-column: span 3 } :where([data-short]) .card:last-child:nth-child(odd) { grid-column: span 6 } :where([data-short]) .card .words { padding: 20px 14px } :where([data-short]) .button { padding: 8px 12px } }
section > p + .cards, .cards + p { margin-top: 28px } section > .button { margin: 6px 12px 20px 0 } .cards + .button { margin-top: 26px } p a { color: inherit; text-underline-offset: 4px } a[href^='tel:'] { white-space: nowrap }
@media (min-width: 800px) { .card { grid-column: span 3 } .card:where(:nth-last-child(3):nth-child(odd), :nth-last-child(3):nth-child(odd) ~ *) { grid-column: span 2 } .card:where(:only-child) { grid-column: span 6 } }
"""

ASK = """You are the lead designer of a studio known for modern websites that nobody mistakes for a template. Write the CSS for a one-page website. Its HTML has this shape:

{page}

It is about: {title}
The person's wish: {look}

The direction for this design: {style}

How to make it feel modern:
- One bold idea, taken from the direction, and everything around it quiet. Give photos room and make them big.
- Confident type: h1 with clamp() up to 90 to 150px on a computer, tight line-height and letter-spacing, h2 clearly large too, body text 17 to 19px.
- These fonts are there: Bricolage Grotesque (200 to 800), Instrument Sans (400 to 700), Anek Latin (100 to 800, font-stretch 75% to 125%), Schibsted Grotesk (400 to 900). Use one or two.
- A palette of 4 to 6 colours that belongs to the subject. Use the wide layout tools: grid, aspect-ratio, :nth-child, :has, clamp.
- Clear hover and focus-visible states.

Avoid what looks old or made by a machine: cream paper with serif titles, identical little boxes with a thin border or grey shadow, coloured bars on boxes, everything centred,
gradients as decoration, gradient text, small labels in capitals with wide spacing, arrows after links.

It must hold:
- Finch already sets: box-sizing, no margins on body, h1, h2, h3, p and ul, no list marks, img fills its box with object-fit: cover, header is position: relative.
- It fits a phone 390 pixels wide and a computer 1280 pixels wide. Nothing sticks out sideways. {count}
- Every text has a contrast of 4.5 to 1 with what is really behind it. Words on a photo need a dark fade behind them that starts well above the words.
- Every text and photo can be seen without scrolling effects or animations. No text in ::before or ::after.
- No url(), no @import, no @font-face.

Reply with only the CSS, in one code block."""

# For an AI with little room, which gets lost in long questions: one chat with small steps. It changes Finch's own look, so a step it skips does no harm.
STEPS = ["""You are the lead designer of a studio known for modern websites that nobody mistakes for a template. We give a one-page website a look of its own in four short steps. It is about: {title}

Its HTML has this shape:
{shape}

The direction for the design: {style}
The person's wish: {look}

A layout in this direction is ready: where everything stands and how large it is, the type too. You design the rest, so never write display, position, grid, width, height, font-size or line-height.
Also no url(), no @import, no gradient text, no small capitals, no shadows and no text in ::before.

Step 1, the colours. Every part of the page uses five colours. Reply with one rule that sets them all, body {{ --page: ; --card: ; --ink: ; --strong: ; --deep: ; }}, and one rule for h1, h2, h3 with font-family: "{font}"
and a weight and letter-spacing that suit the direction.
--page is the background, --card a second background that differs from it, --ink the text on both, --strong a lively colour that is easy to read on both, --deep a deep, rich colour that white words can lie on.
They belong to the subject and to the direction. Not navy blue, grey, black or cream.""",
         """Step 2, the title and the headings of the parts. {top} nav and h2 stand on --page.
Write at most 6 rules that give h1, .lead, h2 and nav the character of the design: weight, letter-spacing, colour. h1 is about 100px on a computer and h2 about 60px.""",
         """Step 3, one card. {card}
Write at most 6 rules for .card, .card h3, .card p, .button and .button:hover: corners, colours, the weight of the type, the shape of the button.""",
         """Step 4, the end of the page. It has the background --deep and white text.
Write at most 5 rules for .tags li, footer, footer a, footer a:hover and a:focus-visible."""]
BRIEF = '\nUse the five colours, as in var(--deep). Do not weigh options, decide at once. Reply with only the CSS, in one code block.'
FIX = """Edge opened the finished page and measured these problems:
{wrong}

For contrast change the colour of the text or of the background right behind it, or use a darker and higher fade, not text-shadow.
Reply with only the few extra CSS rules that put them right, in one code block. They are added at the end. Decide at once."""

REPAIR = """

Your last try was:
```css
{css}
```

Edge measured these problems:
{wrong}

Keep the design, put these right, and reply with the whole CSS in one code block."""

MEASURE = r"""
addEventListener('load', async () => {
  const pen = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true});
  const colour = c => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = c; pen.fillRect(0, 0, 1, 1); return [...pen.getImageData(0, 0, 1, 1).data] };
  const out = [];
  for (const frame of document.querySelectorAll('iframe')) {
    const d = frame.contentDocument, wide = +frame.width, where = wide < 500 ? 'On a phone' : 'On a computer', wrong = [], texts = [], nodes = [];
    await d.fonts.ready;
    const scrolls = e => { for (e = e.parentElement; e && e != d.body; e = e.parentElement) if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true };
    const label = e => e.localName + (e.classList.length ? '.' + e.classList[0] : '');
    if (d.documentElement.scrollWidth > wide + 1) {
      const wides = [...d.body.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > wide + 1 && !scrolls(e)).pop();
      wrong.push(`${where} ${wides ? label(wides) : 'the page'} sticks out on the right.`);
    }
    for (const e of d.body.querySelectorAll('*')) {
      const text = [...e.childNodes].filter(n => n.nodeType == 3).map(n => n.data.trim()).join(' ').trim();
      if (!text) continue;
      const range = d.createRange(); range.selectNodeContents(e);
      const s = getComputedStyle(e), r = (s.textOverflow == 'ellipsis' && s.overflowX == 'hidden' ? e : range).getBoundingClientRect(), size = parseFloat(s.fontSize), ink = colour(s.color), says = `"${text.slice(0, 40)}" (${label(e)} in ${label(e.parentElement)})`;
      let seen = ink[3] / 255; for (let p = e; p; p = p.parentElement) seen *= +getComputedStyle(p).opacity;
      if (r.width < 1 || r.height < 1 || s.visibility == 'hidden' || seen < .4) { wrong.push(`${where} the text ${says} cannot be seen.`); continue }
      if (scrolls(e) && (r.right > wide || r.left < 0)) continue;
      if (r.left < 0 || r.right > wide + 1) wrong.push(`${where} the text ${says} runs off the side.`);
      else if (r.left < 8) wrong.push(`${where} the text ${says} touches the edge of the screen. Give what is around it padding at the sides.`);
      if (wide > 500 && e.localName == 'h1' && size < 64 && !/\S{13}/.test(text)) wrong.push(`On a computer the title is only ${Math.round(size)}px. Make h1 at least 80px there.`);
      if (parseFloat(s.lineHeight) < size * .8) wrong.push(`${where} the lines of the text ${says} are too close together. Give it a line-height of 1 or more.`);
      if (size < 14) wrong.push(`${where} the text ${says} is only ${Math.round(size)}px. Use at least 14px.`);
      for (let p = e; p && p != d.body; p = p.parentElement) {
        const b = p.getBoundingClientRect(), o = getComputedStyle(p);
        if (/hidden|clip/.test(o.overflowY) && (r.bottom > b.bottom + 4 || r.top < b.top - 4)) { wrong.push(`${where} the text ${says} is cut off by ${label(p)}.`); break }
      }
      if (/^h[123]$/.test(e.localName)) for (const n of e.childNodes) for (const word of n.nodeType == 3 ? n.data.matchAll(/[^\s-]+/g) : []) {
        range.setStart(n, word.index); range.setEnd(n, word.index + word[0].length);
        if (new Set([...range.getClientRects()].map(b => Math.round(b.top))).size > 1) wrong.push(`${where} the word "${word[0]}" is broken in two. Make ${label(e)} smaller there.`);
      }
      const part = e.closest('.card, header, nav, footer, section');
      nodes.push(e);
      texts.push({says: `${where} the text ${says}`, at: `${part ? (part.matches('.card') ? part.querySelector('img') ? '.card:has(img)' : '.card:not(:has(img))' : part.localName) + (e.parentElement == part ? ' > ' : ' ') : ''}${label(e)}`, box: [r.left, r.top, r.right, r.bottom], ink: ink.slice(0, 3), big: size >= 24 || size >= 18.6 && s.fontWeight >= 700, nav: !!e.closest('nav')});
    }
    for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
      const [a, b] = [texts[i].box, texts[j].box], over = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), down = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
      if (over > 6 && down > 6 && !(texts[i].nav && texts[j].nav) && !nodes[i].contains(nodes[j]) && !(nodes[i].parentElement == nodes[j].parentElement && nodes[i].parentElement.localName == 'p')) wrong.push(`${texts[j].says} lies on top of ${texts[i].says.replace(/^.*?the text /, '')}.`);
    }
    const menu = d.querySelector('nav')?.offsetHeight, most = wide > 500 ? 90 : 160;
    if (menu > most) wrong.push(`${where} the menu is ${menu}px high and takes too much of the screen. Give nav a font-size of 15 to 17px.`);
    for (const c of d.querySelectorAll('.cards')) {
      const s = getComputedStyle(c), w = c.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), h = c.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom);
      const across = parseFloat(s.columnGap) || 0, down = parseFloat(s.rowGap) || 0;       // every card counts with its gap, so full rows are exactly 100%
      const full = [...c.children].reduce((sum, e) => sum + (e.offsetWidth + across) * (e.offsetHeight + down), 0) / ((w + across) * (h + down));
      if (full < .95 && c.scrollWidth <= c.clientWidth + 1) wrong.push(`${where} the ${c.children.length} cards of "${c.parentElement.querySelector('h2')?.textContent}" fill only ${Math.round(full * 100)}% of their place and leave holes.`);
    }
    for (const c of d.querySelectorAll('.cards')) if (c.scrollWidth > c.clientWidth + 1) {
      const end = c.getBoundingClientRect().right;
      if (![...c.children].some(e => { const r = e.getBoundingClientRect(); return r.left < end - 12 && r.right > end + 12 })) wrong.push(`${where} nothing shows that the cards of "${c.parentElement.querySelector('h2')?.textContent}" can be swiped. Make .card narrower there, such as 78vw, so that the next one peeks in.`);
    }
    for (const b of d.querySelectorAll('.button + .button')) {
      const a = b.previousElementSibling.getBoundingClientRect(), r = b.getBoundingClientRect();
      if (r.left < a.right + 6 && r.top < a.bottom + 4) wrong.push(`${where} the button "${b.textContent}" touches the one before it. Give .button a margin.`);
    }
    for (const c of d.querySelectorAll('.cards:not(:has(img)) .card')) {
      const range = d.createRange(); range.selectNodeContents(c.querySelector('.words'));
      const box = c.getBoundingClientRect(), free = box.height - range.getBoundingClientRect().height;
      const alike = [...c.parentElement.children].some(o => o != c && Math.abs(o.getBoundingClientRect().top - box.top) < 2 && Math.abs(o.getBoundingClientRect().height - box.height) < 2);       // as high as its neighbour
      if (free > 240 && !alike) wrong.push(`${where} "${c.textContent.trim().slice(0, 30)}" is an empty box with ${Math.round(free)}px of nothing. Make it lower.`);
    }
    for (const i of d.images) {
      const r = i.getBoundingClientRect();
      const c = getComputedStyle(i).position == 'absolute' && i.closest('.card')?.getBoundingClientRect();
      if (c && (r.bottom < c.bottom - 4 || r.right < c.right - 4)) wrong.push(`${where} the photo of "${i.alt}" does not fill its card and leaves an empty strip. Give it height: 100% and aspect-ratio: auto.`);
      if (r.width < 120 || r.height < 120) wrong.push(`${where} the photo in ${label(i.parentElement)} is too small or cannot be seen.`);
    }
    out.push({wrong, texts, high: Math.ceil(d.documentElement.scrollHeight)});
  }
  document.querySelector('pre').textContent = JSON.stringify(out);
  document.querySelectorAll('iframe').forEach(f => f.remove());
});
"""


# The page

def words(parts):
    """The page without its look: every text of the person, nothing else, in a shape that is easy to design."""
    def piece(p, name, kind=''):
        found, link = builder.contacts(p), builder.target(p)
        if link:
            (start, end, _), = found
            text, about = p, ''
            if link.startswith('http') and p[start:end] in link:
                if not p[end:].strip(' .)'):        # without words of its own a link shows its site. That is right in every language
                    text = p[:start].rstrip(' :-(') or urlsplit(link).hostname.removeprefix('www.')
                    if re.search(r'\b(?:at|on|to|via|from|is|visit|auf|unter|bei)$', text, re.I):
                        text = p            # "See all trips at" needs the address
                about = f' aria-label="{escape(text)}, {escape(name)}"' if name != p else ''
            return f'<a class="button" href="{escape(link)}"{about}>{escape(text)}</a>'
        if found and not re.sub(r'[\s,;/&]+', '', ''.join(p[a:b] for a, b in zip([0] + [e for _, e, _ in found], [s for s, _, _ in found] + [len(p)]))):
            return ''.join(piece(p[start:end], name) for start, end, _ in found)
        out, at = '', 0
        for start, end, link in found:
            out, at = out + f'{escape(p[at:start])}<a href="{escape(link)}">{escape(p[start:end])}</a>', end
        kind = kind or ' class="price"' * bool(len(p) < 30 and PRICE.search(p))
        return f'<p{kind}>{out}{escape(p[at:])}</p>'

    def photo(line, alt):
        return ''.join(f'<img src="{escape(p)}" alt="{escape(alt)}">' for p in line if PHOTO.fullmatch(p))
    names = [n for n in parts if n.lower() != CREDITS]
    ids = {n: re.sub(r'\W+', '-', n.lower()).strip('-') or f'part{i}' for i, n in enumerate(names)}
    first = [p for line in parts[names[0]] for p in line]
    title, *more = [p for p in first if not PHOTO.fullmatch(p)]
    out = [f'<nav><a href="#top">{escape(title)}</a>' + ''.join(f'<a href="#{ids[n]}">{escape(n)}</a>' for n in names[1:]) + '</nav>',
           f'<header id="top">{photo(first, "")}<div class="words"><h1>{escape(title)}</h1>' + ''.join(
               piece(p, title, ' class="lead"') for p in more) + '</div></header>', '<main>']
    for n in names[1:]:
        lines, inside = parts[n], ''
        shape, alone = builder.layout(lines), lambda line: bool(PHOTO.fullmatch(line[0])) and len(line) == 1

        def cards(lines):
            made = ''
            for line in lines:
                head, *rest = [p for p in line if not PHOTO.fullmatch(p)] or ['']
                made += f'<article class="card">{photo(line, head or n)}' + (f'<div class="words"><h3>{escape(head)}</h3>' + ''.join(piece(p, head) for p in rest) + '</div>') * bool(head) + '</article>\n'
            short = made.count('<article') > 3 and '<img' not in made and max(map(len, builder.shown(made))) < 15          # two of them fit next to each other on a phone
            return f'<div class="cards"{" data-short" * short}>\n{made}</div>'
        if shape == 'card':         # a long sentence or an address by itself is not the name of something
            inside = ''.join(''.join(piece(line[0], line[0]) for line in run) if text else cards(run) for text, run in groupby(
                lines, lambda line: len(line) == 1 and not alone(line) and bool(len(line[0]) > 60 or builder.contacts(line[0]))))
        elif shape == 'tag' and not any(map(alone, lines)):
            inside = '<ul class="tags">' + ''.join(f'<li>{escape(line[0])}</li>' for line in lines) + '</ul>'
        else:
            inside = ''.join(cards(run) if bare else ''.join(piece(line[0], line[0]) for line in run) for bare, run in groupby(lines, alone))
        out.append(f'<section id="{ids[n]}"><h2>{escape(n)}</h2>\n{inside}</section>')
    out.append('</main>')
    for n in parts:
        if n.lower() == CREDITS:
            out.append('<footer><p>Photos, made smaller for this page</p><ul>' + ''.join(
                f'<li><a href="{escape(builder.target(line[-1]))}">{escape(", ".join(line[:-1]))}</a></li>' for line in parts[n] if builder.target(line[-1])) + '</ul></footer>')
    return '\n'.join(out)


def page(html, css, title, folder):
    """The finished page in one file. Only photos from the site's own folder and Finch's own fonts are put in."""
    def data(file, kind):
        return f'data:{kind};base64,' + base64.b64encode(file.read_bytes()).decode()

    def photo(m):
        file = Path(folder) / unescape(m[1])
        if not file.is_file():
            raise Stop(f'The photo {file.name} is not in {folder}.')
        return f'src="{data(file, "image/" + file.suffix[1:].lower().replace("jpg", "jpeg"))}"'
    faces = ''.join(f'@font-face {{ font-family: "{name}"; font-weight: 100 900; font-stretch: 75% 125%; src: url({data(HERE / "fonts" / f"{file}.woff2", "font/woff2")}) }}\n'
                    for name, file in FONTS.items() if name in css)
    language = 'ne' if len(re.findall('[\u0900-\u097f]', html)) > 100 else 'en'
    return (f'<!DOCTYPE html>\n<html lang="{language}">\n<head>\n<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            f'style-src \'unsafe-inline\'; img-src data:; font-src data:">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{escape(title)}</title>\n'
            f'<style>\n{faces}{BASE}{css}\n</style>\n</head>\n<body>\n' + re.sub(r'src="([^"]+)"', photo, html) + '\n</body>\n</html>\n')


# Looking at it

def _still(text):
    """The page as a picture sees it: without motion, and with heights measured on a normal screen, however tall the picture is."""
    text = re.sub(r'(base64,[\w+/=]+)|(?<![\w.#-])(\d*\.?\d+)[sdl]?vh\b', lambda m: m[1] or f'{float(m[2]) * SCREEN / 100:g}px', text)
    return text.replace('</style>', '* { animation: none !important; transition: none !important }</style>', 1)


def _frames(texts, heights):
    return '<style>body{margin:0;display:flex;align-items:flex-start;background:#888}iframe{border:0;flex:none}pre{display:none}</style>' + ''.join(
        f'<iframe sandbox="allow-same-origin" width="{w}" height="{h}" srcdoc="{escape(t)}"></iframe>' for t, w, h in zip(texts, (1280, 390) * 2, heights))


def _light(c):
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (x / 255 for x in c[:3]))
    return .2126 * r + .7152 * g + .0722 * b


def _contrast(ink, behind):
    a, b = _light(ink), _light(behind)
    return (max(a, b) + .05) / (min(a, b) + .05)


def _worst(ink, pixels):
    """The colour behind a text that makes it hard to read. A tenth of the pixels may be worse."""
    return sorted(pixels, key=lambda p: _contrast(ink, p))[len(pixels) // 10]


def look_at(text):
    """What is wrong with a page, and a picture of it: on a computer at the left, on a phone at the right."""
    still = _still(text)
    bare = still.replace('</style>', '* { color: transparent !important; -webkit-text-fill-color: transparent !important; text-shadow: none !important; text-decoration-color: transparent !important }</style>', 1)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file, shot = Path(folder) / 'check.html', Path(folder) / 'shot.png'
        file.write_text(f'<!DOCTYPE html><meta charset="utf-8"><pre></pre>{_frames([still] * 2, [SCREEN] * 2)}<script>{MEASURE}</script>', encoding='utf-8')
        answer = re.search(r'<pre>(.+?)</pre>', builder._edge('--dump-dom', '--virtual-time-budget=8000', file.as_uri()).decode('utf-8', 'replace'), re.S)
        if not answer:
            raise Stop('Edge could not check the page.')
        found = json.loads(unescape(answer[1]))
        heights = [min(12000, f['high']) for f in found]
        file.write_text(f'<!DOCTYPE html><meta charset="utf-8">{_frames([still] * 2 + [bare] * 2, heights * 2)}', encoding='utf-8')
        builder._edge(f'--screenshot={shot}', f'--window-size=3340,{max(heights)}', file.as_uri())
        with Image.open(shot) as im:
            picture = im.convert('RGB')
    wrong = [w for f in found for w in f['wrong']]
    for f, start in zip(found, (1670, 2950)):
        for t in f['texts']:
            left, top, right, bottom = t['box']
            if bottom > picture.height:         # ponytail: the picture ends at 12000 pixels, so the contrast below that is not checked
                continue
            behind = picture.crop((int(start + left), int(top), int(start + right) + 1, int(bottom) + 1))
            behind.thumbnail((60, 30), Image.Resampling.NEAREST)
            raw = behind.tobytes()
            worst = _worst(t['ink'], [raw[i:i + 3] for i in range(0, len(raw), 3)])
            ratio, need = _contrast(t['ink'], worst), 3 if t['big'] else 4.5
            if ratio < need * .97:
                wrong.append(f'{t["says"]} is hard to read: #{bytes(t["ink"]).hex()} on about #{worst.hex()} has a contrast of {ratio:.1f} to 1 and it must be {need}. Its selector is {t["at"]}.')
    return list(dict.fromkeys(wrong)), picture.crop((0, 0, 1670, max(heights)))


# Designing

def _shape(html, title):
    """What the page's HTML looks like, without its texts, so that questions stay short."""
    photo, card = ('<img>' if mark in html else '' for mark in ('<header id="top"><img', '<article class="card"><img'))
    tags = ' <section><h2>a part</h2><ul class="tags"><li>two words</li> ...</ul></section>' if 'class="tags"' in html else ''
    return f"""<nav><a>name of the site</a> <a>a part</a> ...</nav>
<header>{photo}<div class="words"><h1>{title}</h1><p class="lead">one sentence</p></div></header>
<main>
<section><h2>a part</h2><div class="cards"><article class="card">{card}<div class="words"><h3>name</h3><p>one or two sentences</p><a class="button">example.com</a></div></article> ...</div></section>
...{tags}
</main>
<footer><p>one line</p><ul><li><a>photo credit</a></li> ...</ul></footer>"""


def _cards(html):
    """How many cards each group has."""
    return [part.count('class="card"') for part in html.split('class="cards"')[1:]]


def _start(style, html):
    """Finch's own look with everything in its place for this style. The sums for the widths of the cards depend on how many there are."""
    rules, group = '', '.cards:has(img) > ' * (style == 'bento')         # without photos the big tiles of the mosaic are empty boxes
    for n in sorted(set(_cards(html)) - {0}):
        wide = MOSAIC.get(n, '') if style == 'bento' else '6' * (n % 2) + '3' * (n - n % 2) if style == 'gallery' else ''
        rules += ''.join(f'{group}.card:nth-child({i}):nth-last-child({n + 1 - i}) {{ grid-column: span {w}{"; grid-row: span 2" * (style == "bento" and i == 1 and n in (3, 5, 6))} }}\n' for i, w in enumerate(wide, 1))
    colours = 'body { --page: #f3f6fb; --card: #fff; --ink: #14213a; --strong: #1d3f8f; --deep: #14213a }\n'         # until the AI has chosen others
    # The longest word has to fit: in the width of the words at the top, and in that of the page. A letter is about .62 of its size wide.
    title, heading, name = (max((len(w) for text in re.findall(f'<{tag}>(.*?)</{tag}>', html) for w in unescape(text).split()), default=1) * .62 for tag in ('h1', 'h2', 'h3'))
    colours += f'header .words, .card .words {{ container-type: inline-size }} h3 {{ --fit: calc(100cqi / {name:.1f}) }} h1 {{ --fit: calc(100cqi / {title:.1f}) }} h2 {{ --fit: calc((100vw - 48px) / {heading:.1f}) }}\n'
    if re.search('[\u0900-\u097f]', html):
        colours += 'h1, h2, h3 { line-height: 1.3 }\n'           # Nepali has signs above and below its letters
    # Among cards with a photo, one without is a tile in a colour with its words at the bottom, not an empty box
    tile = '.cards:has(img) > .card:not(:has(img))'
    colours += f'{tile} {{ background: var(--card) }} {tile} .words {{ justify-content: end }} {tile} h3 {{ font-size: min(32px, var(--fit)) }} {tile} .button {{ margin-top: 14px }}\n'
    colours += f'{tile} .words {{ padding: 26px }}\n' if style in ('night', 'poster') else '.card img:only-child { width: 100% }\n'
    return OWN + colours + PLACES[style][2] + (f'@media (min-width: 800px) {{\n{rules}}}\n' if rules else '')


def _steps(html, title, look, style):
    """The small questions for an AI with little room."""
    top, card, _ = PLACES[style]
    known = dict(title=title, shape=_shape(html, title), style=STYLES[style], look=look or 'your choice', font=TYPE[style], top=top, card=card)
    return [s.format(**known) + BRIEF for s in STEPS]


def _whole(css):
    """CSS that may have been cut off, without its unfinished rule and with every block closed."""
    css = css[:css.rfind('}') + 1]
    return css + ' }' * (css.count('{') - css.count('}')) + '\n'


def _design(css):
    """The colours, type and shapes in the CSS of an AI with little room. Finch already put everything in its place, so what would move things is left out."""
    moves = re.compile(r'(font|font-size|line-height|display|position|inset|top|right|bottom|left|float|order|overflow|opacity|transform|filter|columns?|(row-|column-)?gap|aspect-ratio|((min|max)-)?(width|height)|(grid|flex|align|justify|place)(-.+)?'
                       r'|text-transform|font-variant.*|(text|box)-shadow|(?P<space>(margin|padding)(-.+)?))')

    def rule(m):
        kept = []
        for line in m[2].split(';'):
            found = moves.fullmatch(line.partition(':')[0].strip().lower())
            if '.words' in m[1] and line.strip().startswith('background') or '.card' in m[1] and 'gradient(' in line:
                continue                        # the fade behind words on a photo is Finch's
            if line.strip() and (not found or found['space'] and re.search(r'\.button|\.tags li', m[1])):        # buttons and labels may have any shape
                kept.append(line.strip())
        if re.search(r'(\.button|\.tags li)\s*(,|$)', m[1]) and re.search(r'^background(-color)?:(?!\s*(none|transparent))', '\n'.join(kept), re.M):
            kept.insert(0, 'padding: 10px 18px; text-decoration: none')         # room between the words and the edge, unless the AI says something else
        return f'{m[1]}{{ {"; ".join(kept)} }}' if kept else ''
    return re.sub(r'([^{}]*)\{([^{}]*)\}', rule, css)


def _readable(css, wrong):
    """Rules that give every text that is hard to read a colour that can be read there: one of the design's own if possible, otherwise white or black."""
    own = {name: value for name, value in re.findall(r'--(\w+):\s*(#[0-9a-f]{6})\b', css, re.I)}
    colours, rules = [own[n] for n in ('ink', 'page', 'deep') if n in own] + ['#ffffff', '#111111'], {}
    found = re.findall(r'on about (#\w{6}) has a contrast .* Its selector is (.+)\.', '\n'.join(wrong))
    for at in dict.fromkeys(a for _, a in found):
        contrast = {c: min(_contrast(bytes.fromhex(c[1:]), bytes.fromhex(behind[1:])) for behind, a in found if a == at) for c in colours}
        rules[at] = next((c for c in colours if contrast[c] >= 4.6), max(contrast, key=contrast.get))
    return ''.join(f'{at}{":not(:hover)" * at.split()[-1].startswith("a")} {{ color: {c} !important }}\n' for at, c in rules.items())


def make_look(parts, look, style, write, folder):
    """One look in one style: the AI designs it, Edge checks it, and the AI may repair it: once, or three times if it only adds small repairs.
    Returns dict(style, page, picture, wrong, own)."""
    html, title = words(parts), next(iter(parts.values()))[0][0]
    counts = _cards(html)
    count = f'The parts have {", ".join(map(str, counts))} cards, so choose columns and sizes that leave no holes.' if any(counts) else ''
    short = getattr(write, 'short', False)
    ask = ASK.format(page=_shape(html, title), title=title, look=look or 'your choice', style=STYLES[style], count=count)
    asks = _steps(html, title, look, style) if short else [ask]
    start = _start(style, html) if short else ''
    best, kept = None, start
    try:
        for turn in range(4 if short else 2):
            new = ''.join(_whole(builder.clean_style(builder.code(write(a)[0], 'css'))) for a in asks)
            if turn and '{' not in new:
                if not best:
                    break                       # nothing usable twice
                continue
            css, wrong = kept + (_design(new) if short else new), []
            if css.count('{') > start.count('{') + (2 if short else 5):
                text = page(html, css, title, folder)
                wrong, picture = look_at(text)
                mend = _readable(css, wrong)
                if mend:
                    mended = page(html, css + mend, title, folder)
                    left, seen = look_at(mended)
                    if len(left) < len(wrong):
                        css, text, wrong, picture = css + mend, mended, left, seen
                if best is None or len(wrong) < len(best['wrong']):
                    best = dict(style=style, page=text, picture=picture, wrong=wrong, own=False)
                    kept = css if short else ''
                if not wrong:
                    break
            problems = '\n'.join('- ' + w for w in wrong[:8 if short else 12]) or '- There was no usable CSS.'
            if not short:
                asks[0] += REPAIR.format(css=css, wrong=problems)
            elif best:
                asks = [FIX.format(wrong=problems)]
    finally:
        getattr(write, 'close', lambda: None)()
    if best is None or any('cannot be seen' in w or 'cut off' in w for w in best['wrong']) or len(best['wrong']) > 6:
        text, why = page(html, _start(style, html), title, folder), best['wrong'] if best else ['It gave no usable CSS.']
        wrong, picture = look_at(text)
        best = dict(style=style, page=text, picture=picture, wrong=wrong, own=True, why=why)
    return best


# Learning

TRUST = {"the AI's first idea": 1.0, "the AI's second idea": .6}         # to begin with. The person's picks change it
SUITS = {           # what each style is good for, short enough for an AI with little room
    'bento': 'a tidy mosaic of rounded tiles, for many different small facts',
    'gallery': 'a wall of large photos, for things that people want to see',
    'poster': 'huge type on one strong colour, loud and strict, works without photos',
    'night': 'dark and calm with one warm light, for evenings, music and quiet things',
    'swipe': 'rows of tall photo cards that are swiped, like a travel or shop app',
    'split': 'wide bands with a photo beside large words, calm, for telling a story step by step',
}
WHICH = """A multiple choice question. Do not write a website, HTML or styles: the answer is one short line.

A website is called "{title}". The top has {top} photo. Its other parts:
{parts}
The owner wants it to look: {look}

Which two of these styles suit it best?
{styles}

Decide at once. Your whole answer is this line in a code block, with two of the six names:
```
{{ best: NAME; second: NAME }}
```"""


def advice(parts, look, write):
    """The one or two styles that suit this site best according to the AI, or none. It is only asked if that costs the person no clicks."""
    if not getattr(write, 'short', False):
        return []
    photos = {n: sum(bool(PHOTO.fullmatch(p)) for line in lines for p in line) for n, lines in parts.items()}
    first, *rest = [n for n in parts if n.lower() != CREDITS]
    shape = '\n'.join(f'- {n}: {len(parts[n])} {"items" if any(len(line) > 1 for line in parts[n]) else "lines"}, {photos[n] or "no"} photos' for n in rest)
    write = copy.copy(write)            # a chat of its own
    try:
        answer = write(WHICH.format(title=next(p for line in parts[first] for p in line if not PHOTO.fullmatch(p)), top='a' if photos[first] else 'no', parts=shape or '- none',
                                    look=look or 'not said', styles='\n'.join(f'{n}: {d}' for n, d in SUITS.items())))[0]
    except Stop:
        return []
    finally:
        getattr(write, 'close', lambda: None)()
    return list(dict.fromkeys(n for n in re.findall(r'(?:best|second): *(\w+)', answer) if n in STYLES))


def clues(style, photos, ideas=()):
    return [style, f'{style} {"with" if photos else "without"} photos'] + [clue for clue, idea in zip(TRUST, ideas) if idea == style]


def learned():
    source = LEARNED if LEARNED.exists() or not getattr(sys, 'frozen', False) else HERE / 'looks.json'          # an installed Finch starts with what this one learned
    return Chooser(TRUST | (json.loads(source.read_text(encoding='utf-8')) if source.exists() else {}))


def learn(better, worse, photos, how_much=FROM_PERSON, ideas=()):
    """The better style becomes likelier than the worse one, most of all where that was a surprise."""
    chooser = learned()
    pair = [clues(better, photos, ideas), clues(worse, photos, ideas)]
    surprise = how_much * (1 - chooser.chances(pair)[0])
    for found, change in zip(pair, (surprise, -surprise)):
        for f in found:
            chooser.worth[f] = round(chooser.worth.get(f, 0) + change, 4)
    LEARNED.parent.mkdir(parents=True, exist_ok=True)
    LEARNED.write_text(json.dumps(chooser.worth, indent=1), encoding='utf-8')


def promising(photos, ideas=()):
    """Every style, the most promising first."""
    chances = learned().chances([clues(s, photos, ideas) for s in STYLES])
    return [s for _, s in sorted(zip(chances, STYLES), key=lambda x: -x[0])]


# Commands

def details(name):
    return builder.read_details(builder.new(name).read_text(encoding='utf-8-sig'))


def has_photos(parts):
    return any(PHOTO.fullmatch(p) for lines in parts.values() for line in lines for p in line)


def without_photos(parts):
    """The texts only, for AIs that write the whole page and know nothing of photos."""
    kept = {n: [[p for p in line if not PHOTO.fullmatch(p)] for line in lines] for n, lines in parts.items() if n.lower() != CREDITS}
    return {n: [line for line in lines if line] for n, lines in kept.items() if any(lines)}


def make(name, write, report=print):
    """The site in the most promising style. Returns (the page's file, a message for the person)."""
    parts, look = details(name)
    style = promising(has_photos(parts), advice(parts, look, write))[0]
    report(f'Designing the page in the style "{style}"...')
    made = make_look(parts, look, style, write, builder.folder(name))
    file = _use(name, made['page'], made['picture'])
    says = f'The page is ready: {file}\n' + (f"The AI's look could not be used, so this is Finch's own." if made['own'] else f'The look is by {write.name}, in the style "{style}".')
    if made['wrong']:
        says += '\nSmall problems that are left:\n' + '\n'.join('- ' + w for w in made['wrong'])
    return file, says + f'\nTo see other styles: python -m finch.websites.looks try "{name}"'


def _use(name, text, picture):
    """Make this the site's page. The one before is kept."""
    file = builder.folder(name) / 'index.html'
    if file.exists():
        file.replace(file.with_name('index before.html'))
    file.write_text(text, encoding='utf-8')
    picture.save(file.with_name('picture.png'))
    return file


def offer(name, styles, write, report=print):
    """Design a look in each of these styles, or in the three most promising ones, and learn from how they came out. They are kept in the site's folder."""
    parts, look = details(name)
    folder = builder.folder(name)
    keep, photos = folder / 'looks', has_photos(parts)
    keep.mkdir(exist_ok=True)
    if not styles:
        ideas = advice(parts, look, write)
        (keep / 'ideas.txt').write_text(' '.join(ideas), encoding='utf-8')          # for when the person picks
        styles = promising(photos, ideas)[:3]

    def one(style):
        report(f'Designing the style "{style}"...')
        try:
            made = make_look(parts, look, style, copy.copy(write), folder)          # a chat of its own
        except Stop as e:
            report(f'{style}: {e}')
            return None
        if made['own']:
            report(' '.join([f"{style}: the AI's look could not be used.", *made['why'][:3]]))
            return made
        made['name'] = f'{style} by {write.name}'
        (keep / f'{made["name"]}.html').write_text(made['page'], encoding='utf-8')
        made['picture'].save(keep / f'{made["name"]}.png')
        report(f'{style}: ready, with {len(made["wrong"]) or "no"} problems')
        return made
    with ThreadPoolExecutor(2 if getattr(write, 'short', False) else 1) as pool:    # where the person has to click, one at a time
        looks = [m for m in pool.map(one, styles) if m]

    def faults(m):
        return m['own'], len(m['wrong'])
    for better in looks:
        for worse in looks:
            if faults(better) < faults(worse):
                learn(better['style'], worse['style'], photos, FROM_CHECKS / (len(looks) - 1))      # one page is one lesson, however many styles it was made in
    looks = [m for m in looks if not m['own']]
    if not looks:
        raise Stop('No look could be made. Try again later.')
    return looks


def side_by_side(name):
    """One page with a picture of every look that was made for this site, to choose from."""
    file = builder.folder(name) / 'looks' / 'choose.html'
    looks = sorted(f.stem for f in file.parent.glob('*.png'))
    cards = ''.join(
        f'<section class="card"><div class="bar"><h2><a href="{escape(m)}.html">{i}. {escape(m.capitalize())}</a></h2>'
        f'<div class="actions"><a class="btn" href="{escape(m)}.html">Open</a>'
        f'<button type="button" class="btn copy" data-cmd="python -m finch.websites.looks pick &quot;{escape(name)}&quot; &quot;{escape(m)}&quot;">Copy pick</button></div></div>'
        f'<div class="frame"><a href="{escape(m)}.html"><img src="{escape(m)}.png" alt="{escape(m)}"></a></div></section>'
        for i, m in enumerate(looks, 1))
    html = (f'<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Choose a look — {escape(name)}</title><style>'
            '*{box-sizing:border-box}body{margin:0;padding:32px clamp(20px,4vw,48px) 64px;font:16px/1.5 "Segoe UI",system-ui,sans-serif;background:#eef2f7;color:#14213a}'
            'header{display:flex;flex-wrap:wrap;align-items:end;justify-content:space-between;gap:12px 24px;margin-bottom:28px}'
            'h1{margin:0;font-size:clamp(28px,4vw,40px);letter-spacing:-.02em}header p{margin:4px 0 0;color:#526176}'
            '.count{padding:6px 14px;border-radius:99px;background:#fff;border:1px solid #d5dde7;font-size:14px;font-weight:600;color:#0f6b5c}'
            'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:26px}'
            '.card{background:#fff;border:1px solid #d8e0eb;border-radius:16px;padding:18px;display:flex;flex-direction:column;gap:14px;transition:transform .2s ease,border-color .2s ease}'
            '.card:hover{transform:translateY(-2px);border-color:#9fb2c9}.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}'
            'h2{margin:0;font-size:21px;letter-spacing:-.01em}h2 a{color:inherit;text-decoration:none}h2 a:hover{color:#0f6b5c}'
            '.actions{display:flex;gap:8px}.btn{display:inline-flex;align-items:center;padding:6px 13px;border-radius:99px;border:1px solid #cfd8e3;background:#f7f9fc;color:#14213a;'
            'font:600 13px/1.2 "Segoe UI",system-ui,sans-serif;text-decoration:none;cursor:pointer;transition:background-color .15s ease,border-color .15s ease}'
            '.btn:hover{background:#e7edf5;border-color:#9fb2c9}.btn.copy{background:#0f6b5c;border-color:#0f6b5c;color:#fff}.btn.copy:hover{background:#0b5246}'
            '.frame{height:720px;overflow:auto;border-radius:10px;border:1px solid #e2e8f0;background:#f8fafc}img{width:100%;display:block}'
            '</style><header><div><h1>Which one do you like?</h1><p>Click a preview to inspect the full page, or copy its pick command.</p></div>'
            f'<span class="count">{len(looks)} looks</span></header><main>{cards}</main>'
            '<script>document.addEventListener("click",e=>{const b=e.target.closest(".copy");if(!b)return;'
            'navigator.clipboard?.writeText(b.dataset.cmd).then(()=>{const t=b.textContent;b.textContent="Copied!";'
            'setTimeout(()=>b.textContent=t,1500)})});</script>')
    file.write_text(html, encoding='utf-8')
    return file


def pick(name, look):
    """Use this look for the site, and learn from the person's choice."""
    folder = builder.folder(name)
    made = [f.stem for f in (folder / 'looks').glob('*.png')]
    if look not in made:
        raise Stop(f'There is no look called {look}. There are: {", ".join(made) or "none yet"}.')
    with Image.open(folder / 'looks' / f'{look}.png') as picture:
        file = _use(name, (folder / 'looks' / f'{look}.html').read_text(encoding='utf-8'), picture)
    style, ideas = look.split()[0], folder / 'looks' / 'ideas.txt'
    ideas = ideas.read_text(encoding='utf-8').split() if ideas.exists() else []
    for other in {m.split()[0] for m in made} - {style}:
        learn(style, other, has_photos(details(name)[0]), ideas=ideas)
    return file


def main():
    command, *rest = sys.argv[1:] or ['help']
    try:
        if command == 'try' and rest:
            for site in [w for w in rest[1:] if w in (*builder.WEBSITES, 'huggingface')] or ['chatgpt']:
                for m in offer(rest[0], [s for s in STYLES if s in rest[1:] or 'all' in rest[1:]], builder.website(site)):
                    print(m['name'], *m['wrong'][:3], sep='\n     ')
            builder.show(side_by_side(rest[0]).as_uri())
        elif command == 'pick' and len(rest) > 1:
            file = pick(*rest[:2])
            print(f'The site now uses this look: {file}')
            builder.show_code(file)
            builder.show(file.as_uri())
        elif command == 'learned':
            for photos in (True, False):
                print('With photos:' if photos else 'Without photos:', ', '.join(promising(photos)))
            print(json.dumps(learned().worth, indent=1))
        else:
            print(__doc__)
    except Stop as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main()
