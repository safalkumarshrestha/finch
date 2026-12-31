"""Builds a one-page website, such as a portfolio, from a person's own details.

An AI writes it, Edge opens it unseen and measures what is wrong, and the chooser (RL) decides what to ask the AI for next.
What the AI still gets wrong at the end, Finch writes itself in a plain way, so a finished page always comes out.

    python -m finch.websites.builder new portfolio             make the details file and open it in Notepad
    python -m finch.websites.builder new cafe "a small cafe in Pokhara"    the same, planned by the AI with example details to replace
    python -m finch.websites.builder make portfolio            build the page with the AI on this PC and open it in a private Edge window
    python -m finch.websites.builder make portfolio chatgpt    the same with an AI's website (chatgpt, gemini or claude). Finch opens the question in
                                                your Chrome, you press the copy button when the answer is there
    python -m finch.websites.builder make portfolio huggingface            the same with a free AI on Hugging Face. Finch does everything there, see browser_ai.py
    python -m finch.websites.builder make portfolio chatgpt gemini         two of them, taking turns
    python -m finch.websites.builder make portfolio gemini-key the same with Google's API and the key in GEMINI_API_KEY, without any pasting
    python -m finch.websites.builder practise 60               60 minutes of building pages for made-up people, to learn what to ask for
    python -m finch.websites.builder exam                      kinds of pages it never practised, against fixed rules

With any AI but the one on this PC, the details in the file are sent to that company. The AIs are only used in the browser. Finch does not press
buttons or read answers on these three, in a private window too: the terms of ChatGPT and Claude forbid it, and Google's forbid it on Gemini's chat pages.

The AI's answer is never trusted: only known tags, classes and the person's own links are kept, and the page may run no
scripts and load nothing from outside.

Pages by Gemini, ChatGPT or Claude get a modern look and may have photos, see looks.py. The AI on this PC makes plain ones without photos.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections import Counter
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from time import sleep, time
from types import SimpleNamespace

from finch.ai import brain
from finch.assistant import Stop
from finch.ai.chooser import Chooser

def _find_app(*candidates):
    for item in candidates:
        p = Path(item) if os.path.isabs(str(item)) else shutil.which(str(item))
        if p and Path(p).exists():
            return Path(p)
    return None


HERE = Path(getattr(sys, '_MEIPASS', Path(__file__).parent))
SITES = Path.home() / 'Finch sites'
LEARNED = (Path.home() / '.finch' / 'builder.json') if getattr(sys, 'frozen', False) else HERE / 'builder.json'
LOG = Path.home() / '.finch' / 'builds.jsonl'
EDGE = _find_app(
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    'microsoft-edge', 'microsoft-edge-stable', 'chromium', 'chromium-browser', 'google-chrome',
)
CHROME = _find_app(
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    'google-chrome', 'chromium', 'chromium-browser',
)
CODE = _find_app(
    Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Microsoft VS Code/Code.exe',
    r'C:\Program Files\Microsoft VS Code\Code.exe',
    '/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code',
    'code',
)
WEBSITES = {'chatgpt': 'https://chatgpt.com/?q={}', 'claude': 'https://claude.ai/', 'gemini': 'https://gemini.google.com/'}
ANSWER = re.compile(r'```|^=== |</\w+>|\bpaper\W+#|\bbody\s*\{', re.M | re.I)         # so that nothing else the person copies is taken
STYLE, COLOURS, WHOLE, ENOUGH = 'THE CSS', '*colours*', '*whole page*', '*enough*'      # what can be asked for, besides the parts by name
MOST_CALLS, MOST_TRIES = 12, 3
WORDS_ADDED = 45            # the AI may add this many words of its own to a part
KEEP = {'h1', 'h2', 'h3', 'p', 'ul', 'ol', 'li', 'div', 'span', 'strong', 'em', 'a', 'br'}
BLOCKS = KEEP - {'span', 'strong', 'em', 'a'}
DROP = {'script', 'style', 'head', 'title', 'template', 'iframe', 'object', 'svg', 'select', 'textarea', 'noscript'}
CLASSES = {'cards', 'card', 'tags', 'tag', 'lead', 'button'}

TEMPLATE = """# Fill this in, save it, and close Notepad. Lines that start with # are ignored.
# Every [Heading] becomes a part of the page. Add, rename or remove them as you like.
# One thing per line. Use | between a name, a description and a link. Words before a link become its button: Order now https://...

[Welcome]
# your name, then one line about you

[About]

[Skills]

[Projects]
# My project | What it does | https://...

[Contact]
# your email or links

[Look]
# how it should look, for example: dark blue and calm
"""

EXAMPLES = '# These are made-up examples from the AI. Replace them with your own words, then delete this line.'

HTML_RULES = """- Use only these tags: h1 h2 h3 p ul li div span strong a
- Use only these classes: "cards" around several cards, "card" around one item, "tags" around several short words, "tag" for one short word, "lead" for an opening sentence, "button" for an important link
- No style, no script, no pictures, no comments."""

CSS_RULES = """- Style body, nav, nav a, header, section, h1, h2, h3, p, a, .cards, .card, .tags, .tag, .lead and .button
- Choose a font, two or three colours that go together, and enough empty space. Every text needs strong contrast with what is behind it.
- It must fit a phone 390 pixels wide, and on a computer the .card boxes stand next to each other.
- header and section are as wide as the page, with padding on all sides. Text lines stay under 900 pixels.
- In each header and section the heading, the texts and the .cards all start at the same left edge, or all of them are centred.
- No pictures, no @import, no url(), no fixed positions."""

PART = """Write one part of a website as HTML.

The website is about: {title}
This part is called: {name}

These texts must all appear, letter for letter:
{facts}

Rules:
- {heading}
- You may add one or two short, friendly sentences. They may only say what the texts above already say. Never invent facts, numbers, dates, names or links.
""" + HTML_RULES + """

Reply with only the HTML, in one code block."""

LOOK = """Write the CSS for this one-page website.

{page}

How it should look: {look}

Rules:
""" + CSS_RULES + """

Reply with only the CSS, in one code block."""

ALL = """Write a one-page website.

It is about: {title}
How it should look: {look}

{parts}

Rules for the HTML of each part:
- All the texts of a part must appear in it, letter for letter. The first part starts with its first text in h1. Every other part starts with its name in h2.
- You may add one or two short, friendly sentences to a part. They may only say what its texts already say. Never invent facts, numbers, dates, names or links.
""" + HTML_RULES + """

Rules for the CSS:
- Finch puts the first part in header, the others each in a section, and a menu of links in nav.
""" + CSS_RULES + """

Reply in exactly this form, with nothing else:
{form}"""

WISH = """A person wants a one-page website. Plan its parts and write example texts for them.

Here is a good plan for "a website for a carpenter":

[Welcome]
Oak & Nail
Furniture made by hand in Graz

[About]
A small workshop with two carpenters.
We build tables, shelves and doors that last.

[What we make]
Tables | Solid oak, made to your size
Shelves | Fitted to your wall
Doors | New ones, and old ones repaired

[Prices]
Small table | from 300 euros
Shelf | from 90 euros

[Contact]
hello@example.com

[Look]
warm wood colours, calm

? What is the real name of the workshop?
? What do your tables and shelves cost?

Now write the plan for this request: {wish}

Rules:
- The first line under [Welcome] is a short made-up name, not a sentence.
- 3 to 5 parts after Welcome that suit this website, with your own headings. The last one is [Contact] with hello@example.com.
- Plain, short lines. At least one part has three or more lines of the form: thing | a few words about it
- If the person said how it should look, write that under [Look].
- End with two questions that start with ? and ask for simple real facts: a name, a price, a place, opening hours or an email.
- Reply with the plan only."""

TASTE = """Choose the colours and the font for a one-page website.

It is about: {title}
How it should look: {look}

Reply with exactly these five lines, with your own values:
paper: #...... (behind most of the text)
ink: #...... (the text, very dark on a light paper or very light on a dark paper)
card: #...... (behind small boxes, close to paper)
main: #...... (one strong colour for the top of the page and the buttons)
font: (one of Segoe UI, Georgia, Verdana, Trebuchet MS, Cambria, Calibri, Bahnschrift)"""

AGAIN = """

Your last try was:
{last}

What is wrong with it:
{wrong}

Write it again with all of that put right."""

DESIGN = """:root {{ --ink: {ink}; --paper: {paper}; --card: {card}; --main: {main}; --on: {on}; --line: color-mix(in srgb, var(--ink) 18%, var(--paper)) }}
* {{ box-sizing: border-box }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font: 17px/1.65 "{font}", "Segoe UI", "Nirmala UI", sans-serif }}
nav {{ display: flex; flex-wrap: wrap; gap: 6px 22px; padding: 16px max(20px, calc(50% - 480px)); background: var(--card); border-bottom: 1px solid var(--line) }}
nav a {{ text-decoration: none; font-weight: 600; font-size: 15px }}
header {{ padding: 88px max(20px, calc(50% - 480px)) 72px; background: var(--main); color: var(--on) }}
section {{ padding: 52px max(20px, calc(50% - 480px)); border-bottom: 1px solid var(--line) }}
h1 {{ margin: 0 0 12px; font: 700 clamp(38px, 7vw, 64px)/1.08 "{title}", "Nirmala UI", serif }}
h2 {{ margin: 0 0 20px; font: 700 28px/1.2 "{title}", "Nirmala UI", serif }}
h3 {{ margin: 0 0 6px; font-size: 19px }}
p {{ margin: 0 0 12px; max-width: 680px }}
a {{ color: inherit; text-underline-offset: 3px; overflow-wrap: anywhere }}
ul, ol {{ margin: 0 0 12px; padding-left: 22px }}
.lead {{ font-size: 20px }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 18px; padding: 0; list-style: none }}
.card {{ padding: 22px; background: var(--card); color: var(--ink); border: 1px solid var(--line); border-radius: 8px }}
.tags {{ display: flex; flex-wrap: wrap; gap: 10px; padding: 0; list-style: none }}
.tag {{ padding: 6px 14px; background: var(--card); color: var(--ink); border: 1px solid var(--line); border-radius: 6px }}
a.button {{ display: inline-block; padding: 9px 18px; background: var(--main); color: var(--on); border-radius: 6px; text-decoration: none }}
header a.button {{ background: var(--on); color: var(--main) }}
"""
FONTS = 'Segoe UI', 'Georgia', 'Verdana', 'Trebuchet MS', 'Cambria', 'Calibri', 'Bahnschrift'


def design(paper='#f7f4ee', ink='#1d2a33', card='#ffffff', main='#0f5c5c', font='Segoe UI'):
    """Finch's own look in the given colours. Text on the main colour is black or white, whichever is easier to read."""
    r, g, b = ((v / 255) ** 2.2 for v in bytes.fromhex(main[1:]))
    return DESIGN.format(paper=paper, ink=ink, card=card, main=main, on='#ffffff' if .2126 * r + .7152 * g + .0722 * b < .18 else '#000000',
                         font=font, title='Georgia' if font == 'Segoe UI' else font)


PLAIN = design()

# Runs in Edge beside the page, which is shown twice in frames of its own: as wide as a phone and as a computer.
MEASURE = r"""
addEventListener('load', () => {
  const found = [], add = (kind, text) => found.some(f => f[0] == kind) || found.push([kind, text]);
  const numbers = s => (s.match(/[\d.]+/g) || []).map(Number);
  const colour = s => { const c = numbers(s); return c.length < 3 ? null : [c[0], c[1], c[2], c.length > 3 ? c[3] : 1] };
  const light = c => { const [r, g, b] = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b };
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + .05) / (y + .05) };
  const over = (c, under) => [0, 1, 2].map(i => c[i] * c[3] + under[i] * (1 - c[3]));
  const hex = c => '#' + c.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const label = e => e.classList.length ? '.' + e.classList[0] : e.localName;
  function behind(e) {            // every colour that can be behind this element, more than one if there is a gradient
    if (!e) return [[255, 255, 255]];
    const s = getComputedStyle(e), image = s.backgroundImage.match(/rgba?\([^)]*\)/g);
    const own = (image || [s.backgroundColor]).map(colour).filter(c => c);
    return own.flatMap(c => c[3] == 1 ? [c.slice(0, 3)] : behind(e.parentElement).map(u => over(c, u))).slice(0, 8);
  }
  for (const frame of document.querySelectorAll('iframe')) {
    const d = frame.contentDocument, wide = +frame.width, phone = wide < 500, where = phone ? 'On a phone' : 'On a computer';
    if (d.documentElement.scrollWidth > wide + 1) {
      const out = [...d.body.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > wide + 1).pop();
      add('wide', `${where} ${wide} pixels wide, ${out ? label(out) : 'the page'} is too wide and sticks out on the right.`);
    }
    for (const e of d.body.querySelectorAll('*')) {
      const text = [...e.childNodes].filter(n => n.nodeType == 3).map(n => n.data.trim()).join(' ').trim();
      if (!text) continue;
      const s = getComputedStyle(e), r = e.getBoundingClientRect(), size = parseFloat(s.fontSize), says = `"${text.slice(0, 40)}" (${label(e)} in ${label(e.parentElement)})`;
      if (r.width < 1 || r.height < 1 || s.visibility == 'hidden' || s.opacity < .3 || r.right < 0 || r.bottom < 0) { add('hidden', `The text ${says} cannot be seen.`); continue }
      if (size < 14) add('small', `The text ${says} is only ${size} pixels high. Use at least 14px.`);
      const ink = colour(s.color);
      if (ink) {
        const worst = behind(e).map(b => [contrast(over(ink, b), b), b]).sort((a, b) => a[0] - b[0])[0];
        if (worst && worst[0] < (size >= 24 ? 3 : 4.5)) add('contrast ' + label(e), `The text ${says} is hard to read: ${hex(ink)} on ${hex(worst[1])}. Use a much darker or lighter colour for one of them.`);
      }
      if (phone && r.left < 10) add('edge', `On a phone the text ${says} touches the edge of the screen. Give header, section and nav at least 16px of padding on the left and right.`);
      if (!phone && e.localName == 'p' && r.width > 920) add('long', 'On a computer the lines of text are too long. Give p a max-width of about 700px.');
    }
    if (phone) continue;
    if (/^"?(times|serif)/i.test(getComputedStyle(d.body).fontFamily)) add('font', 'No font was chosen. Set font-family on body.');
    const parts = [...d.querySelectorAll('header, section')], boxes = [d.body, ...d.querySelectorAll('nav, header, section, .card')];
    if (boxes.every(e => behind(e).every(c => Math.min(...c) > 250))) add('white', 'Everything is plain white. Give body, header or the cards a background colour.');
    const seen = boxes.flatMap(e => [...behind(e), colour(getComputedStyle(e).color) || [0, 0, 0]]);
    if (seen.every(c => Math.max(...c.slice(0, 3)) - Math.min(...c.slice(0, 3)) < 30)) add('grey', 'Everything is grey. Use one strong colour, for example behind the header.');
    const links = [...d.querySelectorAll('nav a')].map(e => e.getBoundingClientRect());
    if (links.some((l, i) => i && Math.abs(l.top - links[i - 1].top) < 4 && l.left - links[i - 1].right < 8)) add('menu', 'The links in the menu run together. Leave at least 16px between them, for example with gap on nav.');
    for (const e of parts) {
      const s = getComputedStyle(e);
      if (parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) < 32) add('room', `The ${e.localName} parts are too close together. Give them at least 32px of padding above and below.`);
      let box = e;
      while (box.children.length == 1 && box.children[0].localName == 'div' && !box.children[0].className) box = box.children[0];
      const edges = [...box.children].map(c => {          // where the words of a heading or text are, and where other boxes are
        if (!/^(h[1-3]|p|a)$/.test(c.localName)) return c.getBoundingClientRect();
        const words = d.createRange(); words.selectNodeContents(c); return words.getBoundingClientRect();
      }).filter(r => r.width);
      const spread = where => Math.max(...edges.map(where)) - Math.min(...edges.map(where));
      if (spread(r => r.left) > 24 && spread(r => r.left + r.width / 2) > 24) add('line', `On a computer the heading, texts and cards in ${e.localName} do not line up. Give h1, h2, p and .cards the same max-width and the same left and right margins, so that they all start at the same left edge.`);
    }
    for (let i = 1; i < parts.length; i++)
      if (parts[i].getBoundingClientRect().top < parts[i - 1].getBoundingClientRect().bottom - 4) add('overlap', 'Parts of the page lie on top of each other or stand side by side. Header and sections go below each other, as wide as the page.');
    const h1 = d.querySelector('h1');
    if (h1 && parseFloat(getComputedStyle(h1).fontSize) < 30) add('title', 'The h1 title is too small. Use at least 34px.');
    for (const box of d.querySelectorAll('.cards')) {
      const [a, b] = box.children;
      if (b && Math.abs(a.getBoundingClientRect().top - b.getBoundingClientRect().top) > 4) add('cards', 'On a computer the .card boxes stand below each other. Make .cards a grid with columns next to each other.');
    }
  }
  document.querySelector('pre').textContent = JSON.stringify(found.map(f => f[1]));
  document.querySelectorAll('iframe').forEach(f => f.remove());
});
"""


# The person's details

def read_details(text):
    """Returns ({part: [[piece, ...], ...]}, how it should look). A [Heading] starts a part, | splits a line into pieces."""
    parts, now = {}, None
    for line in map(str.strip, text.splitlines()):
        if heading := re.fullmatch(r'\[(.+)\]', line):
            now = parts.setdefault(heading[1].strip(), [])
        elif line and not line.startswith('#'):
            if now is None:
                raise Stop('The details file must start with a [Heading].')
            now.append([p.strip() for p in line.split('|') if p.strip()])
    look = ' '.join(' '.join(line) for name in list(parts) if name.lower() == 'look' for line in parts.pop(name))
    parts = {name: [line for line in lines if line] for name, lines in parts.items() if any(lines)}
    if not parts:
        raise Stop('The details file is still empty. Fill it in first.')
    return parts, look


def plan(wish, write):
    """The AI plans a page from one sentence. Returns (text for a details file, its questions to the person)."""
    for _ in range(2):
        answer = write(WISH.format(wish=wish))[0]
        lines = [re.sub(r'^[-*\u2022]\s+|^\d+[.)]\s+|\*\*', '', line.strip()).strip() for line in answer.replace('```', '').splitlines()]
        questions = [line.strip('? ') + '?' for line in lines if line.startswith('?') and len(line) > 8][:3]
        kept, count = [], Counter()
        for line in lines:
            if heading := re.fullmatch(r'#*\s*\[([^\]|]{2,40})\]:?', line):
                part = heading[1].strip()
                kept.append(f'\n[{part}]')
            elif line and kept and not line.startswith(('?', '#')) and count[part] < 6 and len(line) < 300:
                # An address or number the AI made up could belong to a real person.
                line = re.sub(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', 'hello@example.com', line)
                line = re.sub(r'(?:https?://|www\.)\S+', 'https://example.com/', line)
                line = re.sub(r'\+?\d(?:[\s()-]?\d){6,}', '', line).strip(' |')
                pieces = line.split('|')
                for line in [line] if len(pieces) < 4 else pieces:      # a whole list written on one line
                    if line.strip():
                        count[part] += 1
                        kept.append(line.strip())
        try:
            text = EXAMPLES + '\n' + '\n'.join(kept) + '\n'
            if len(read_details(text)[0]) > 2:
                return text, questions
        except Stop:
            pass
    raise Stop('The AI could not plan this page. Please say it another way.')


CONTACT = re.compile(r"""(?P<mail>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)
    |(?P<web>(?:https?://|www\.)[^\s"<>]+|(?<![\w@.-])(?:[A-Za-z0-9-]+\.)+(?:com|org|net|info|edu|gov|np|in|io|app|shop|store|de|uk|eu)\b(?:/[^\s"<>]*)?)
    |(?P<phone>(?<![\w.:/-])(?:\(?\+\d{1,3}\)?[ -]?)?\(?\d[\d ()-]{6,18}\d(?![:./]?\d))""", re.X)


def contacts(text):
    """Every web address, mail address and phone number in a text, as [(start, end, link)]."""
    found = []
    for m in CONTACT.finditer(text):
        piece = m[0].rstrip('.,;:!?') if '(' in m[0] else m[0].rstrip('.,;:!?)')
        if m['mail']:
            link = 'mailto:' + piece
        elif m['web']:
            link = piece if '://' in piece else 'https://' + piece
        else:
            digits, abroad = ''.join(str(int(d)) for d in re.findall(r'\d', piece)), '+' in piece        # Nepali digits too
            abroad = abroad or bool(re.fullmatch(r'977\d{8,10}', digits) and re.match(r'\(?\S{3}\)?[ -]', piece))         # the + is often left out
            # A date, a year or an amount is no phone number. 98... and 97... are mobile numbers in Nepal.
            if re.search(r'\b\d\d?[- ]\d\d?[- ](?:19|20)\d\d\b', piece) or not 8 <= len(digits) <= 15 or not (
                    abroad or digits[0] == '0' and len(digits) > 8 or re.fullmatch(r'9[678]\d{8}', digits)):
                continue
            if abroad:
                digits = re.sub('^9770', '977', digits)         # the 0 is only for calls inside Nepal
            link = f'https://wa.me/{digits}' if abroad and 'whatsapp' in text.lower() else f'tel:{"+" * abroad}{digits}'
        found.append((m.start(), m.start() + len(piece), link))
    return found


def target(fact):
    """Where a short piece of text links to as a whole, or None. A few words may stand around the address: Order now https://..., Call us: 98..."""
    found = contacts(fact)
    if len(found) == 1:
        start, end, link = found[0]
        rest = fact[:start] + fact[end:]
        if len(rest.strip()) <= 40 and not re.search(r'\d(?:[ -]?\d){5}', rest):          # the rest is not a second number
            return link
    return None


# The page

class Cleaner(HTMLParser):
    """Keeps only known tags and classes and the person's own links, and closes what was left open."""

    def __init__(self, links):
        super().__init__(convert_charrefs=True)
        self.links, self.out, self.open, self.skip = links, [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in DROP:
            self.skip += 1
        if self.skip or tag not in KEEP:
            return
        if tag == 'br':
            self.out.append('<br>')
            return
        attrs, more = dict(attrs), ''
        kept = [c for c in (attrs.get('class') or '').split() if c in CLASSES]
        if kept:
            more += f' class="{" ".join(kept)}"'
        if tag == 'a' and attrs.get('href') in self.links:
            more += f' href="{escape(attrs["href"])}"'
        self.out.append(f'<{tag}{more}>')
        self.open.append(tag)

    def handle_endtag(self, tag):
        if tag in DROP:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in self.open:
            while (last := self.open.pop()) != tag:
                self.out.append(f'</{last}>')
            self.out.append(f'</{tag}>')

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data, quote=False))


def clean(html, links):
    c = Cleaner(links)
    c.feed(html)
    c.close()
    return ''.join(c.out + [f'</{t}>' for t in reversed(c.open)]).strip()


def mend(name, lines, html, first=False):
    """Put right what needs no AI: the heading, links that were written as plain text, and boxes that do not fit the content."""
    shape = '' if first else layout(lines)
    for other in {'card', 'tag'} - {shape}:
        html = re.sub(rf' class="{other}s?"', '', html)
    if not first:
        html = re.sub(rf'<(h[1-3]|p)(?: [^>]*)?>\s*{re.escape(escape(name, quote=False))}\s*:?\s*</\1>', '', html, count=1, flags=re.I)
        html = f'<h2>{escape(name, quote=False)}</h2>' + re.sub(r'<(/?)h[12]\b', r'<\1h3' if shape == 'card' else r'<\1p', html)
    for piece in (p for line in lines for p in line if target(p)):
        link, seen = f'href="{escape(target(piece))}"', re.escape(escape(piece, quote=False))
        if link not in html:
            html, done = re.subn(rf'<a((?: class="[^"]*")?)>(\s*{seen}\s*)</a>', rf'<a\1 {link}>\2</a>', html, count=1)
            if not done:
                html = re.sub(seen, f'<a {link}>{escape(piece, quote=False)}</a>', html, count=1)
    return html


def clean_style(css):
    """Without comments, tags (so it cannot end the style early) and anything loaded from outside."""
    css = re.sub(r'/\*.*?\*/|@import[^;]*;?|</?[a-z!][^>]*>?', '', css, flags=re.S | re.I)
    return re.sub(r'url\([^)]*\)', 'none', css, flags=re.I).strip()


def layout(lines):
    """How a part is best shown: 'card' for items of several pieces, 'tag' for a few short words, otherwise plain text."""
    if any(len(line) > 1 for line in lines):
        return 'card'
    return 'tag' if len(lines) > 1 and all(len(line[0]) < 28 and not target(line[0]) for line in lines) else ''


def plain(name, lines, first=False):
    """A part of the page without any AI: the person's texts and nothing else."""
    def show(piece):
        return f'<a href="{escape(target(piece))}">{escape(piece)}</a>' if target(piece) else escape(piece)
    if first:
        pieces = [p for line in lines for p in line]
        return f'<h1>{escape(pieces[0])}</h1>' + ''.join(f'<p class="lead">{show(p)}</p>' for p in pieces[1:])
    if layout(lines) == 'card':
        inside = '<div class="cards">' + ''.join('<div class="card">' + ''.join(
            f'<p>{show(p)}</p>' if i else f'<h3>{show(p)}</h3>' for i, p in enumerate(line)) + '</div>' for line in lines) + '</div>'
    elif layout(lines) == 'tag':
        inside = '<ul class="tags">' + ''.join(f'<li class="tag">{show(line[0])}</li>' for line in lines) + '</ul>'
    else:
        inside = ''.join(f'<p>{show(line[0])}</p>' for line in lines)
    return f'<h2>{escape(name)}</h2>{inside}'


def body(names, html):
    ids = [re.sub(r'\W+', '-', n.lower()).strip('-') or f'part{i}' for i, n in enumerate(names)]
    menu = ''.join(f'<a href="#{i}">{escape(n)}</a>' for i, n in list(zip(ids, names))[1:])
    first, *others = [f'id="{i}">\n{html[n]}\n' for i, n in zip(ids, names)]
    return (f'<nav>{menu}</nav>\n' if menu else '') + f'<header {first}</header>\n<main>\n' + ''.join(
        f'<section {o}</section>\n' for o in others) + '</main>'


def page(names, html, css, title):
    inside = body(names, html)
    language = 'ne' if len(re.findall('[\u0900-\u097f]', inside)) > 100 else 'en'
    return f"""<!DOCTYPE html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>
{css}
</style>
</head>
<body>
{inside}
</body>
</html>
"""


# Checks

def shown(html):
    """The text of some HTML as a list, one piece for each block."""
    text = re.sub(r'<(/?)(\w+)[^>]*>', lambda m: '\n' if m[2] in BLOCKS else '', html)
    return [' '.join(line.split()) for line in unescape(text).split('\n') if line.strip()]


def added(name, lines, html):
    """The words the AI put in by itself, for the person to check."""
    facts = [' '.join(p.split()) for line in lines for p in line] + [name]
    left = []
    for text in shown(html):
        for fact in sorted(facts, key=len, reverse=True):
            text = re.sub(r'(?<!\w)' + re.escape(fact) + r'(?!\w)', ' … ', text, flags=re.I)
        if re.search(r'\w', text):
            left.append(' '.join(text.split()))
    return left


def text_problems(name, lines, html, first=False):
    """What is wrong with the words and links of one part, in words the AI can use."""
    found, text = [], '\n'.join(shown(html)).casefold()
    for piece in (p for line in lines for p in line):
        if target(piece) and f'href="{escape(target(piece))}"' not in html:
            found.append(f'The link {target(piece)} is missing. Write it as <a href="{target(piece)}">.')
        elif not piece.startswith('http') and ' '.join(piece.split()).casefold() not in text:
            found.append(f'This text is missing or was changed: {piece}')
    title, says = ('h1', lines[0][0]) if first else ('h2', name)
    if says.casefold() not in ' '.join(shown(' '.join(re.findall(rf'<{title}[ >].*?</{title}>', html, re.S)))).casefold():
        found.append(f'It must start with <{title}>{says}</{title}>.')
    for wrong in sorted({'h1', 'h2'} - {title}):
        if re.search(rf'<{wrong}[ >]', html):
            found.append(f'It must not have a <{wrong}>.')
    shape = '' if first else layout(lines)
    if shape and len(re.findall(rf'class="(?:[^"]* )?{shape}[ "]', html)) < len(lines) or shape and len(lines) > 1 and f'{shape}s' not in html:
        found.append(f'Put each of the {len(lines)} items in its own box with class="{shape}", all of them inside one box with class="{shape}s".')
    if '|' in text and not any('|' in p for line in lines for p in line):
        found.append('Do not write the sign |. Give each piece of an item its own h3, p or a.')
    for piece in {p for line in lines for p in line if len(p) > 15 or target(p)}:
        if text.count(piece.casefold()) > max(1, sum(p.casefold().count(piece.casefold()) for line in lines for p in line)):
            found.append(f'This is written twice, write it once: {piece}')
    own = added(name, lines, html)
    given = set(re.findall(r'\d+', ' '.join(p for line in lines for p in line)))
    odd = [t for t in own if re.search(r'lorem|\[|\]|@|https?:|www\.|your name', t, re.I) or set(re.findall(r'\d+', t)) - given]
    if odd:
        found.append(f'This was invented and must go: {odd[0][:80]}')
    if len(' '.join(own).replace('…', '').split()) > WORDS_ADDED:
        found.append('Too much text was added. Add two short sentences at most.')
    return found


def _edge(*options, wait=60):
    """Run Edge unseen and private, with an empty profile of its own and no way to reach the internet."""
    if not EDGE:
        raise Stop('Microsoft Edge or Chromium was not found.')
    private = '--inprivate' if 'edge' in EDGE.name.lower() else '--incognito'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            return subprocess.run([str(EDGE), '--headless=new', private, f'--user-data-dir={folder}', '--no-first-run', '--disable-gpu',
                                   '--hide-scrollbars', '--disable-extensions', '--host-resolver-rules=MAP * ~NOTFOUND', *options],
                                  capture_output=True, timeout=wait).stdout
        except subprocess.TimeoutExpired:
            raise Stop('Edge did not answer.') from None


def show(*addresses):
    """Open something for the person, in a private Edge window (or default browser if unavailable)."""
    if EDGE:
        private = '--inprivate' if 'edge' in EDGE.name.lower() else '--incognito'
        subprocess.Popen([str(EDGE), private, *addresses])
    else:
        for address in addresses:
            webbrowser.open(address)


def show_code(file):
    """Open a page's folder in VS Code with this file in front, if VS Code is on this PC."""
    if CODE:
        subprocess.Popen([str(CODE), str(file.parent), str(file)])


def _frames(text, height):
    return ''.join(f'<iframe sandbox="allow-same-origin" width="{w}" height="{height}" srcdoc="{escape(text)}"></iframe>' for w in (390, 1280))


def look_problems(text):
    """Open a page in Edge as wide as a phone and as a computer, and say what is wrong with its look."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / 'check.html'
        file.write_text(f'<!DOCTYPE html><meta charset="utf-8"><pre></pre>{_frames(text, 900)}<script>{MEASURE}</script>', encoding='utf-8')
        out = _edge('--dump-dom', file.as_uri()).decode('utf-8', 'replace')
    answer = re.search(r'<pre>(.+?)</pre>', out, re.S)
    if not answer:
        raise Stop('Edge could not check the page.')
    return json.loads(unescape(answer[1]))


def photograph(text, file, height=1500):
    """One picture of the page on a phone and on a computer, side by side."""
    with tempfile.TemporaryDirectory() as folder:
        both = Path(folder) / 'both.html'
        both.write_text('<!DOCTYPE html><meta charset="utf-8"><style>body{margin:20px;display:flex;gap:20px;background:#888}iframe{border:0;flex:none}</style>'
                        + _frames(text, height), encoding='utf-8')
        _edge(f'--screenshot={Path(file).resolve()}', f'--window-size=1730,{height + 40}', both.as_uri())


# The AIs. Each takes a request and returns (answer, how many tokens it wrote).

class Local:
    """A model on this PC. It only writes text here, so also one that may not operate apps will do."""
    designer = False            # gemma:7b's own looks pass the checks but are dull beside Finch's design in its colours

    def __init__(self, model=None):
        have = [m['name'] for m in brain._call('tags', wait=5)['models']]
        self.model = model or next((m for m in (*brain.MODELS, *have) if m in have), None)
        if not self.model:
            raise Stop('No model was found in Ollama on this PC.')
        self.name = self.model.split(':')[0]

    def __call__(self, prompt):
        body = dict(model=self.model, messages=[dict(role='user', content=prompt)], stream=False, keep_alive='10m',
                    options=dict(temperature=.6, num_ctx=4096 if len(prompt) < 7500 else 8192, num_predict=1500))     # 4096 fits an 8 GB card
        if self.model.startswith('qwen'):
            body['think'] = False
        reply = brain._call('chat', body, wait=600)
        return reply['message']['content'], reply.get('eval_count', 0)


class GeminiKey:
    """Google's API. The details are sent to Google, which may use what is sent on the free plan to improve its products."""
    name, model = 'gemini', 'gemini-3.8-flash'

    def __init__(self):
        self.key = os.environ.get('GEMINI_API_KEY')
        if not self.key:
            raise Stop('There is no Gemini key on this PC. Make a free one at https://aistudio.google.com/apikey and save it as GEMINI_API_KEY.')

    def __call__(self, prompt):
        ask = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent',
                                     json.dumps(dict(contents=[dict(parts=[dict(text=prompt)])])).encode(),
                                     {'Content-Type': 'application/json', 'x-goog-api-key': self.key})
        try:
            with urllib.request.urlopen(ask, timeout=180) as reply:
                answer = json.load(reply)
        except urllib.error.HTTPError as e:
            raise Stop('The free Gemini limit is used up for now. Try again later.' if e.code == 429 else f'Gemini answered with error {e.code}.') from None
        except OSError:
            raise Stop('Gemini could not be reached.') from None
        pieces = (answer.get('candidates') or [{}])[0].get('content', {}).get('parts', [])
        return ''.join(p.get('text', '') for p in pieces), answer.get('usageMetadata', {}).get('candidatesTokenCount', 0)


def _clipboard(command, text=''):
    utf8 = '$u = New-Object Text.UTF8Encoding $false; [Console]::InputEncoding = $u; [Console]::OutputEncoding = $u; '
    return subprocess.run(['powershell.exe', '-NoProfile', '-Command', utf8 + command], input=text.encode(), capture_output=True, check=True).stdout.decode('utf-8', 'replace')


def copy(text):
    if sys.platform == 'win32':
        _clipboard('Set-Clipboard -Value ([Console]::In.ReadToEnd())', text)
    elif sys.platform == 'darwin':
        subprocess.run(['pbcopy'], input=text.encode('utf-8'), check=True)
    else:
        cmd = (['wl-copy'] if shutil.which('wl-copy') else
               ['xclip', '-selection', 'clipboard'] if shutil.which('xclip') else
               ['xsel', '--clipboard', '--input'])
        subprocess.run(cmd, input=text.encode('utf-8'), check=True)


def copied():
    """The text on the clipboard, empty if there is none."""
    if sys.platform == 'win32':
        return _clipboard('Get-Clipboard -Raw').replace('\r\n', '\n').strip()
    if sys.platform == 'darwin':
        return subprocess.run(['pbpaste'], capture_output=True, check=True).stdout.decode('utf-8', 'replace').replace('\r\n', '\n').strip()
    cmd = (['wl-paste', '-n'] if shutil.which('wl-paste') else
           ['xclip', '-selection', 'clipboard', '-o'] if shutil.which('xclip') else
           ['xsel', '--clipboard', '--output'])
    return subprocess.run(cmd, capture_output=True).stdout.decode('utf-8', 'replace').replace('\r\n', '\n').strip()


def copies():
    """A value that changes whenever something is copied."""
    if sys.platform == 'win32':
        import ctypes
        return ctypes.windll.user32.GetClipboardSequenceNumber()
    return copied()


class Website:
    """One or more AIs in the browser, such as "chatgpt and gemini", taking turns. Each question opens in the person's Chrome, or in a private
    Edge window without Chrome, and the person copies the answer there. Finch reads only the clipboard."""
    short = False           # whether it needs small questions

    def __init__(self, name, report=print, stopped=lambda: False):
        self.name, self.report, self.stopped, self.turn = name, report, stopped, 0

    def __call__(self, prompt):
        names = self.name.split(' and ')
        name = names[self.turn % len(names)]
        self.turn += 1
        copy(prompt)
        seen = copies()
        address = WEBSITES[name].format(urllib.parse.quote(prompt, safe=''))
        if CHROME:                  # a new tab in the person's own open browser, with their sign-in
            subprocess.Popen([str(CHROME), address])
        else:
            show(address)
        self.report(f'{name} is open. If the question is not in the box, click the box and press Ctrl+V. If it is not sent yet, press Enter.\n'
                    'When the answer is complete, press the copy button below it. I will do the rest.')
        while not self.stopped():
            sleep(.5)
            if copies() == seen:
                continue
            seen, answer = copies(), copied()
            if ANSWER.search(answer) and ' '.join(answer.split()) not in ' '.join(prompt.split()):
                return answer, len(answer) // 4
        raise Stop('You pressed Stop.')

    def close(self):
        """The windows are the person's."""


def website(names, report=print, stopped=lambda: False):
    """The writer for these AIs in the browser."""
    if names == 'huggingface':
        from finch.websites import browser_ai               # it needs this module too
        return browser_ai.HuggingFace(report, stopped)
    return Website(names, report, stopped)


# The agent

def code(answer, kind=''):
    """What is inside the longest code block, one of this kind if there is any, or everything if there is no block."""
    blocks = re.findall(r'```([\w-]*)[^\n]*\n(.*?)(?:```|\Z)', answer, re.S)
    blocks = [b for b in blocks if b[0].lower() == kind] or blocks
    return max((text for _, text in blocks), key=len) if blocks else answer


class Builder:
    """Builds one page. The chooser picks each request: the whole page, one part, the look, or that it is enough."""

    def __init__(self, parts, look, write, chooser=None, report=lambda line: None, stopped=lambda: False):
        self.parts, self.look, self.write = parts, look or 'your choice, fitting the subject', write
        self.chooser, self.report, self.stopped = chooser or learned(write.name), report, stopped
        self.names = list(parts)
        self.title = parts[self.names[0]][0][0]
        self.links = {t for lines in parts.values() for line in lines for p in line if (t := target(p))}
        self.made = {}                                                  # part or STYLE -> what the AI wrote
        self.wrong = {n: ['It is not written yet.'] for n in (*self.names, STYLE)}
        self.simple = set()                                             # looks that are Finch's own in the AI's colours
        self.tries, self.calls, self.tokens, self.last = Counter(), 0, 0, 'none'

    def options(self):
        """Every request that makes sense now. Empty when nothing is wrong any more."""
        bad = [n for n, w in self.wrong.items() if w]
        found = [n for n in bad if self.tries[n] < MOST_TRIES] + ([COLOURS] if self.wrong[STYLE] and self.tries[COLOURS] < MOST_TRIES else [])
        if not found or self.calls >= MOST_CALLS:
            return []
        return ([WHOLE] if len(bad) > 1 and self.tries[WHOLE] < 2 else []) + found + ([ENOUGH] if self.calls else [])

    def clues(self, option):
        kind = {WHOLE: 'all', ENOUGH: 'finish', STYLE: 'style', COLOURS: 'colours'}.get(option, 'text')
        bad = [w for w in self.wrong.values() if w]
        state = 'new' if option in self.wrong and option not in self.made else min(4, len(self.wrong.get(option, bad)))
        both = f'{kind} try={self.tries[option]} wrong={state}'
        return [kind, f'{kind} try={self.tries[option]}', f'{kind} wrong={state}', both,
                f'{kind} left={min(5, len(bad))}', f'{kind} last={self.last}', f'{self.write.name} {both}']

    def html(self):
        """The best version of every part so far, plain where the AI has written nothing yet."""
        return {n: self.made.get(n) or plain(n, self.parts[n], n == self.names[0]) for n in self.names}

    def _facts(self, name):
        return '\n'.join('- ' + '\n  '.join(f'{p} (make this a link: <a href="{target(p)}">)' if target(p) else p for p in line) for line in self.parts[name])

    def request(self, option):
        if option == WHOLE:
            parts = '\n\n'.join(f'Part "{n}" has these texts:\n{self._facts(n)}' for n in self.names)
            form = '\n'.join(f'=== {n} ===\n(the HTML of this part)' for n in self.names) + f'\n=== {STYLE} ===\n(the CSS)'
            return ALL.format(title=self.title, look=self.look, parts=parts, form=form)
        if option == COLOURS:
            wrong = [w for w in self.wrong[STYLE] if self.tries[COLOURS]]
            return TASTE.format(title=self.title, look=self.look) + ('\n\nLast time this was wrong:\n' + '\n'.join(wrong[:3]) if wrong else '')
        again = AGAIN.format(last=f'```\n{self.made[option]}\n```', wrong='\n'.join('- ' + w for w in self.wrong[option][:6])) if option in self.made else ''
        if option == STYLE:
            return LOOK.format(page=body(self.names, self.html())[:3500], look=self.look) + again
        heading = 'Start with the first text in <h1>. No h2.' if option == self.names[0] else f'Start with <h2>{option}</h2>. No h1.'
        return PART.format(title=self.title, name=option, facts=self._facts(option), heading=heading) + again

    def split(self, option, answer):
        """The answer as {part or STYLE: cleaned text}. Parts that are not in it are left out."""
        if option == COLOURS:
            values = {k.lower(): '#' + (v if len(v) == 6 else ''.join(c * 2 for c in v)).lower()        # #333 is short for #333333
                      for k, v in re.findall(r'\b(paper|ink|card|main)\W*#([0-9a-f]{6}|[0-9a-f]{3})\b', answer, re.I)}
            font = re.search(r'\bfont\W+(' + '|'.join(FONTS) + ')', answer, re.I)
            if len(values) < 4:
                return {}
            css = design(**values, font=next(f for f in FONTS if f.lower() == font[1].lower()) if font else 'Segoe UI')
            self.simple.add(css)
            return {STYLE: css}
        if option != WHOLE:
            found = {option: answer}
        else:
            pieces = re.split(r'^[=#*\s]*(' + '|'.join(re.escape(n) for n in self.wrong) + r')[ \t]*[=*#:]*[ \t]*$', answer, flags=re.M)
            found = dict(zip(pieces[1::2], pieces[2::2]))
        found = {n: clean_style(code(t, 'css')) if n == STYLE else clean(code(t, 'html'), self.links) for n, t in found.items()}
        return {n: t if n == STYLE else mend(n, self.parts[n], t, n == self.names[0]) for n, t in found.items() if t}

    def take(self, new):
        """Keep each new piece unless it has more problems than the one before. Returns whether anything got better."""
        before = sum(map(len, self.wrong.values()))
        for n in self.names:
            if n in new:
                wrong = text_problems(n, self.parts[n], new[n], n == self.names[0])
                if n not in self.made or len(wrong) <= len(self.wrong[n]):
                    self.made[n], self.wrong[n] = new[n], wrong
        if STYLE in new or STYLE in self.made:          # the look can also change because the parts did
            tries = {css: look_problems(page(self.names, self.html(), css, self.title)) for css in (new.get(STYLE), self.made.get(STYLE)) if css}
            self.made[STYLE] = min(tries, key=lambda css: len(tries[css]))
            self.wrong[STYLE] = tries[self.made[STYLE]]
        return sum(map(len, self.wrong.values())) < before

    def ask(self, option):
        """Send one request to the AI and use what comes back. Returns the tokens it took."""
        answer, tokens = self.write(self.request(option))
        self.last = 'better' if self.take(self.split(option, answer)) else 'same'
        return tokens

    def work(self, rng=None):
        """Ask until nothing is wrong or it is not worth more requests. With rng it tries things, to learn. Returns the trail."""
        trail = []
        while options := self.options():
            if self.stopped():
                raise Stop('You pressed Stop.')
            found = [self.clues(o) for o in options]
            chances = self.chooser.chances(found)
            picked = rng.choices(range(len(options)), chances)[0] if rng else max(range(len(options)), key=chances.__getitem__)
            bad = sum(1 for w in self.wrong.values() if w)
            trail.append((['', f'left={bad}', f'left={bad} calls={self.calls}'], found, chances, picked))
            option = options[picked]
            if option == ENOUGH:
                break
            self.report('Asking for ' + {WHOLE: 'the whole page', STYLE: 'the look', COLOURS: 'colours and a font'}.get(option, f'the part "{option}"') + '...')
            self.tokens += self.ask(option)
            self.calls += 1
            self.tries[option] += 1
            self.report(f'  {sum(not w for w in self.wrong.values())} of {len(self.wrong)} pieces are right.')
        return trail

    def score(self):
        """How much of the page the AI got right, less what it cost. This is the reward. A look all its own is worth a little more, or less from an AI with no eye for it."""
        special = not self.wrong[STYLE] and self.made[STYLE] not in self.simple
        return (.1 if getattr(self.write, 'designer', True) else -.1) * special + 2 * sum(not w for w in self.wrong.values()) / len(self.wrong) - 1 - self.tokens / 20000 - self.calls * .02

    def finished(self):
        """The final page: the AI's good pieces, and plain ones in place of the rest. Returns (page, pieces made plain, the AI's own words)."""
        rest = [n for n, w in self.wrong.items() if w]
        html = {n: plain(n, self.parts[n], n == self.names[0]) if n in rest else self.made[n] for n in self.names}
        css = PLAIN if STYLE in rest else self.made[STYLE]
        if css != PLAIN and rest and look_problems(page(self.names, html, css, self.title)):
            css, rest = PLAIN, rest + [STYLE]
        own = [t for n in self.names for t in added(n, self.parts[n], html[n])]
        return page(self.names, html, css, self.title), rest, own


def learned(writer):
    """What was learned from practice with this AI. With one it never practised with: the whole page at once, then repairs."""
    source = LEARNED if LEARNED.exists() else HERE / 'builder.json'
    worth = json.loads(source.read_text(encoding='utf-8')) if source.exists() else {}
    return Chooser(worth[writer]) if writer in worth else Rule(True)


# Practice

FIRST = 'Asha Bikram Maya Suman Nisha Kiran Leela Arjun Sofia Daniel Mei Omar Clara Jonas Priya Tomas'.split()
LAST = 'Rai Gurung Tamang Karki Lopez Meyer Chen Haddad Novak Silva Okafor Larsen'.split()
WORK = {'web designer': ('HTML', 'CSS', 'Figma', 'Accessibility', 'WordPress'), 'photographer': ('Portraits', 'Weddings', 'Lightroom', 'Drone photos'),
        'Python developer': ('Python', 'Django', 'SQL', 'Git', 'Linux'), 'teacher': ('Mathematics', 'Science', 'Lesson planning', 'First aid'),
        'carpenter': ('Kitchens', 'Doors', 'Repairs', 'Furniture'), 'translator': ('Nepali', 'English', 'Hindi', 'Subtitles')}
THINGS = {'Rice Shop': 'A website for a local rice shop', 'Trail Map': 'A map of quiet walking paths', 'Bird Diary': 'An app to note the birds you see',
          'Old Town': 'Photos of an old market street', 'Bus Times': 'Shows when the next bus comes', 'Story Box': 'Short stories read aloud',
          'Seed Swap': 'Neighbours share seeds here', 'Night Sky': 'Names the stars above you'}
FOOD = {'Dal bhat': 'Rs 250', 'Veg momo': 'Rs 180', 'Milk tea': 'Rs 40', 'Black coffee': 'Rs 90', 'Thukpa': 'Rs 220', 'Apple pie': 'Rs 160'}
LOOKS = ('dark blue and calm', 'warm and friendly', 'black and white with one strong colour', 'green and natural', 'bright and playful', '')
PRACTISED, KEPT_BACK = ('portfolio', 'short portfolio', 'cafe'), ('event', 'shop')


def made_up(kind, rng):
    """Details for a page about somebody who does not exist."""
    name, trade, town = f'{rng.choice(FIRST)} {rng.choice(LAST)}', rng.choice(list(WORK)), rng.choice(('Pokhara', 'Lalitpur', 'Dharan', 'Porto', 'Graz'))
    welcome, mail = [[name], [f'A {trade} in {town}']], [[f'{name.split()[0].lower()}@example.com']]
    projects = [[t, THINGS[t], f'https://example.com/{t.split()[0].lower()}'][:rng.choice((2, 3, 3))] for t in rng.sample(list(THINGS), rng.randint(2, 4))]
    parts = {
        'portfolio': {'Welcome': welcome, 'About': [[f'I am a {trade} and I like clear, careful work.'], ['I work with small teams.']][:rng.randint(1, 2)],
                      'Skills': [[s] for s in rng.sample(WORK[trade], 4)], 'Projects': projects, 'Contact': mail},
        'short portfolio': {'Welcome': welcome, 'Projects': projects, 'Contact': mail},
        'cafe': {'Welcome': [[f'Cafe {name.split()[1]}'], [f'Simple food in {town}']], 'Menu': [[f, FOOD[f]] for f in rng.sample(list(FOOD), 4)],
                 'Opening hours': [['Sunday to Friday, 7:00 to 19:00'], ['Closed on Saturday']], 'Find us': [[f'Lake Road, {town}'], *mail]},
        'event': {'Welcome': [[f'{town} Book Fair'], ['12 to 14 March']], 'Programme': [['Friday', 'Stories for children, 10:00'],
                  ['Saturday', 'Meet the writers, 14:00'], ['Sunday', 'Book swap, 11:00']], 'Place': [[f'City Hall, {town}'], ['Free entry']], 'Contact': mail},
        'shop': {'Welcome': [[f'{name.split()[1]} Repairs'], [f'We mend things in {town}']],
                 'What we mend': [[x] for x in rng.sample(('Phones', 'Radios', 'Bicycles', 'Lamps', 'Shoes', 'Clocks'), 4)],
                 'Prices': [['Small repair', 'Rs 300'], ['Large repair', 'Rs 900']], 'Contact': mail}}[kind]
    return parts, rng.choice(LOOKS)


HOW = {WHOLE: 'all', COLOURS: 'colours'}


def pieces(option, everything):
    """Which pieces of the page a request is about."""
    return list(everything) if option == WHOLE else [STYLE] if option == COLOURS else [option]


class Watched(Builder):
    """A real build that also writes down what each request brought, for Imagined."""

    def split(self, option, answer):
        self.new = super().split(option, answer)
        return self.new

    def ask(self, option):
        was = {n: 'new' if n not in self.made else min(4, len(self.wrong[n])) for n in self.wrong}
        tokens, rows, asked = super().ask(option), [], pieces(option, self.wrong)
        for n in asked:
            left = None if n not in self.new else len(look_problems(page(self.names, self.html(), self.new[n], self.title)) if n == STYLE else
                                                      text_problems(n, self.parts[n], self.new[n], n == self.names[0]))
            rows.append(dict(writer=self.write.name, how=HOW.get(option, 'one'), kind='style' if n == STYLE else 'text', was=was[n],
                             tries=self.tries[option], left=left, tokens=tokens // len(asked)))
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open('a', encoding='utf-8') as f:
            f.writelines(json.dumps(r) + '\n' for r in rows)
        return tokens


class Imagined(Builder):
    """The same decisions without an AI: what comes back is drawn from what really came back in the same situation."""

    def __init__(self, names, seen, write, chooser, rng):
        super().__init__({n: [['x']] for n in names}, '', write, chooser)
        self.seen, self.rng, self.simple = seen, rng, {COLOURS}

    def ask(self, option):
        before, tokens, how = sum(map(len, self.wrong.values())), 0, HOW.get(option, 'one')
        for n in pieces(option, self.wrong):
            kind, was = 'style' if n == STYLE else 'text', 'new' if n not in self.made else min(4, len(self.wrong[n]))
            keys = (how, kind, was, self.tries[option]), (how, kind, was), (how, kind)
            left, cost = self.rng.choice(next((self.seen[k] for k in keys if len(self.seen.get(k, ())) > 2), [(None, 400)]))
            tokens += cost
            if left is not None and (n not in self.made or left < len(self.wrong[n])):
                self.made[n], self.wrong[n] = option, ['x'] * left
        self.last = 'better' if sum(map(len, self.wrong.values())) < before else 'same'
        return tokens


def imagine(rows, write, attempts=20000, seed=0):
    """Learn from thousands of builds that are put together from the real answers written down so far."""
    seen, rng, chooser = {}, random.Random(seed), Chooser({'finish': -2.0})
    for r in rows:
        if r['writer'] == write.name:
            for key in ((r['how'], r['kind'], r['was'], r['tries']), (r['how'], r['kind'], r['was']), (r['how'], r['kind'])):
                seen.setdefault(key, []).append((r['left'], r['tokens']))
    if not seen:
        raise Stop(f'There are no real builds with {write.name} to learn from yet.')
    for n in range(attempts):
        b = Imagined([f'part {i}' for i in range(rng.randint(3, 6))], seen, write, chooser, rng)
        chooser.learn(b.work(rng), b.score(), .1 * (1 - n / attempts) + .01)
    return chooser


def learn(write):
    chooser = imagine(list(map(json.loads, LOG.read_text(encoding='utf-8').splitlines())), write)
    source = LEARNED if LEARNED.exists() else HERE / 'builder.json'
    before = json.loads(source.read_text(encoding='utf-8')) if source.exists() else {}
    now = {write.name: {k: round(v, 3) for k, v in sorted(chooser.worth.items()) if abs(v) >= .01}}
    LEARNED.parent.mkdir(parents=True, exist_ok=True)
    LEARNED.write_text(json.dumps(before | now, indent=0), encoding='utf-8')


def practise(minutes, write):
    """Real builds for made-up people, trying different requests, then learn from all of them."""
    rng, end, n = random.Random(), time() + minutes * 60, 0
    while time() < end:
        kind = rng.choice(PRACTISED)
        b = Watched(*made_up(kind, rng), write, Chooser({'finish': -3.0}))       # anything goes, so that everything gets tried
        b.work(rng)
        n += 1
        print(f'{kind}: {sum(not w for w in b.wrong.values())} of {len(b.wrong)} pieces right, {b.calls} requests, {b.tokens} tokens', flush=True)
    learn(write)
    print(f'{n} builds. Learned from everything in {LOG}')


class Rule:
    """A fixed order in place of the chooser, to compare with."""

    def __init__(self, whole, colours=False):
        self.whole, self.colours = whole, colours           # start with the whole page, never ask for a full style

    def chances(self, found):
        def rank(clue):
            if clue[0] in ('all', 'finish'):
                return 5 if self.whole and clue[1] == 'all try=0' else -1
            return 3 - int(clue[1][-1]) - 4 * (clue[0] == ('style' if self.colours else 'colours'))
        return [rank(c) for c in found]


def exam(write, each=4):
    """The same made-up pages of kinds it never practised, for the chooser and for two fixed rules."""
    for name, chooser in (('RL', learned(write.name)), ('rule: whole page, then repair', Rule(True)), ('the same rule, but colours', Rule(True, True))):
        right = pieces = calls = tokens = perfect = 0
        for kind in KEPT_BACK:
            for n in range(each):
                b = Builder(*made_up(kind, random.Random(n)), write, chooser)
                b.work()
                good = sum(not w for w in b.wrong.values())
                right, pieces, calls, tokens, perfect = right + good, pieces + len(b.wrong), calls + b.calls, tokens + b.tokens, perfect + (good == len(b.wrong))
        n = each * len(KEPT_BACK)
        print(f'{name:32} {right / pieces:4.0%} of pieces right, {perfect} of {n} pages with nothing plain, {calls / n:.1f} requests and {tokens / n:.0f} tokens a page', flush=True)


# Commands

def folder(name):
    if not re.fullmatch(r'\w[\w -]{0,40}', name):
        raise Stop('Use a short name of letters, numbers and spaces.')
    return SITES / name


def new(name):
    """The details file, made if it is not there. An existing one is never changed."""
    file = folder(name) / 'details.txt'
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(TEMPLATE, encoding='utf-8')
    return file


def make(name, write, report=print, stopped=lambda: False):
    """Build the page from its details file. Returns (the page's file, a message for the person)."""
    from finch.websites import looks                        # it needs this module too
    if isinstance(write, Website) or getattr(write, 'designer', False):      # these AIs can design, so Finch writes the page and they give it a modern look
        return looks.make(name, write, report)
    parts, look = read_details(new(name).read_text(encoding='utf-8-sig'))
    b = Builder(looks.without_photos(parts), look, write, report=report, stopped=stopped)
    b.work()
    text, rest, own = b.finished()
    file = folder(name) / 'index.html'
    if file.exists():
        file.replace(file.with_name('index before.html'))
    file.write_text(text, encoding='utf-8')
    photograph(text, file.with_name('picture.png'))
    says = f'The page is ready: {file}\nIt took {b.calls} requests to {write.name}.'
    if rest:
        says += '\nThe AI did not get these right, so Finch made them plain: ' + ', '.join('the look' if n == STYLE else n for n in rest)
    if own:
        says += '\nThe AI added these words. Please check that they are true:\n' + '\n'.join('- ' + t for t in own)
    return file, says


def wanted(task):
    """For "make my portfolio" or "build a website for a cafe in Pokhara with chatgpt": what the assistant's window needs to do it.
    Otherwise None."""
    asked = re.fullmatch(r'(?:please )?(?:make|build|create)\b[\w -]*?\b(portfolio|website|web ?page)(?: (?:for|about) (?:my |our |the |an? )?([\w ,.\'&-]{1,150}?))?'
                         r'(?: (?:with|using|by) ((?:(?:, | and |, and )?(?:chatgpt|claude|gemini))+|hugging ?face))?[\s.!]*', ' '.join(task.split()), re.I)
    if not asked or re.search(r'\b(send|e?mail|post|publish|upload|put) (it|this|them)\b', task, re.I):
        return None
    name = re.sub(r'[^\w-]+', ' ', asked[2] or asked[1]).strip().lower()[:40].strip()
    return SimpleNamespace(session=Maker, name=name, site=' and '.join(re.findall('chatgpt|claude|gemini|huggingface', (asked[3] or '').lower().replace(' face', 'face'))))


class Maker:
    """Stands in for assistant.Session in the assistant's window. It uses no apps, only Edge and an AI: the one on this PC, or the ones the person
    asked for."""
    spent = 0.0

    def __init__(self, desktop, think, ask, report=print, careful=True, stopped=lambda: False, **more):
        self.name, self.site, self.writer, self.ask, self.report, self.stopped = think.name, think.site, getattr(think, 'writer', None), ask, report, stopped

    def run(self, task):
        try:
            return self._run(task)
        except Stop as e:
            return False, str(e)

    def _run(self, task):
        file, questions = new(self.name), []
        try:
            read_details(file.read_text(encoding='utf-8-sig'))
        except Stop:                        # nothing filled in yet
            self.report('Planning the page with the AI on this PC...')
            text, questions = plan(task, Local())
            file.write_text(text, encoding='utf-8')
        text = file.read_text(encoding='utf-8-sig')
        examples = text.startswith(EXAMPLES)
        how = f'with {self.site}, so {self.site} will see these details.' if self.site else (
            f'with {self.writer.name}.' if self.writer else 'with the AI on this PC. The details stay here.')
        shown = '\n'.join(f'{name}: ' + '; '.join(' - '.join(line) for line in lines) for name, lines in read_details(text)[0].items())
        if self.ask('plan', ('These details are made-up examples. You can replace them later.\n\n' if examples else '') +
                    f'{shown}\n\nBuild this page {how}\nThen open it in a private Edge window. It is not put online.') is not True:
            return False, f'You said no, so no page was made. The plan is in {file}'
        show_code(file)
        writer = website(self.site, self.report, self.stopped) if self.site else (self.writer or Local())
        page_file, says = make(self.name, writer, self.report, self.stopped)
        show_code(page_file)
        show(page_file.as_uri())
        if examples:
            says += f'\n\nThe details are made-up examples. Do not publish them. Put your own in {file}, delete its first line, and ask me again.'
            says += ''.join(f'\n- {q}' for q in questions)
        return True, says


def main():
    command, *rest = sys.argv[1:] or ['help']

    def writer():
        sites = 'huggingface' if 'huggingface' in rest[1:] else ' and '.join(w for w in rest[1:] if w in WEBSITES)
        return GeminiKey() if 'gemini-key' in rest else website(sites) if sites else Local()
    try:
        if command == 'new' and rest:
            file = new(rest[0])
            if rest[1:] and file.read_text(encoding='utf-8-sig') == TEMPLATE:
                text, questions = plan(rest[1], Local())
                file.write_text(text, encoding='utf-8')
                print('The AI asks you:', *questions, sep='\n- ')
            if sys.platform == 'win32':
                subprocess.Popen(['notepad.exe', str(file)])
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', '-t', str(file)])
            elif shutil.which('xdg-open'):
                subprocess.Popen(['xdg-open', str(file)])
        elif command == 'make' and rest:
            file, says = make(rest[0], writer())
            print(says)
            show_code(file)
            show(file.as_uri())
        elif command == 'practise' and rest:
            practise(float(rest[0]), writer())
        elif command == 'learn':
            learn(writer())
        elif command == 'exam':
            exam(writer())
        else:
            print(__doc__)
    except Stop as e:
        sys.exit(str(e))


if __name__ == '__main__':
    from finch.websites import builder              # not this copy of it, which looks.py and browser_ai.py do not know
    builder.main()
