"""The assistant's window with a pretend Claude, a pretend microphone and pretend apps."""
import importlib.util
import random
import secrets
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from finch import assistant_window
from finch.ai import brain
from finch.ai import chooser
from finch.ai import providers
from finch.assistant_window import App
from finch.ai.practice import new_task
from tests.test_assistant import FINISH, Desktop, act, control, look, plan


class Window(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('Needs a screen')
        self.desktop = Desktop(app=[control('a', 'button', 'Send'), control('b', 'toggle', 'Grid', 'off')])
        self.replies = [plan('app'), look('app'), act('app', 1), FINISH]
        self.logged = []
        self.app = App(self.root, lambda task: (self.desktop, lambda messages: self.replies.pop(0)),
                       lambda status, stopped: 'turn on the grid', lambda desktop: self.logged.append)
        self.addCleanup(self.app.close)

    def until(self, ready):
        end = time.time() + 8
        while not ready():
            self.assertLess(time.time(), end, self.app.history.get('1.0', 'end') + self.app.status['text'])
            self.root.update()
            time.sleep(.01)

    def asked(self):
        self.until(lambda: self.app.answer)
        return self.app.panel['text'], self.app.question.get('1.0', 'end')

    def begin(self, text='do it'):
        self.app.write(self.app.task, text)
        self.app.start_button.invoke()

    def report(self):
        self.until(lambda: not self.app.busy)
        return self.app.history.get('1.0', 'end')

    def test_voice_fills_the_box_and_waits_for_start(self):
        self.app.speak_button.invoke()
        self.until(lambda: not self.app.busy)
        self.assertEqual(self.app.task.get('1.0', 'end').strip(), 'turn on the grid')
        self.assertEqual(len(self.replies), 4)          # nothing was sent to Claude

    def test_approve_a_plan_and_a_risky_step(self):
        self.begin()
        heading, text = self.asked()
        self.assertEqual((heading, self.app.yes['text']), ('Is this plan right?', 'Start'))
        self.assertIn('Do it', text)
        self.app.yes.invoke()
        heading, text = self.asked()
        self.assertIn('Send', text)
        self.assertEqual(self.desktop.done, [])
        self.app.yes.invoke()
        self.assertIn('All done.', self.report())
        self.assertEqual(self.desktop.done, [('press', 'Send', '')])
        self.assertEqual(self.logged, [])               # saving is off unless it is ticked

    def test_the_plan_is_not_shown_as_a_cost(self):
        for on_plan, words in ((False, 'Cost: $0.001'), (True, 'Used your Claude plan')):
            def think(messages):
                return FINISH
            think.plan = on_plan
            self.app.connect = lambda task: (self.desktop, think)
            self.begin()
            report = self.report()
            self.assertIn(words, report)
            self.assertEqual('$' in report, not on_plan)

    def test_stop_while_waiting_does_nothing(self):
        self.begin()
        self.asked()
        self.app.yes.invoke()
        self.asked()
        self.app.stop_button.invoke()
        self.assertIn('You pressed Stop.', self.report())
        self.assertEqual(self.desktop.done, [])

    def test_errors_are_shown(self):
        def broken(task):
            raise RuntimeError('no windows here')
        self.app.connect = broken
        self.begin()
        self.assertIn('no windows here', self.report())

    def test_the_free_model_does_whole_tasks(self):
        task = new_task('contacts', 'add', random.Random(1))
        mind = brain.Brain('pretend', chooser.Chooser())
        mind.plan = lambda text: dict(jobs=[dict(app='contacts', address='', request=task.text)], question='')
        mind.suggest = lambda text, view, past, options: [task.best()]
        self.app.connect = lambda text: (task, mind)
        self.app.careful.set(False)
        self.begin()
        self.asked()
        self.app.yes.invoke()
        self.assertIn('Steps done:', self.report())
        self.assertTrue(task.done())

    @unittest.skipUnless(importlib.util.find_spec('comtypes'), 'Needs the Windows parts')
    def test_claude_is_used_only_with_a_sign_in(self):
        for key, plan, on, used in ((True, True, True, 'claude'), (False, True, True, 'plan'), (False, True, False, 'free'), (False, False, True, 'free')):
            with patch('finch.ai.providers.load_config', return_value=providers.default_config()), \
                    patch.object(assistant_window, 'OWN_PLAN', SimpleNamespace(exists=lambda: on)), \
                    patch('finch.assistant.signed_in', return_value=key), patch('finch.assistant.claude', return_value='claude'), \
                    patch('finch.assistant.plan_signed_in', return_value=plan), patch('finch.assistant.claude_plan', return_value='plan'), \
                    patch('finch.ai.brain.Brain', return_value='free'), patch('finch.apps.windows_apps.Windows'):
                self.assertEqual(assistant_window.connect('tidy my notes')[1], used)

    def test_saving_steps_when_ticked(self):
        self.app.save.set(True)
        self.begin()
        self.asked()
        self.app.no.invoke()
        self.assertIn('You cancelled the plan.', self.report())
        self.assertEqual([e['event'] for e in self.logged], ['start', 'end'])

    def test_risky_step_and_escape_shortcut(self):
        self.begin()
        self.asked()
        self.assertEqual(self.app.panel['style'], 'Card.TLabelframe')
        self.app.yes.invoke()
        self.asked()
        self.assertEqual(self.app.panel['style'], 'Warn.TLabelframe')
        self.app.halt()
        self.assertIn('You pressed Stop.', self.report())

    def test_shared_build_never_uses_personal_claude_plan(self):
        with patch('finch.ai.providers.load_config', return_value=providers.default_config()), \
                patch.object(assistant_window, 'SHARED', True), patch.object(assistant_window, 'OWN_PLAN', SimpleNamespace(exists=lambda: True)), \
                patch('finch.assistant.signed_in', return_value=False), \
                patch('finch.assistant.plan_signed_in', return_value=True), \
                patch('finch.assistant.claude_plan', return_value='plan') as plan_fn, \
                patch('finch.ai.brain.Brain', return_value='free'), \
                patch('finch.apps.windows_apps.Windows'):
            self.assertEqual(assistant_window.connect('tidy my notes')[1], 'free')
            plan_fn.assert_not_called()

    def test_connections_dialog_selects_tests_and_saves_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg_path = Path(folder) / 'providers.json'
            with patch.object(providers, 'CONFIG', cfg_path), \
                    patch.object(providers, 'test_connection', return_value=(True, 'Connected · 2 models listed.', ['gpt-4.1', 'gpt-4o'])):
                dlg = assistant_window.ConnectionsDialog(self.root, self.app.on_provider_saved)
                dlg._select('openai')
                dlg._v_key.set(secrets.token_hex(8))
                dlg._run_test()
                self.until(lambda: 'Connected' in dlg._test_status['text'])
                dlg._save_btn.invoke()
                self.assertEqual(self.app.ai_button['text'], 'AI: ChatGPT · gpt-4.1')
                self.assertEqual(providers.load_config(cfg_path)['active'], 'openai')

    def test_browser_desktop_fallback_for_non_windows(self):
        d = assistant_window._BrowserDesktop()
        self.assertTrue(d.can_open('edge'))
        self.assertFalse(d.can_open('notepad'))
        d.open('edge')
        with self.assertRaises(assistant_window.assistant.Stop):
            d.open('notepad')
        with patch('webbrowser.open', return_value=True) as open_url:
            self.assertTrue(d.open_page('edge', 'https://example.com'))
            open_url.assert_called_once_with('https://example.com')


if __name__ == '__main__':
    unittest.main()
