"""Practice pages in a real private Edge: Finch reads them correctly, sees nothing else, and leaves nothing behind."""
import random
import time
import unittest
from pathlib import Path

try:
    from tools import practice_browser as pb
    from finch.ai import chooser
    from finch.ai.practice import KINDS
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

    def test_a_busy_pc_reports_later_than_it_shows(self):
        task = self.task('contacts', 'add')
        told = task.task.act
        def late(app, control, action, value):
            time.sleep(.6 * (action != 'press'))
            return told(app, control, action, value)
        task.task.act = late
        for _ in range(2):              # open the form, then fill in the first field
            action, name, value = task.best()
            task.act('contacts', next(c for c in task.look('contacts')['controls'] if c['name'] == name and c['role'] != 'text'), action, value)
        self.assertNotEqual(action, 'press')
        self.assertIn((name, value), [(c['name'], c['value']) for c in task.task.look('contacts')['controls']])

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

    def test_find_and_scroll_reach_the_rest_of_a_long_page(self):
        task, links = self.task('camera', 'one'), [dict(role='link', name=f'Chapter {n}', enabled=True) for n in range(400)]
        self.edge.site.slots['0'] = task.task, [], links, 999
        task._settle(lambda view: '0.999 ' in view['title'], lambda: 5)
        listed = lambda: [c['name'] for c in self.window.look('practice')['controls'] if c['role'] == 'link']
        self.assertNotIn('Chapter 377', listed())
        hits = self.window.find('practice', 'chapter 37')
        self.assertEqual(hits[0], ('link', 'Chapter 37'))       # the exact name first, then the others
        self.assertEqual(len(hits), 11)
        self.assertEqual(self.window.find('practice', 'Chapter 377'), [('link', 'Chapter 377')])
        self.assertIn('Chapter 377', listed())
        self.assertEqual(self.window.find('practice', 'zebra'), [])
        while self.window.scroll('practice', 'up'):
            pass
        self.assertIn('Chapter 0', listed())
        self.assertTrue(self.window.scroll('practice', 'down'))
        self.assertNotIn('Chapter 0', listed())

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


class RealSites(unittest.TestCase):
    """Practice on real websites may follow plain links and do nothing else. No website is opened here."""
    LINKS = {'Guide': 'https://site.org/guide', 'Home': 'https://site.org/', 'Subscribe': 'https://site.org/join', 'Setup.exe': 'https://site.org/a',
             'Manual': 'https://site.org/manual.pdf', 'Write to us': 'mailto:a@site.org', 'Run': 'javascript:alert(1)', 'Top': 'https://site.org/x#top'}

    def test_a_copy_keeps_what_practice_needs_and_nothing_private(self):
        control = lambda role, name, value=None: dict(role=role, name=name, value=value)
        kept = pb._keep([control('link', 'News'), control('text', 'NEWS'), control('text', 'A long story'), control('text', 'Opened'),
                         control('link', 'write@site.org'), control('button', 'Call +1 (555) 010-9999'), control('link', 'Your IP is 10.0.0.1'),
                         control('tab', 'Today', 'selected'), control('text_field', 'Search', 'what someone typed')], ['Opened'])
        self.assertEqual(kept, [dict(role='link', name='News'), dict(role='text', name='NEWS'), dict(role='text', name='Opened'),
                                dict(role='tab', name='Today', value='selected'), dict(role='text_field', name='Search')])

    def test_only_plain_harmless_links_are_followed(self):
        links, pressed = self.LINKS, []

        class Page:
            elements = {name: name for name in links}
            at = 'https://site.org/'

            def open_page(self, app, address):
                pass

            def page(self):
                extra = [dict(uid='b', role='button', name='Go', value=None, enabled=True), dict(uid='t', role='text_field', name='Search', value='', enabled=True)]
                return [dict(uid=n, role='link', name=n, value=None, enabled=True) for n in links] + extra, self.at

            def _pattern(self, name, kind):
                return type('Value', (), dict(CurrentValue=links[name]))

            def act(self, app, control, action, value):
                pressed.append(control['name'])
                self.at = links[control['name']]

            def _loaded(self, app, site):
                pass
        for seed in range(8):
            page = Page()
            task = pb.SiteTask(page, page.at, random.Random(seed))
            self.assertEqual(task.target, 'Guide')
            for c in task.look('website')['controls']:
                if c['name'] not in ('Guide', 'Close', 'Close tab'):
                    task.act('website', c, 'type' if c['role'] == 'text_field' else 'press', 'x')
            self.assertEqual((pressed, task.done()), ([], False))
            task.act('website', next(c for c in task.look('website')['controls'] if c['name'] == 'Guide'), 'press', '')
            self.assertEqual((pressed.pop(), task.done(), task.best()), ('Guide', True, chooser.FINISH))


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
