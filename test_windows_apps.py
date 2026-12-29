"""Drives a real window that this test opens and closes itself. Skipped where pywin32 or comtypes is missing."""
import json
import re
import subprocess
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
try:
    import win32gui
    from windows_apps import Windows, recorder
except ImportError:
    Windows = object
from assistant import Session

FORM = r"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object System.Windows.Forms.Form -Property @{ Text='Sample form'; Width=460; Height=420; StartPosition='CenterScreen' }
function Add($type, $props) { $c = New-Object "System.Windows.Forms.$type" -Property $props; $f.Controls.Add($c); $c }
$title = Add TextBox @{ AccessibleName='Project title'; Left=120; Top=10; Width=200 }
$null = Add TextBox @{ AccessibleName='Secret code'; Left=120; Top=40; Width=200; Text='hunter2'; UseSystemPasswordChar=$true }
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
$null = Add Button @{ Text='Not ready'; Left=320; Top=290; Width=100; Enabled=$false }
$t = New-Object System.Windows.Forms.Timer -Property @{ Interval = 60000 }
$t.Add_Tick({ [Environment]::Exit(0) }); $t.Start()
[System.Windows.Forms.Application]::Run($f)
"""


@unittest.skipIf(Windows is object, 'Needs Windows with pywin32 and comtypes')
class RealWindow(unittest.TestCase):
    def setUp(self):
        self.form = subprocess.Popen(['powershell', '-NoProfile', '-STA', '-Command', FORM], creationflags=0x08000000)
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
        self.assertNotIn('hunter2', sent[0] + json.dumps(events))
        now = self.values()
        self.assertEqual({k: now[k] for k in ('Project title', 'Notifications', 'Landscape', 'Language', 'Volume')},
                         {'Project title': 'Atlas', 'Notifications': 'on', 'Landscape': 'on', 'Language': 'Nepali', 'Volume': '75'})
        self.assertIn('Status: applied Atlas in Nepali', now)
        self.assertEqual(now['Notes'].split(), ['old', 'notes', 'and', 'new'])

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
        with patch('windows_apps.os.startfile', side_effect=RuntimeError('would open')) as start:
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
        with patch.object(self.desktop, 'look', side_effect=answers) as look, patch('windows_apps.time.sleep'):
            self.desktop._loaded('edge', 'site.org')
        self.assertEqual(look.call_count, 8)

    def test_pages_only_open_in_a_browser(self):
        with patch('windows_apps.subprocess.Popen') as run:
            with self.assertRaisesRegex(LookupError, 'not a web browser'):
                self.desktop.open_page('sample', 'https://example.com/')
            run.assert_not_called()

    def test_blocked_app_is_left_out_of_the_list(self):
        plain = Windows()
        self.assertTrue([w for w in plain._windows() if w[1] == 'Sample form'])
        self.assertFalse([a for a in plain.apps() if 'powershell' in a])


if __name__ == '__main__':
    unittest.main()
