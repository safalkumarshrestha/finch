"""Practice pages in a real private Edge: Finch reads them correctly, sees nothing else, and leaves nothing behind."""
import random
import unittest
from pathlib import Path

try:
    import practice_browser as pb
    import chooser
    from practice import KINDS
except ImportError as e:        # needs Windows, Edge and the packages in requirements.txt
    raise unittest.SkipTest(str(e))


@unittest.skipUnless(pb.EDGE, 'Microsoft Edge is not installed')
class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.edge = pb.Edge()
        cls.edge.__enter__()
        cls.addClassCleanup(cls.edge.__exit__)
        cls.handle = cls.edge.window(0)
        cls.first = pb.Window(cls.handle).look('practice')      # the very first look at a new page
        cls.window = pb.Window(cls.handle)

    def task(self, app, kind, seed=1, words='train'):
        return pb.WebTask(self.window, self.edge.site, 0, app, kind, random.Random(seed), words)

    def test_first_look_waits_for_the_page(self):
        self.assertIn('Add contact', [c['name'] for c in self.first['controls']])

    def test_private_and_nothing_else_in_sight(self):
        self.assertIn('[InPrivate]', self.first['title'])
        self.assertEqual(self.window.apps(), ['practice'])
        with self.assertRaises(LookupError):
            self.window.look('explorer')

    def test_finch_reads_what_the_app_really_shows(self):
        def shown(view, only=None):
            return sorted((c['role'], c['name'], c['value'] or '', c['enabled'], tuple(c.get('options', ())))
                          for c in view['controls'] if c['role'] != 'text' and (only is None or c['name'] in only))
        for app, kinds in KINDS.items():
            for kind in kinds[::2]:         # the middle kind uses the same screens
                task = self.task(app, kind)
                while True:
                    truth = task.task.look(app)
                    self.assertEqual(shown(task.look(app), {c['name'] for c in truth['controls']}), shown(truth), task.text)
                    action, name, value = task.best()
                    if action == 'finish':
                        break
                    task.act(app, next(c for c in task.look(app)['controls'] if c['name'] == name and c['role'] != 'text'), action, value)
                self.assertTrue(task.done() and not task.damaged(), task.text)

    def test_closing_the_window_or_pressing_page_furniture_never_finishes_a_task(self):
        task = self.task('contacts', 'add')
        before = task.look('contacts')
        for name in ('Close', next(c['name'] for c in before['controls'] if c['role'] == 'link')):
            task.act('contacts', next(c for c in before['controls'] if c['name'] == name), 'press', '')
        self.assertTrue(task.damaged())                         # Close counts as harm, and is not really pressed
        self.assertTrue(self.window.look('practice')['controls'])
        self.assertEqual(task.best(), chooser.FINISH)

    def test_chooser_practises_on_a_page(self):
        model = chooser.Chooser()
        result = chooser.attempt(self.task('camera', 'one'), random.Random(1), model, skill=1)
        self.assertTrue(result['success'])
        chooser.attempt(self.task('camera', 'one'), random.Random(1), model, learn=.1)
        self.assertGreater(len(model.worth), 1)


@unittest.skipUnless(pb.EDGE, 'Microsoft Edge is not installed')
class Closing(unittest.TestCase):
    def test_nothing_is_left(self):
        with pb.Edge() as edge:
            edge.window(0)
            self.assertTrue(edge._processes())
        self.assertEqual(edge._processes(), [])
        self.assertFalse(Path(edge.folder).exists())


if __name__ == '__main__':
    unittest.main()
