"""The assistant's window with a pretend Claude, a pretend microphone and pretend apps."""
import importlib.util
import random
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import assistant_window
import brain
import chooser
from assistant_window import App
from practice import new_task
from test_assistant import FINISH, Desktop, act, control, look, plan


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
        for signed, used in ((True, 'claude'), (False, 'free')):
            with patch('assistant.signed_in', return_value=signed), patch('assistant.claude', return_value='claude'), \
                    patch('brain.Brain', return_value='free'), patch('windows_apps.Windows'):
                self.assertEqual(assistant_window.connect('tidy my notes')[1], used)

    def test_saving_steps_when_ticked(self):
        self.app.save.set(True)
        self.begin()
        self.asked()
        self.app.no.invoke()
        self.assertIn('You cancelled the plan.', self.report())
        self.assertEqual([e['event'] for e in self.logged], ['start', 'end'])


if __name__ == '__main__':
    unittest.main()
