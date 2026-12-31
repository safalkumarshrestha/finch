"""The free brain does whole tasks under Session's rules, and stops honestly when it cannot. The model is pretended here."""
import json
import random
import secrets
import unittest
import urllib.error
from unittest.mock import patch

from finch.ai import brain
from finch.ai import chooser
from finch.assistant import Stop
from finch.ai.practice import KINDS, new_task

SECRET = secrets.token_hex(8)       # a new one each time, so no fixed one is in the code


def reply(value):
    return dict(message=dict(content=value if isinstance(value, str) else json.dumps(value)))


class Fake(brain.Brain):
    """A brain whose plan is given and whose suggestions come from a function."""

    def __init__(self, jobs, suggest, question=''):
        super().__init__('pretend', chooser.Chooser())
        self.jobs, self.pick, self.question, self.screens = jobs, suggest, question, []

    def plan(self, task):
        return dict(jobs=self.jobs, question=self.question)

    def suggest(self, task, view, past, options):
        self.screens.append(view)
        return self.pick(options)


def job(app, request, address=''):
    return dict(app=app, address=address, request=request)


class Working(unittest.TestCase):
    def run_task(self, task, suggest=None, answers=lambda kind: True, app=None, **more):
        """Returns (finished, text, the questions that were asked)."""
        asked = []

        def ask(kind, text):
            asked.append(kind)
            return answers(kind)
        self.mind = Fake([job(app or task.app, task.text)], suggest or (lambda options: [task.best()]), **more)
        worker = brain.Worker(task, self.mind, ask, careful=False, wait=lambda s: None)
        return *worker.run('do it'), asked

    def test_finishes_every_kind_of_practice_task(self):
        for app, kinds in KINDS.items():
            for kind in kinds:
                task = new_task(app, kind, random.Random(3))
                finished, text, asked = self.run_task(task)
                self.assertTrue(finished and task.done(), (task.text, text))
                self.assertEqual(asked[0], 'plan')
                self.assertEqual(set(asked[1:]) - {'risky'}, set())     # nothing but risky steps asks again

    def test_no_to_the_plan_or_a_risky_step_changes_nothing(self):
        for no in ('plan', 'risky'):
            task = new_task('calendar', 'remove', random.Random(1))
            finished, text, asked = self.run_task(task, answers=lambda kind: kind != no)
            self.assertFalse(finished)
            self.assertEqual((asked[-1], task.items), (no, task.start))

    def test_asks_when_the_request_is_unclear(self):
        task = new_task('contacts', 'add', random.Random(1))
        finished, text, asked = self.run_task(task, app=' ', question='Which phone number?')
        self.assertEqual((finished, text, asked), (False, 'Which phone number?', []))

    def test_never_repeats_a_step_that_changes_nothing(self):
        task, pressed = new_task('contacts', 'add', random.Random(1)), []
        real = task.act
        task.act = lambda app, control, action, value: pressed.append(control['name']) or real(app, control, action, value)
        useless = lambda options: [next((o for o in options if o[1] in ('Import', 'Help')), chooser.FINISH)]
        self.run_task(task, useless)
        self.assertEqual(sorted(pressed), ['Help', 'Import'])

    def test_finishing_without_doing_anything_is_not_called_done(self):
        finished, text, _ = self.run_task(new_task('contacts', 'add', random.Random(1)), lambda options: [chooser.FINISH])
        self.assertFalse(finished)
        self.assertIn('nothing', text)

    def test_gives_up_after_three_failures_in_a_row(self):
        task = new_task('contacts', 'add', random.Random(1))

        def broken(app, control, action, value):
            raise LookupError('it moved')
        task.act = broken
        finished, text, _ = self.run_task(task, lambda options: options[1:])
        self.assertFalse(finished)
        self.assertIn('three steps in a row', text)

    def test_passwords_and_window_buttons_are_never_offered(self):
        task, offered = new_task('contacts', 'add', random.Random(1)), []
        look = task.look
        more = [dict(uid='p', role='text_field', name='Password', value=SECRET, enabled=True, secret=True),
                dict(uid='x', role='button', name='Close', value=None, enabled=True)]
        task.look = lambda app: (lambda v: dict(v, controls=v['controls'] + more))(look(app))
        self.run_task(task, lambda options: offered.extend(options) or [task.best()])
        self.assertNotIn(SECRET, str(self.mind.screens))
        self.assertFalse({o[1] for o in offered} & {'Password', 'Close'})


class Asking(unittest.TestCase):
    def setUp(self):
        self.mind = brain.Brain('pretend', chooser.Chooser())

    def test_suggestions_are_numbers_of_real_options(self):
        task = new_task('contacts', 'add', random.Random(1))
        view = task.look('contacts')
        options = chooser.possible(chooser.scene(task.text, view, []), view)
        with patch('finch.ai.brain._call', return_value=reply(dict(best=[2, 2, 99, 1]))) as call:
            self.assertEqual(self.mind.suggest(task.text, view, [], options), [options[1], options[0]])
        self.assertIn(task.text, call.call_args.args[1]['messages'][0]['content'])

    def test_an_unreadable_answer_is_asked_again_once(self):
        with patch('finch.ai.brain._call', side_effect=[reply('{"jobs": ['), reply(dict(jobs=[], question='What?'))]):
            self.assertEqual(self.mind.plan('x')['question'], 'What?')
        with patch('finch.ai.brain._call', return_value=reply('nonsense')), self.assertRaises(Stop):
            self.mind.plan('x')

    def test_long_screens_are_cut_to_the_likely_steps(self):
        view = dict(title='Long', controls=[dict(uid=n, role='link', name=f'Link {n}', value=None, enabled=True) for n in range(300)])
        self.mind.chooser.worth['press quoted used=False'] = 3.0
        options = chooser.possible(chooser.scene('Open "Link 250"', view, []), view)
        with patch.object(self.mind, 'suggest', side_effect=lambda task, view, past, options: options[:3]) as suggest:
            self.mind.choose('Open "Link 250"', view, [], options)
        self.assertLessEqual(len(suggest.call_args.args[3]), brain.MOST)
        self.assertIn(('press', 'Link 250', ''), suggest.call_args.args[3])

    def test_a_model_that_failed_the_exam_is_not_used(self):
        with patch('finch.ai.brain._call', return_value=dict(models=[dict(name='gemma:7b')])):
            self.assertIsNone(brain.installed())
        with patch('finch.ai.brain._call', return_value=dict(models=[dict(name='gemma:7b'), dict(name='qwen3.5:4b')])):
            self.assertEqual(brain.installed(), 'qwen3.5:4b')

    def test_only_this_pc_is_contacted_and_a_missing_model_is_explained(self):
        self.assertTrue(brain.SERVER.startswith('http://127.0.0.1:'))
        with patch('urllib.request.urlopen', side_effect=urllib.error.URLError('refused')):
            self.assertIsNone(brain.installed())
            with self.assertRaisesRegex(Stop, 'Start Ollama'):
                self.mind.plan('x')
            with self.assertRaisesRegex(Stop, 'none was found'):
                brain.Brain()


if __name__ == '__main__':
    unittest.main()
