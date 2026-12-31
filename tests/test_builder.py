"""The website builder keeps the person's words, trusts nothing the AI writes, and always finishes. The AIs are pretended here."""
import json
import random
import runpy
import secrets
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from finch.websites import builder as b
from finch.assistant import Stop
from finch.ai.chooser import Chooser

SECRET = secrets.token_hex(8)       # a new one each time, so no fixed one is in the code

DETAILS = """# a note
[Welcome]
Asha Rai
Web designer in Pokhara
[Skills]
HTML
CSS
[Projects]
Rice Shop | A website for a shop | https://example.com/rice
Trail Map | A map of paths
[Empty]
[Contact]
asha@example.com
[Look]
dark blue
"""


class Pretend:
    """An AI that answers each request with what a function says."""
    name = 'pretend'

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def __call__(self, prompt):
        self.asked.append(prompt)
        return self.answer(prompt), 100


def good(parts):
    """An AI that writes every part and the look well."""
    names = list(parts)

    def answer(prompt):
        html = {n: b.plain(n, parts[n], n == names[0]) for n in names}
        if prompt.startswith('Choose the colours'):
            return 'paper: #101820\nink: #EEE\ncard: #1b2630\nmain: #ffd166\nfont: Verdana'
        if prompt.startswith('Write the CSS'):
            return f'Here it is:\n```css\n{b.PLAIN}\n```'
        if prompt.startswith('Write a one-page'):
            return '\n'.join(f'=== {n} ===\n```html\n{html[n]}\n```' for n in names) + f'\n=== {b.STYLE} ===\n```css\n{b.PLAIN}\n```'
        return '```html\n' + next(html[n] for n in names if f'called: {n}\n' in prompt) + '\n```'
    return Pretend(answer)


class Words(unittest.TestCase):
    def test_the_details_file(self):
        parts, look = b.read_details(DETAILS)
        self.assertEqual((list(parts), look), (['Welcome', 'Skills', 'Projects', 'Contact'], 'dark blue'))
        self.assertEqual(parts['Projects'][0], ['Rice Shop', 'A website for a shop', 'https://example.com/rice'])
        for empty in (b.TEMPLATE, '', 'no heading first'):
            with self.assertRaises(Stop):
                b.read_details(empty)

    def test_only_known_tags_and_the_persons_links_are_kept(self):
        html = b.clean('<div class="card evil" onclick="x()" style="color:red"><script>bad()</script><a href="https://evil.example">one</a>'
                       '<a href="https://example.com/rice">two</a><img src=x onerror=bad()><a href="javascript:bad()">three</a>&lt;script&gt;',
                       {'https://example.com/rice'})
        self.assertEqual(html, '<div class="card"><a>one</a><a href="https://example.com/rice">two</a><a>three</a>&lt;script&gt;</div>')

    def test_what_becomes_a_link(self):
        for fact, link in {'9800000011': 'tel:9800000011', '+977-9800000012': 'tel:+9779800000012', '01-4412345': 'tel:014412345', '(061) 465432': 'tel:061465432',
                           'Phone: 9800000011': 'tel:9800000011', '९८००००००११': 'tel:9800000011', 'a@example.com': 'mailto:a@example.com', 'https://example.com/x': 'https://example.com/x',
                           'Order now https://example.com/x': 'https://example.com/x', 'Kathmandu: +977-1-4000001 (24/7)': 'tel:+97714000001', 'Book a table: 01-5000002': 'tel:015000002',
                           '(+977) 01-5000003': 'tel:+97715000003', '977-11-400001': 'tel:+97711400001', '+977 (0)1 400 0004': 'tel:+97714000004', 'WhatsApp +977 9800 000 013': 'https://wa.me/9779800000013', 'www.example.org': 'https://www.example.org',
                           'Coffee to your door: example.com': 'https://example.com', 'वेबसाइट klib.gov.np': 'https://klib.gov.np', 'Write to a@example.com': 'mailto:a@example.com'}.items():
            self.assertEqual(b.target(fact), link, fact)
        for fact in ('2019', '2019 - 2024', '01-02-2026', '2026-12-30', '08 30 - 17 30', '1,250', '75000', '10 000 000', 'Rs. 5,249', '1234567890', 'Room 4', 'javascript:alert(1)',
                     '9800000015, 9800000014', 'Hotel: (+977) 1 400 0005, 400 0006', 'Monday 08:30 - 17:30, Sunday 09:00 - 12:00', 'Mr.Rai', 'e.g. pizza', 'lake.jpg',
                     'We tell the whole long story of our house and garden on https://example.com/x'):
            self.assertIsNone(b.target(fact), fact)

    def test_a_style_cannot_end_early_or_load_anything(self):
        css = b.clean_style('@import "x.css"; body{background:url(https://evil.example/a.png)}</style><script>bad()</script> .card > p {margin:0}')
        for bad in ('</', '<script', 'import', 'evil'):
            self.assertNotIn(bad, css)
        self.assertIn('.card > p {margin:0}', css)

    def test_missing_changed_and_invented_words_are_found(self):
        lines = [['Rice Shop', 'A website for a shop', 'https://example.com/rice']]
        right = '<h2>Projects</h2><div class="card"><h3>Rice Shop</h3><p>A website for a <strong>shop</strong></p><a href="https://example.com/rice">See it</a></div>'
        self.assertEqual(b.text_problems('Projects', lines, right), [])
        self.assertEqual(b.added('Projects', lines, right), ['See it'])
        for wrong, says in ((right.replace('Rice Shop', 'Rice Store'), 'missing or was changed'), (right.replace(' href="https://example.com/rice"', ''), 'link'),
                            (right + '<p>10 years of experience</p>', 'invented'), (right + '<p>[Your city]</p>', 'invented'),
                            (right + '<p>' + 'nice ' * 60 + '</p>', 'Too much'), (right.replace('h2', 'h1'), 'h2'),
                            (right.replace(' class="card"', ''), 'own box'), (right.replace('</h3>', '</h3> | '), 'sign |'),
                            (right + '<p>A website for a shop</p>', 'twice')):
            self.assertIn(says, ' '.join(b.text_problems('Projects', lines, wrong)))


    def test_what_needs_no_ai_is_put_right_without_it(self):
        contact = b.mend('Contact', [['asha@example.com']], '<h2>asha@example.com</h2>')
        self.assertEqual(contact, '<h2>Contact</h2><p><a href="mailto:asha@example.com">asha@example.com</a></p>')
        self.assertEqual(b.mend('Contact', [['asha@example.com']], '<h2>Contact</h2><p><a class="button">asha@example.com</a></p>'),
                         '<h2>Contact</h2><p><a class="button" href="mailto:asha@example.com">asha@example.com</a></p>')
        skills = b.mend('Skills', [['HTML'], ['CSS']], '<h3>Skills</h3><div class="cards"><div class="card"><span class="tag">HTML</span></div></div>')
        self.assertEqual(skills, '<h2>Skills</h2><div><div><span class="tag">HTML</span></div></div>')
        for name, lines in b.read_details(DETAILS)[0].items():      # what is right stays as it is
            html = b.plain(name, lines, name == 'Welcome')
            self.assertEqual(b.mend(name, lines, html, name == 'Welcome'), html)
        self.assertIn('<h1>Asha Rai</h1>', ' '.join(b.text_problems('Welcome', [['Asha Rai'], ['A designer']], '<h1>Welcome</h1><p>Asha Rai</p><p>A designer</p>', True)))


@unittest.skipUnless(b.EDGE, 'needs Microsoft Edge')
class Pages(unittest.TestCase):
    def setUp(self):
        self.parts, self.look = b.read_details(DETAILS)

    def finish(self, write, chooser=None):
        made = b.Builder(self.parts, self.look, write, chooser or Chooser({'finish': -9.0}))
        made.work()
        return made, *made.finished()

    def test_edge_finds_what_is_wrong_with_a_look(self):
        names = list(self.parts)
        html = {n: b.plain(n, self.parts[n], n == names[0]) for n in names}
        self.assertEqual(b.look_problems(b.page(names, html, b.PLAIN, 'x')), [])
        says = ' '.join(b.look_problems(b.page(names, html, '.card {width: 600px} p {color: #ccc; font-size: 11px}', 'x')))
        self.assertIn('run together', ' '.join(b.look_problems(b.page(names, html, b.PLAIN + 'nav {gap: 0}', 'x'))))
        self.assertIn('grey', ' '.join(b.look_problems(b.page(names, html, b.design('#eeeeee', '#222222', '#dddddd', '#444444'), 'x'))))
        for problem in ('sticks out', '11 pixels', 'hard to read', 'edge of the screen', 'No font', 'plain white', 'close together'):
            self.assertIn(problem, says)
        for css, crooked in (('.cards {width: 500px; margin: 0 auto} h2 {margin-left: 0}', True), ('header h1 {margin-left: 150px}', True),
                             ('header, section {text-align: center} header > *, section > * {margin-left: auto; margin-right: auto}', False)):
            self.assertEqual('do not line up' in ' '.join(b.look_problems(b.page(names, html, b.PLAIN + css, 'x'))), crooked, css)
        self.assertIn('hard to read', ' '.join(b.look_problems(b.page(names, html, b.PLAIN + 'header {background: linear-gradient(#0f5c5c, #ffffff)}', 'x'))))

    def test_a_good_ai_makes_the_whole_page(self):
        for chooser in (b.Rule(True), b.Rule(False)):
            write = good(self.parts)
            made, text, rest, own = self.finish(write, chooser)
            self.assertEqual((rest, own, made.calls), ([], [], 1 if chooser.whole else 5))
            self.assertIn('href="mailto:asha@example.com"', text)

    def test_colours_alone_make_a_look_that_can_be_read(self):
        write = good(self.parts)
        right = write.answer
        write.answer = lambda prompt: 'I cannot write CSS' if prompt.startswith('Write the CSS') else right(prompt)
        made, text, rest, _ = self.finish(write, b.Rule(False))
        self.assertEqual((rest, made.tries[b.COLOURS]), ([], 1))
        self.assertIn('--paper: #101820', text)
        self.assertIn('--on: #000000', text)            # black on the yellow
        self.assertLess(made.score(), 1)

    def test_a_hopeless_ai_still_gives_a_finished_page_with_every_word(self):
        for answer in ('Sorry, I cannot help.', '', '```html\n<h2>Hello</h2><script>bad()</script>'):
            made, text, rest, own = self.finish(Pretend(lambda prompt: answer))
            self.assertLessEqual(made.calls, b.MOST_CALLS)
            self.assertEqual((set(rest), own), ({*self.parts, b.STYLE}, []))
            for fact in ('Asha Rai', 'Rice Shop', 'https://example.com/rice', 'asha@example.com'):
                self.assertIn(fact, text)
            self.assertNotIn('<script', text)
            self.assertEqual(b.look_problems(text), [])

    def test_the_ai_hears_what_was_wrong_and_a_worse_answer_is_not_kept(self):
        write = good(self.parts)
        answers = iter(['<h2>Skills</h2><ul class="tags"><li class="tag">HTML</li><li class="tag"></li></ul>', '<h2>Skills</h2>', b.plain('Skills', self.parts['Skills'])])
        right = write.answer
        write.answer = lambda prompt: next(answers) if 'called: Skills\n' in prompt else right(prompt)
        made, _, rest, _ = self.finish(write, b.Rule(False))
        again = [p for p in write.asked if 'called: Skills\n' in p]
        self.assertEqual((rest, len(again)), ([], 3))
        for prompt in again[1:]:            # the second answer was worse, so the first is shown both times
            self.assertIn('<li class="tag">HTML</li>', prompt)
            self.assertIn('missing or was changed: CSS', prompt)

    def test_a_page_is_saved_and_the_one_before_is_kept(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(b, 'SITES', Path(folder)):
            details = b.new('mine')
            details.write_text(DETAILS, encoding='utf-8')
            self.assertEqual(b.new('mine').read_text(encoding='utf-8'), DETAILS)
            for _ in range(2):
                file, says = b.make('mine', good(self.parts), report=lambda line: None)
            self.assertEqual({f.name for f in file.parent.iterdir()}, {'details.txt', 'index.html', 'index before.html', 'picture.png'})
            for name in ('../elsewhere', 'C:\\x', ''):
                with self.assertRaises(Stop):
                    b.new(name)


class Window(unittest.TestCase):
    def test_only_requests_for_a_page_are_taken(self):
        for task, name in (('make my portfolio', 'portfolio'), ('Please build a personal portfolio website.', 'website'),
                           ('create a website for my cafe', 'cafe'), ('Build me a web page', 'web page')):
            self.assertEqual((b.wanted(task).name, b.wanted(task).site), (name, ''))
        for task, name in (('make my portfolio with ChatGPT', 'portfolio'), ('build a website for my cafe using chatgpt.', 'cafe')):
            self.assertEqual((b.wanted(task).name, b.wanted(task).site), (name, 'chatgpt'))
        for task, sites in (('build a website about Nepal landmarks with ChatGPT and Gemini', 'chatgpt and gemini'),
                            ('build a website about Nepal landmarks using gemini, claude and chatgpt', 'gemini and claude and chatgpt')):
            self.assertEqual((b.wanted(task).name, b.wanted(task).site), ('nepal landmarks', sites))
        for task in ('build a website about Nepal landmarks with Hugging Face', 'build a website about Nepal landmarks using huggingface.'):
            self.assertEqual((b.wanted(task).name, b.wanted(task).site), ('nepal landmarks', 'huggingface'))
        self.assertTrue(b.website('huggingface').short)
        self.assertFalse(b.website('chatgpt and gemini').short)
        self.assertEqual(b.wanted("make a portfolio for a photographer in Pokhara, dark & modern").name, 'photographer in pokhara dark modern')
        for task in ('build a website for my cafe and email it to sam', 'open the website', 'make the website bigger', 'make a note called "portfolio"', 'send my portfolio to sam@example.com'):
            self.assertIsNone(b.wanted(task))

    def test_the_command_line_uses_the_same_module_as_the_rest(self):
        """Otherwise there are two of every class, and AIs from other files are not recognised."""
        with patch.object(b, 'main') as main:
            runpy.run_path(b.__file__, run_name='__main__')
        main.assert_called_once_with()

    def test_it_plans_asks_for_a_yes_and_then_builds(self):
        planned = """Sure! Here it is:
[Welcome]
**Lake Cafe**
Quiet coffee by the water
[Menu]
- Milk tea | Rs 40
- Dal bhat | Rs 250
[Teas]
Green | Black | Mint | Lemon
[Contact]
call +977 9841234567 or write to real.person@gmail.com
www.lakecafe.com
[Look]
warm
? What are your opening hours?"""
        with tempfile.TemporaryDirectory() as folder, patch.object(b, 'SITES', Path(folder)), patch.object(b.subprocess, 'Popen') as start, \
                patch.object(b, 'photograph'), patch.object(b, 'look_problems', return_value=[]):
            self.assertIn('Green\nBlack\nMint\nLemon', b.plan('a cafe', Pretend(lambda prompt: planned))[0])
            asked, parts = [], b.read_details(b.plan('a cafe', Pretend(lambda prompt: planned))[0])[0]
            build = good(parts)

            def run(yes):
                with patch.object(b, 'Local', lambda: Pretend(lambda prompt: planned if prompt.startswith('A person wants') else build.answer(prompt))):
                    return b.Maker(None, b.wanted('make a website for my cafe'), lambda kind, text: asked.append(text) or yes, lambda line: None).run('x')
            self.assertFalse(run(False)[0])
            self.assertFalse((Path(folder) / 'cafe' / 'index.html').exists())
            finished, says = run(True)
            self.assertTrue(finished, says)
            self.assertIn('--inprivate', start.call_args[0][0])
            site = Path(folder) / 'cafe'
            with patch.object(b, 'CODE', Path('Code.exe')):
                start.reset_mock()
                run(False)
                start.assert_not_called()
                run(True)
            self.assertEqual([c[0][0] for c in start.call_args_list if 'Code.exe' in c[0][0]],
                             [['Code.exe', str(site), str(site / 'details.txt')], ['Code.exe', str(site), str(site / 'index.html')]])
            with patch.object(b, 'CODE', None):                 # no VS Code on this PC
                self.assertTrue(run(True)[0])
            details = b.new('cafe').read_text(encoding='utf-8')
            for private in ('real.person', '9841234567', 'lakecafe.com'):       # it could belong to somebody
                self.assertNotIn(private, details)
            for text in (*asked, says):
                self.assertIn('made-up examples', text)
            b.new('cafe').write_text(details.replace(b.EXAMPLES, ''), encoding='utf-8')     # now they are the person's own
            self.assertNotIn('made-up', run(True)[1])

    def test_a_plan_that_cannot_be_read_ends_honestly(self):
        write = Pretend(lambda prompt: 'I would love to help you with that!')
        with self.assertRaises(Stop):
            b.plan('a cafe', write)
        self.assertEqual(len(write.asked), 2)


class Learning(unittest.TestCase):
    def test_it_learns_which_requests_pay_off(self):
        """One AI only manages whole pages, the other only single parts. Practice must tell them apart."""
        for whole in (True, False):
            rows = [dict(writer='pretend', how=how, kind=kind, was=was, tries=tries, left=0 if (how == 'all') == whole else 2, tokens=200)
                    for how in ('all', 'one', 'colours') for kind in ('text', 'style') for was in ('new', 2) for tries in range(3) for _ in range(3)]
            chooser = b.imagine(rows, good({'x': [['x']]}), attempts=3000)
            made = b.Imagined(['1', '2', '3', '4'], {}, good({'x': [['x']]}), chooser, random.Random(0))
            first = max(made.options(), key=lambda o: chooser.chances([made.clues(x) for x in made.options()])[made.options().index(o)])
            self.assertEqual(first == b.WHOLE, whole)

    def test_what_was_learned_with_one_ai_is_not_used_for_another(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(b, 'LEARNED', Path(folder) / 'learned.json'):
            b.LEARNED.write_text(json.dumps({'one': {'all': 1.0}}))
            self.assertEqual(b.learned('one').worth, {'all': 1.0})
            self.assertIsInstance(b.learned('two'), b.Rule)

    def test_there_is_nothing_to_learn_without_real_builds(self):
        with self.assertRaises(Stop):
            b.imagine([], good({'x': [['x']]}))


class Websites(unittest.TestCase):
    def ask(self, name, prompts, clipboard, stopped=lambda: False):
        """Ask one or more AIs. Every look at the clipboard finds the next of these texts. Returns the answers and what was opened."""
        self.said, texts = [], iter(clipboard)
        with patch.object(b.subprocess, 'Popen') as start, patch.object(b.subprocess, 'run', side_effect=AssertionError('only the browser may be used')), patch.object(b, 'copy'), patch.object(b, 'sleep'), \
                patch.object(b, 'copies', side_effect=range(1000)), patch.object(b, 'copied', side_effect=lambda: next(texts)):
            write = b.Website(name, self.said.append, stopped)
            answers = [write(p)[0] for p in prompts]
        return answers, [c[0][0] for c in start.call_args_list]

    def test_chatgpt_gets_the_question_in_its_link_and_only_an_answer_is_taken(self):
        prompt = 'Write a page & more\n=== Welcome ===\n<h1>x</h1>'
        answer = '=== Welcome ===\n```html\n<h1>Hi</h1>\n```'
        answers, opened = self.ask('chatgpt', [prompt], [prompt, SECRET, '=== Welcome ===', '', answer])
        self.assertEqual(answers, [answer])
        self.assertEqual(opened, [[str(b.CHROME), 'https://chatgpt.com/?q=Write%20a%20page%20%26%20more%0A%3D%3D%3D%20Welcome%20%3D%3D%3D%0A%3Ch1%3Ex%3C%2Fh1%3E']])
        self.assertIn('copy button', self.said[0])

    def test_colours_and_single_parts_count_as_answers(self):
        for answer in ('paper: #101820\nink: #eeeeee', '<h2>Skills</h2>', '```css\nbody {}\n```'):
            self.assertEqual(self.ask('claude', ['the request'], [answer])[0], [answer])

    def test_stop_ends_the_waiting(self):
        with self.assertRaisesRegex(Stop, 'Stop'):
            self.ask('chatgpt', ['x'], [], stopped=lambda: True)

    def test_every_ai_is_asked_in_the_browser(self):
        answers, opened = self.ask('chatgpt and gemini', ['one', 'two', 'three'], ['<p>1</p>', '<p>2</p>', '<p>3</p>'])
        self.assertEqual(answers, ['<p>1</p>', '<p>2</p>', '<p>3</p>'])
        self.assertEqual([o[0] for o in opened], [str(b.CHROME)] * 3)                   # the person's own open browser, with their sign-ins
        with patch.object(b, 'CHROME', None):
            self.assertEqual(self.ask('chatgpt', ['one'], ['<p>1</p>'])[1], [[str(b.EDGE), '--inprivate', 'https://chatgpt.com/?q=one']])
        self.assertEqual([o[1] for o in opened], ['https://chatgpt.com/?q=one', 'https://gemini.google.com/', 'https://chatgpt.com/?q=three'])

    def test_the_key_is_needed_and_never_shown(self):
        with patch.dict(b.os.environ, {'GEMINI_API_KEY': ''}), self.assertRaises(Stop):
            b.GeminiKey()
        with patch.dict(b.os.environ, {'GEMINI_API_KEY': SECRET}):
            write = b.GeminiKey()
        error = b.urllib.error.HTTPError(f'https://x/?key={SECRET}', 429, SECRET, {}, None)
        with patch.object(b.urllib.request, 'urlopen', side_effect=error), self.assertRaises(Stop) as stop:
            write('x')
        self.assertNotIn(SECRET, str(stop.exception))


if __name__ == '__main__':
    unittest.main()
