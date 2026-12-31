"""Drives a real window that this test opens and closes itself. Skipped where pywin32 or comtypes is missing."""
import json
import re
import secrets
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
try:
    import win32gui
    from finch.apps.windows_apps import Windows, recorder
except ImportError:
    Windows = object
from finch.assistant import Session

SECRET = secrets.token_hex(8)       # a new one each time, so no fixed one is in the code
FORM = r"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object System.Windows.Forms.Form -Property @{ Text='Sample form'; Width=460; Height=420; StartPosition='CenterScreen' }
function Add($type, $props) { $c = New-Object "System.Windows.Forms.$type" -Property $props; $f.Controls.Add($c); $c }
$f.KeyPreview = $true; $f.Add_KeyDown({ if ($_.KeyCode -eq 'Return') { $status.Text = 'Status: entered ' + $f.ActiveControl.Text } })
$title = Add TextBox @{ AccessibleName='Project title'; Left=120; Top=10; Width=200 }
$null = Add TextBox @{ AccessibleName='Secret code'; Left=120; Top=40; Width=200; Text='SECRET'; UseSystemPasswordChar=$true }
$null = Add CheckBox @{ Text='Notifications'; Left=120; Top=70; Width=200 }
$null = Add RadioButton @{ Text='Landscape'; Left=120; Top=100; Width=120 }
$combo = Add ComboBox @{ AccessibleName='Language'; Left=120; Top=130; Width=200; DropDownStyle='DropDownList' }
'English','French','Nepali' | ForEach-Object { $null = $combo.Items.Add($_) }; $combo.SelectedIndex = 0
$null = Add TrackBar @{ AccessibleName='Volume'; Left=120; Top=160; Width=200; Maximum=100; Value=40 }
$notes = Add RichTextBox @{ AccessibleName='Notes'; Left=120; Top=215; Width=300; Height=60; Text='old notes' }
$status = Add Label @{ Text='Status: idle'; Left=10; Top=340; Width=400 }
$apply = Add Button @{ Text='Apply'; Left=120; Top=290; Width=90 }
$apply.Add_Click({ $status.Text = 'Status: applied ' + $title.Text + ' in ' + $combo.Text })
$clear = Add Button @{ Text='Tidy'; Left=220; Top=290; Width=90 }
$clear.Add_Click({ if ([System.Windows.Forms.MessageBox]::Show($f, 'Delete all notes permanently?', 'Please confirm', 'YesNo') -eq 'Yes') { $notes.Text = ''; $status.Text = 'Status: cleared' } })
$keep = Add Button @{ Text='Keep'; Left=20; Top=290; Width=90 }
$keep.Add_Click({ $d = New-Object System.Windows.Forms.SaveFileDialog -Property @{ FileName='suggested.txt'; InitialDirectory=$env:TEMP; OverwritePrompt=$false }
    if ($d.ShowDialog($f) -eq 'OK') { $status.Text = 'Status: kept as ' + $d.FileName } })
$null = Add Button @{ Text='Not ready'; Left=320; Top=290; Width=100; Enabled=$false }
$t = New-Object System.Windows.Forms.Timer -Property @{ Interval = 60000 }
$t.Add_Tick({ [Environment]::Exit(0) }); $t.Start()
[System.Windows.Forms.Application]::Run($f)
"""


@unittest.skipIf(Windows is object, 'Needs Windows with pywin32 and comtypes')
class RealWindow(unittest.TestCase):
    def setUp(self):
        self.form = subprocess.Popen(['powershell', '-NoProfile', '-STA', '-Command', FORM.replace('SECRET', SECRET)], creationflags=0x08000000)
        self.addCleanup(self.form.wait)
        self.addCleanup(self.form.kill)
        form = self.form.pid

        class Sample(Windows):
            """The form runs inside PowerShell, which Finch blocks, so give this one process a harmless name."""
            def _names(self, pid):
                return ['sample'] if pid == form else super()._names(pid)
        self.desktop = Sample()
        for _ in range(100):
            if 'sample' in self.desktop.apps():
                break
            time.sleep(.1)
        else:
            self.fail('The sample window did not open.')

    def values(self):
        return {c['name']: c['value'] for c in self.desktop.look('sample')['controls']}

    def test_whole_task(self):
        """A scripted Claude fills the form and is stopped at the delete question."""
        steps = [('type', 'Project title', 'Atlas'), ('switch', 'Notifications', 'on'), ('switch', 'Landscape', 'on'),
                 ('choose', 'Language', 'Nepali'), ('slide', 'Volume', '75'), ('type', 'Notes', 'old notes\nand new'),
                 ('press', 'Apply', ''), ('press', 'Tidy', ''), ('press', 'Yes', ''), ('press', 'No', '')]
        script = [('propose_plan', dict(apps=['sample'], steps=['Fill in the form'], result='Filled in')),
                  ('look', dict(app='sample'))] + steps + [('finish', dict(done='Filled in.', not_done=''))]
        sent, asked = [], []

        def think(messages):
            sent[:] = [json.dumps(messages, default=str, ensure_ascii=False)]
            entry = script.pop(0)
            if len(entry) == 3:
                action, name, value = entry
                number = re.findall(r'(\d+) \w+ \\"&?' + name + r'\\"', sent[0])
                self.assertTrue(number, f'{name} was not listed')
                entry = 'act', dict(app='sample', control=int(number[-1]), action=action, value=value, hard_to_undo=False)
            return 'tool_use', [NS(type='tool_use', id='t', name=entry[0], input=entry[1])], 0

        def ask(kind, text):
            asked.append((kind, text))
            return kind == 'plan'
        with tempfile.TemporaryDirectory() as folder:
            log = recorder(folder, self.desktop)
            finished, report = Session(self.desktop, think, ask, careful=False, log=log).run('Fill in the form')
            events = [json.loads(line) for line in (log.folder / 'steps.jsonl').read_text(encoding='utf-8').splitlines()]
            pictures = [e.get('picture') for e in events if e['event'] == 'step']
            self.assertTrue(all(p and (log.folder / p).stat().st_size > 1000 for p in pictures), events)
        self.assertFalse(finished)
        self.assertRegex(report, 'Not done, because you said no:\n- Press "&?Yes" in sample')
        self.assertEqual([k for k, _ in asked], ['plan', 'risky'])
        self.assertIn('Yes', asked[1][1])
        self.assertEqual([e['outcome'] for e in events if e['event'] == 'result'], ['worked'] * 8 + ['declined', 'worked'])
        self.assertNotIn(SECRET, sent[0] + json.dumps(events))
        now = self.values()
        self.assertEqual({k: now[k] for k in ('Project title', 'Notifications', 'Landscape', 'Language', 'Volume')},
                         {'Project title': 'Atlas', 'Notifications': 'on', 'Landscape': 'on', 'Language': 'Nepali', 'Volume': '75'})
        self.assertIn('Status: applied Atlas in Nepali', now)
        self.assertEqual(now['Notes'].split(), ['old', 'notes', 'and', 'new'])

    def test_a_name_typed_into_a_save_window_is_the_name_it_gets(self):
        def named(name, role):
            for _ in range(40):
                hits = [c for c in self.desktop.look('sample')['controls'] if c['name'].replace('&', '') == name and c['role'] == role]
                if hits:
                    return hits[0]
                time.sleep(.2)
            self.fail(f'no {name}')
        folder = tempfile.gettempdir()
        self.desktop.act('sample', named('Keep', 'button'), 'press', '')
        self.desktop.act('sample', named('File name:', 'text_field'), 'type', folder + '\\shopping.txt')
        self.desktop.act('sample', named('Save', 'button'), 'press', '')
        time.sleep(1.5)
        self.assertEqual([n for n in self.values() if n.startswith('Status')], ['Status: kept as ' + folder + '\\shopping.txt'])

    def test_enter_goes_to_the_right_field(self):
        title = {c['name']: c for c in self.desktop.look('sample')['controls']}['Project title']
        self.desktop.act('sample', title, 'type', 'Atlas')
        title = {c['name']: c for c in self.desktop.look('sample')['controls']}['Project title']
        self.desktop.act('sample', title, 'enter', '')
        time.sleep(.5)
        self.assertIn('Status: entered Atlas', self.values())

    def test_an_app_that_calls_itself_something_else_is_found_by_its_name_in_the_start_menu(self):
        """The window of Clock says its program is called Time."""
        clock = [(1, 'Clock', ['time', 'time.exe'], 'ApplicationFrameWindow')]
        plain = Windows()
        plain.installed = [('clock', 'Some.Alarms!App'), ('calculator', 'Some.Sums!App')]
        with patch.object(plain, '_windows', return_value=clock), patch('finch.apps.windows_apps._owner', return_value=7), patch('finch.apps.windows_apps._app_id', return_value='Some.Alarms!App'):
            self.assertEqual(plain._find('clock')[0], clock[0])
            with self.assertRaises(LookupError):
                plain._find('calculator')

    def test_controls_of_store_apps(self):
        """Time wheels, day buttons and lists as the Clock and Calculator apps offer them."""
        from finch.apps import windows_apps as w

        def element(kind, name, **has):
            values = {w.KIND: kind, w.NAME: name, w.ENABLED: True, **{getattr(w, k): v for k, v in has.items()}}
            return NS(GetCachedPropertyValue=values.get, GetRuntimeId=lambda: (1, 2))
        read = lambda *a, **k: {x: y for x, y in (self.desktop._read(element(*a, **k)) or {}).items() if x in ('role', 'value')}
        self.assertEqual(read(50025, 'hours', HAS_VALUE=True, VALUE='07'), dict(role='text_field', value='07'))
        self.assertEqual(read(50025, 'a panel'), {})
        self.assertEqual(read(50007, 'Sunday', HAS_TOGGLE=True, TOGGLE=1), dict(role='toggle', value='on'))
        self.assertEqual(read(50007, 'a file', HAS_TOGGLE=True, HAS_SELECT=True, SELECTED=False), dict(role='item', value=None))
        chosen = NS(GetCurrentSelection=lambda: NS(Length=1, GetElement=lambda i: NS(CurrentName='Feet')))
        with patch.object(self.desktop, '_pattern', side_effect=lambda e, name: chosen if name == 'Selection' else None):
            self.assertEqual(read(50003, 'Input unit'), dict(role='dropdown', value='Feet'))

    def test_a_pop_up_label_is_not_the_app(self):
        label, menu, clock = (3, 'Timer', ['clock'], 'Xaml_WindowedPopupClass'), (2, '', ['clock'], 'Popup'), (1, 'Clock', ['clock'], 'ApplicationFrameWindow')
        with patch.object(self.desktop, '_windows', return_value=[label, menu, clock]):
            self.assertEqual(self.desktop._find('clock'), (clock, [label, menu]))

    def test_refusals(self):
        by_name = {c['name']: c for c in self.desktop.look('sample')['controls']}
        secret = by_name['Secret code']
        self.assertTrue(secret['secret'])
        self.assertIsNone(secret['value'])
        self.assertFalse(by_name['Not ready']['enabled'])
        for c, action in ((secret, 'type'), (by_name['Not ready'], 'press'), (dict(by_name['Apply'], name='Other'), 'press'),
                          (dict(by_name['Apply'], uid=(1, 2)), 'press'), (by_name['Landscape'], 'switch')):
            with self.assertRaises(LookupError):
                self.desktop.act('sample', c, action, 'off')
        self.assertIn('Status: idle', self.values())
        with self.assertRaises(LookupError):
            self.desktop.look('no such app')

    def test_password_is_painted_over(self):
        image = self.desktop.picture('sample')
        left, top, right, bottom = win32gui.GetWindowRect(win32gui.FindWindow(None, 'Sample form'))
        self.assertEqual(image.size, (right - left, bottom - top))
        self.assertGreater(len(image.getcolors(1 << 24)), 5)
        box = next(e.CurrentBoundingRectangle for e in self.desktop.elements.values() if e.CurrentIsPassword)
        crop = image.crop((box.left - left, box.top - top, box.right - left, box.bottom - top))
        self.assertEqual(crop.getcolors(), [(crop.width * crop.height, (0, 0, 0))])

    def test_finding_installed_apps(self):
        """Matches names against the real Start menu, but never launches anything."""
        with patch('finch.apps.windows_apps.os.startfile', side_effect=RuntimeError('would open')) as start:
            with self.assertRaisesRegex(RuntimeError, 'would open'):
                self.desktop._start('Notepad')
            self.assertIn('Notepad', start.call_args[0][0])
            start.reset_mock()
            for name in ('Command Prompt', 'Registry Editor', 'no such app at all'):
                with self.assertRaises(LookupError):
                    self.desktop._start(name)
            start.assert_not_called()

    def test_a_page_too_busy_to_answer_is_waited_for(self):
        page = lambda n: dict(controls=[dict(role='text', name='Site', value='https://site.org/')] + [dict(role='link', name='x', value=None)] * n)
        answers = [TimeoutError('edge'), page(0), page(3), TimeoutError('edge'), page(9), page(9), page(9), page(9), AssertionError('kept reading')]
        with patch.object(self.desktop, 'look', side_effect=answers) as look, patch('finch.apps.windows_apps.time.sleep'):
            self.desktop._loaded('edge', 'site.org')
        self.assertEqual(look.call_count, 8)

    def test_pages_only_open_in_a_browser(self):
        with patch('finch.apps.windows_apps.subprocess.Popen') as run:
            with self.assertRaisesRegex(LookupError, 'not a web browser'):
                self.desktop.open_page('sample', 'https://example.com/')
            run.assert_not_called()

    def test_blocked_app_is_left_out_of_the_list(self):
        plain = Windows()
        self.assertTrue([w for w in plain._windows() if w[1] == 'Sample form'])
        self.assertFalse([a for a in plain.apps() if 'powershell' in a])


FIELDS = """<!doctype html><meta charset=utf-8><title>All fields</title><form onsubmit="event.preventDefault();document.querySelector('output').value='Sent '+[...new FormData(this)].map(x=>x.join('=')).join(' ')">
<p><label>Arrival <input type=date name=day></label> <label>At <input type=time name=time></label>
<p><label>Meeting <input type=datetime-local name=both></label> <label>Guests <input type=number name=guests min=1 max=9></label>
<p><label><input type=radio name=size value=s>Small</label> <label><input type=radio name=size value=l>Large</label> <label><input type=checkbox name=news checked>News</label>
<p><label>Country <select name=country><option>Nepal<option>India<option>Peru</select></label>
<p><label>Search <input role=combobox aria-expanded=false aria-autocomplete=list name=q></label> <label>City <input list=c name=city></label><datalist id=c><option>Pokhara</datalist>
<p><label>Leaving <input name=leaving onkeydown="this.typed=1" onblur="if(!this.typed)this.value=''"></label>
<p><label>Note <textarea name=note></textarea></label> <button>Book</button><p><output></output></form>"""


@unittest.skipIf(Windows is object, 'Needs Windows with pywin32 and comtypes')
class WebForm(unittest.TestCase):
    def test_half_a_form_is_not_sent(self):
        """Some pages throw away what no key was pressed for, at the moment Submit is pressed and without showing it."""
        from tools import practice_browser
        page = """<!doctype html><meta charset=utf-8><title>All fields</title><form onsubmit="event.preventDefault();if(this.day.seen!=this.day.value)this.day.value='';document.querySelector('output').value+='Sent '+this.day.value+'. '">
<label>Day <input name=day onkeyup="this.seen=this.value"></label> <button>Submit</button> <output></output></form>"""
        with practice_browser.Edge() as edge, tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'form.html'
            path.write_text(page, encoding='utf-8')
            edge._open('--window-size=1100,900', path.as_uri())
            window = practice_browser.SiteWindow(edge._wait_for(lambda title: 'All fields' in title), edge)
            time.sleep(1)
            session = Session(window, None, lambda kind, text: True, careful=False)
            session.allowed = {'edge'}
            session.look('edge')

            def do(action, name, value=''):
                session.known = dict(session.seen)
                session.act('edge', next(n for n, c in session.seen['edge'].items() if c['name'] == name and c['role'] != 'text'), action, value, False)
            do('type', 'Day', '5 March')
            do('press', 'Submit')
            said = ' '.join(c['name'] for c in window.look('edge')['controls'] if c['name'].startswith('Sent'))
        self.assertEqual(said, 'Sent 5 March.')

    def test_a_full_hour_is_really_filled_in(self):
        """Windows says 0 for a part that is still empty."""
        from tools import practice_browser
        page = """<!doctype html><meta charset=utf-8><title>All fields</title><form onsubmit="event.preventDefault();document.querySelector('output').value='Sent '+this.at.value+' '+this.kids.value">
<label>At <input name=at type=time required></label> <label>Kids <input name=kids type=number min=0 max=9 required></label> <button>Submit</button> <output></output></form>"""
        with practice_browser.Edge() as edge, tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'form.html'
            path.write_text(page, encoding='utf-8')
            edge._open('--window-size=1100,900', path.as_uri())
            window = practice_browser.SiteWindow(edge._wait_for(lambda title: 'All fields' in title), edge)
            time.sleep(1)
            session = Session(window, None, lambda kind, text: True, careful=False)
            session.allowed = {'edge'}
            session.look('edge')
            self.assertEqual({c['value'] for c in session.seen['edge'].values() if c['role'] == 'slider'}, {''})
            for action, name, value in (('slide', 'Hours At', '7'), ('slide', 'Minutes At', '0'), ('slide', 'AM/PM At (1 is AM, 2 is PM)', '2'), ('slide', 'Kids', '0'), ('press', 'Submit', '')):
                session.known = dict(session.seen)
                session.act('edge', next(n for n, c in session.seen['edge'].items() if c['name'] == name and c['role'] != 'text'), action, value, False)
            said = ' '.join(c['name'] for c in window.look('edge')['controls'] if c['name'].startswith('Sent'))
        self.assertEqual(said, 'Sent 19:00 0')

    def test_every_kind_of_field_can_be_filled_in(self):
        """The steps go through Session, so each one is also checked."""
        from tools import practice_browser
        steps = [('slide', 'Month Arrival', '1'), ('slide', 'Day Arrival', '8'), ('slide', 'Year Arrival', '2027'), ('slide', 'Hours At', '6'), ('slide', 'Minutes At', '30'),
                 ('slide', 'AM/PM At (1 is AM, 2 is PM)', '2'), ('slide', 'Guests', '4'), ('press', 'Large', ''), ('press', 'News', ''), ('choose', 'Country', 'Peru'),
                 ('type', 'Search', 'momo'), ('type', 'City', 'Bandipur'), ('type', 'Leaving', '9 Jan é'), ('type', 'Note', 'window seat'),
                 ('press', 'Book', '')]
        with practice_browser.Edge() as edge, tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'form.html'
            page.write_text(FIELDS, encoding='utf-8')
            edge._open('--window-size=1100,900', page.as_uri())
            window = practice_browser.SiteWindow(edge._wait_for(lambda title: 'All fields' in title), edge)
            time.sleep(1)
            session = Session(window, None, lambda kind, text: True, careful=False)
            session.allowed = {'edge'}
            session.look('edge')
            self.assertNotIn(('text_field', 'Arrival'), [(c['role'], c['name']) for c in session.seen['edge'].values()])       # only its parts take a date
            for action, name, value in steps:
                with self.subTest(name):
                    session.known = dict(session.seen)
                    number = [n for n, c in session.seen['edge'].items() if c['name'] == name and c['role'] != 'text']
                    self.assertTrue(number, [(c['role'], c['name']) for c in session.seen['edge'].values()])
                    session.act('edge', number[0], action, value, False)
            text = window.read('edge')
            said = ' '.join(c['name'] for c in window.look('edge')['controls'] if c['name'].startswith('Sent'))
        self.assertEqual(said, 'Sent day=2027-01-08 time=18:30 both= guests=4 size=l country=Peru q=momo city=Bandipur leaving=9 Jan é note=window seat')
        self.assertIn('Arrival', text)
        self.assertIn('Country', text)


if __name__ == '__main__':
    unittest.main()
