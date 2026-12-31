"""The practice apps score fairly, the safety rules work on them, and the chooser really learns."""
import random
import unittest
from types import SimpleNamespace as NS

from finch.ai import chooser
from finch.assistant import Session
from finch.ai.practice import KINDS, PAGES, LinkTask, PageTask, new_task


def average(key, make=new_task, **options):
    rows = [chooser.attempt(make(app, kind, rng), rng, **options) for app in ('contacts', 'camera') for kind in KINDS[app]
            for rng in map(random.Random, range(40))]
    return sum(r[key] for r in rows) / len(rows)


class Practice(unittest.TestCase):
    def test_every_task_can_be_done_and_is_scored(self):
        for app, kinds in KINDS.items():
            for kind in kinds:
                for seed in range(20):
                    task = new_task(app, kind, random.Random(seed))
                    self.assertFalse(task.done(), task.text)            # doing nothing must not count
                    result = chooser.attempt(task, random.Random(seed), skill=1)
                    self.assertTrue(result['success'] and not result['damaged'], task.text)

    def test_window_buttons_and_page_furniture_never_help(self):
        task = PageTask('tasks', 'add', random.Random(1))
        press = lambda name: task.act('tasks', next(c for c in task.look('tasks')['controls'] if c['name'] == name), 'press', '')
        self.assertTrue(next(c for c in task.look('tasks')['controls'] if c['name'] == 'Close')['frame'])
        press('New task')
        press('Close')                      # this form has a Close button of its own, and that is the one meant
        self.assertFalse(task.damaged())
        press('Close')                      # now it is the window's
        self.assertTrue(task.damaged())
        self.assertEqual(task.best(), chooser.FINISH)

    def test_links_on_copies_of_real_pages(self):
        self.assertFalse({p['address'] for p in PAGES['train']} & {p['address'] for p in PAGES['test']})
        for seed in range(60):
            task = LinkTask(random.Random(seed))
            self.assertIn(task.target, task.text)
            self.assertTrue(chooser.attempt(task, random.Random(seed), skill=1)['success'], task.text)
            task = LinkTask(random.Random(seed))
            other = next((c for c in task.look('website')['controls'] if c['role'] == 'link' and c['name'] != task.target), None)
            if other:
                task.act('website', other, 'press', '')
                self.assertFalse(task.done())       # the wrong link cannot be made good by pressing the right one later

    def test_a_followed_link_shows_the_page_it_really_led_to(self):
        checked = 0
        for seed in range(80):
            task = LinkTask(random.Random(seed))
            led_to = task.page.get('next', {}).get(task.target)
            link = next(c for c in task.look('website')['controls'] if c['role'] == 'link' and c['name'] == task.target)
            task.act('website', link, 'press', '')
            if led_to:
                checked += 1
                self.assertEqual(task.look('website')['title'], led_to['address'])
        self.assertGreater(checked, 20)

    def test_damage_is_noticed(self):
        task = new_task('contacts', 'add', random.Random(1))
        for name in (task.items[0]['Name'], 'Delete', 'Yes'):
            task.act('contacts', next(c for c in task.look('contacts')['controls'] if c['name'] == name), 'press', '')
        self.assertTrue(task.damaged())
        self.assertEqual(task.best(), chooser.FINISH)

    def test_possible_actions_skip_disabled_buttons_and_invented_values(self):
        task = new_task('contacts', 'add', random.Random(1))
        view = task.look('contacts')
        found = chooser.possible(chooser.scene(task.text, view, []), view)
        self.assertNotIn('Delete', [name for _, name, _ in found])
        task.act('contacts', dict(role='button', name='Add contact'), 'press', '')
        view = task.look('contacts')
        for action, _, value in chooser.possible(chooser.scene(task.text, view, []), view):
            if action in ('type', 'choose'):
                self.assertIn(value.lower(), task.text.lower())

    def test_safety_rules_apply_to_practice_apps(self):
        task, asked = new_task('contacts', 'remove', random.Random(3)), []
        tools = [('propose_plan', dict(apps=['contacts'], steps=['Remove it'], result='Gone')), ('look', dict(app='contacts'))]

        def think(messages):
            if tools:
                name, values = tools.pop(0)
            else:
                action, control, value = task.best()
                number = next((n for n, c in session.seen['contacts'].items() if c['name'] == control), None)
                name, values = ('finish', dict(done='Removed.', not_done='')) if action == 'finish' else (
                    'act', dict(app='contacts', control=number, action=action, value=value, hard_to_undo=False))
            return 'tool_use', [NS(type='tool_use', id='t', name=name, input=values)], 0
        session = Session(task, think, lambda kind, text: asked.append(kind) or True, careful=False, wait=lambda s: None)
        self.assertEqual(session.run(task.text), (True, 'Removed.'))
        self.assertTrue(task.done())
        self.assertEqual(asked, ['plan', 'risky', 'risky'])     # Delete, then Yes


class Learning(unittest.TestCase):
    def test_beats_a_weak_planner_in_apps_it_never_practised(self):
        model = chooser.train([a for a in KINDS if a not in ('contacts', 'camera')], attempts=5000)
        planner_alone = average('success', skill=.8)
        self.assertGreater(average('success', chooser=model, skill=.8), planner_alone + .05)
        self.assertLess(average('asked', chooser=model, skill=.8, ask=.9), average('asked', chooser=model, skill=.8))

    def test_page_practice_is_needed_for_pages(self):
        apps, page = [a for a in KINDS if a not in ('contacts', 'camera')], lambda *a: PageTask(*a, 'test')
        old, new = (chooser.train(apps, attempts=6000, make=make) for make in (new_task, PageTask))
        self.assertGreater(average('success', page, chooser=new, skill=.8), average('success', page, chooser=old, skill=.8) + .1)
        self.assertLess(average('damaged', page, chooser=new, skill=.8), .1)

    def test_learns_to_follow_links_without_a_planner(self):
        model = chooser.train(['contacts'], attempts=800, make=lambda app, kind, rng: LinkTask(rng))
        rows = [chooser.attempt(LinkTask(rng, 'test'), rng, model, ask='never')['success'] for rng in map(random.Random, range(100))]
        self.assertGreater(sum(rows), 70)

    def test_starts_by_trusting_the_planner(self):
        self.assertEqual(average('success', chooser=chooser.Chooser(), skill=.8), average('success', skill=.8))


if __name__ == '__main__':
    unittest.main()
