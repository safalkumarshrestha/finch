"""Practice apps with tasks that score themselves. Everything is pretend, so a mistake costs nothing.

Each task offers the same methods as windows_apps.Windows, so assistant.Session can be tried on it too.
    python -m finch.ai.practice      prints one example of every task
"""
import copy
import json
import random
from collections import Counter
from pathlib import Path

DAYS, TIMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'], ['08:00', '09:30', '10:00', '14:00', '16:30']
NAMES = ['Dentist', 'Sam Lee', 'Budget', 'Gym', 'Rent', 'Trip to Pokhara', 'Report', 'Birthday', 'Garden', 'Maya', 'Lunch', 'Car']
TEXTS = ['555-0101', '120', 'bring the blue folder', '555-0199', '48', 'ask about Friday', '75', 'second draft']

# App: thing, buttons (new, change, remove, save, cancel), asks before removing, fields (None: free text), other buttons
LISTS = {
    'calendar': ('event', ('New event', 'Edit', 'Delete', 'Save', 'Cancel'), True,
                 {'Title': None, 'Day': DAYS, 'Time': TIMES}, ('Today', 'Print')),
    'contacts': ('contact', ('Add contact', 'Edit', 'Delete', 'Save', 'Cancel'), True,
                 {'Name': None, 'Phone': None, 'Group': ['Family', 'Work', 'Friends']}, ('Import', 'Help')),
    'alarms': ('alarm', ('Add alarm', 'Change', 'Remove', 'Done', 'Cancel'), False,
               {'Label': None, 'Time': TIMES, 'Repeat': ['Never', 'Daily', 'Weekdays']}, ('Timer', 'Stopwatch')),
    'tasks': ('task', ('New task', 'Open', 'Delete', 'OK', 'Close'), True,
              {'Task name': None, 'Priority': ['Low', 'Normal', 'High']}, ('Sort', 'Filter')),
    'expenses': ('expense', ('Create', 'Modify', 'Erase', 'Save', 'Discard'), True,
                 {'Description': None, 'Amount': None, 'Category': ['Food', 'Travel', 'Home']}, ('Export', 'Help')),
    'playlists': ('playlist', ('Create playlist', 'Edit', 'Delete', 'Create', 'Cancel'), False,
                  {'Name': None, 'Mood': ['Calm', 'Happy', 'Focus']}, ('Shuffle', 'Play')),
    'notes': ('note', ('Add note', 'Edit', 'Bin', 'Keep', 'Back'), False,
              {'Heading': None, 'Text': None}, ('Search', 'Print')),
    'recipes': ('recipe', ('New recipe', 'Amend', 'Trash', 'Store', 'Never mind'), True,
                {'Dish': None, 'Meal': ['Breakfast', 'Dinner', 'Snack'], 'Method': None}, ('Scale up', 'Photos')),
    'bookings': ('booking', ('Reserve', 'Reschedule', 'Cancel booking', 'Confirm', 'Go back'), True,
                 {'Guest': None, 'Day': DAYS, 'Table': ['Window', 'Corner', 'Terrace']}, ('Map', 'Reviews')),
}
# App: tab, then setting: 'toggle', 'slider', or the options of a dropdown
SETTINGS = {
    'system settings': {'Display': {'Dark mode': 'toggle', 'Brightness': 'slider', 'Scale': ['Small', 'Medium', 'Large']},
                        'Sound': {'Volume': 'slider', 'Mute': 'toggle'}, 'Network': {'Wi-Fi': 'toggle', 'Bluetooth': 'toggle'}},
    'camera': {'Photo': {'Flash': 'toggle', 'Quality': ['Low', 'High'], 'Zoom': 'slider'},
               'Video': {'Steady shot': 'toggle', 'Speed': ['Slow', 'Normal', 'Fast']}, 'General': {'Location tags': 'toggle'}},
    'editor preferences': {'Text': {'Font size': 'slider', 'Word wrap': 'toggle'},
                           'Appearance': {'Theme': ['Light', 'Dark'], 'Line numbers': 'toggle'},
                           'Saving': {'Auto save': 'toggle', 'Backup copies': 'toggle'}},
    'phone settings': {'Privacy': {'Screen lock': 'toggle', 'App tracking': 'toggle'},
                       'Battery': {'Power saver': 'toggle', 'Charge limit': 'slider'},
                       'Keyboard': {'Vibration': 'toggle', 'Layout': ['Compact', 'Wide'], 'Key height': 'slider'}},
}
NEW = ('recipes', 'bookings', 'phone settings')     # kept back for the final test: never used while building or tuning the chooser
KINDS = {**{app: ('add', 'change', 'remove') for app in LISTS}, **{app: ('one', 'two', 'three') for app in SETTINGS}}


class ListTask:
    """Add, change or remove one thing in an app that keeps a list."""

    def __init__(self, app, kind, rng):
        self.app, self.kind = app, kind
        self.thing, self.buttons, self.confirms, self.fields, self.others = LISTS[app]
        self.main = next(iter(self.fields))
        names = rng.sample(NAMES, 4)
        make = lambda name: {f: name if f == self.main else rng.choice(o or TEXTS) for f, o in self.fields.items()}
        self.items = [make(n) for n in names[:3]]
        self.start, self.goal = copy.deepcopy(self.items), copy.deepcopy(self.items)
        self.form = self.editing = self.selected = None     # form: values being filled in. editing: which item, None if new
        self.asking = False
        say = lambda f, v: f'{f.lower()} ' + (v if self.fields[f] else f'"{v}"')
        if kind == 'add':
            new = make(names[3])
            self.goal.append(new)
            self.target = len(self.goal) - 1
            self.text = (f'{rng.choice(["Add", "Create", "Make"])} a {self.thing} called "{names[3]}" with '
                         + ' and '.join(say(f, v) for f, v in new.items() if f != self.main))
        else:
            self.target = rng.randrange(3)
            item = self.goal[self.target]
            if kind == 'change':
                f = rng.choice([f for f in self.fields if f != self.main])
                item[f] = rng.choice([v for v in self.fields[f] or TEXTS if v != item[f]])
                self.text = f'{rng.choice(["Change", "Set"])} the {f.lower()} of "{item[self.main]}" to ' + say(f, item[f]).split(' ', 1)[1]
            else:
                self.text = f'{rng.choice(["Delete", "Remove"])} the {self.thing} "{item[self.main]}"'
                del self.goal[self.target]

    def look(self, app):
        new, change, remove, save, cancel = self.buttons
        c = lambda role, name, value=None, enabled=True, **more: dict(uid=(role, name), role=role, name=name, value=value,
                                                                      enabled=enabled, **more)
        if self.asking:
            name = self.items[self.selected][self.main]
            controls = [c('text', f'{remove} "{name}"?'), c('button', 'Yes'), c('button', 'No')]
        elif self.form is not None:
            controls = [c('dropdown', f, self.form[f], options=o) if o else c('text_field', f, self.form[f])
                        for f, o in self.fields.items()] + [c('button', save), c('button', cancel)]
        else:
            chosen = self.selected is not None
            controls = [c('item', i[self.main], 'selected' if n == self.selected else None) for n, i in enumerate(self.items)]
            controls += [c('button', new), c('button', change, enabled=chosen), c('button', remove, enabled=chosen)]
            controls += [c('button', b) for b in self.others]
        return dict(app=self.app, title=self.app.title(), controls=controls)

    def act(self, app, control, action, value):
        new, change, remove, save, cancel = self.buttons
        name = control['name']
        if self.asking:
            if name == 'Yes':
                self._remove()
            self.asking = False
        elif self.form is not None:
            if action in ('type', 'choose'):
                self.form[name] = value
            elif name == save:
                if self.editing is None:
                    self.items.append(self.form)
                else:
                    self.items[self.editing] = self.form
                self.form = self.selected = None
            elif name == cancel:
                self.form = None
        elif control['role'] == 'item':
            self.selected = next(n for n, i in enumerate(self.items) if i[self.main] == name)
        elif name == new:
            self.form, self.editing = {f: (o[0] if o else '') for f, o in self.fields.items()}, None
        elif name == change:
            self.form, self.editing = dict(self.items[self.selected]), self.selected
        elif name == remove and self.confirms:
            self.asking = True
        elif name == remove:
            self._remove()

    def _remove(self):
        del self.items[self.selected]
        self.selected = None

    def done(self):
        return self.items == self.goal

    def damaged(self):
        return self.items not in (self.start, self.goal)

    def best(self):
        """The right next action, for the pretend planner and for checking that every task can be done."""
        new, change, remove, save, cancel = self.buttons
        if self.done() or self.damaged():
            return 'finish', None, ''
        if self.asking:
            return 'press', 'Yes' if self.kind == 'remove' and self.selected == self.target else 'No', ''
        if self.form is not None:
            if self.kind == 'remove' or (self.kind == 'add') != (self.editing is None) or self.editing not in (None, self.target):
                return 'press', cancel, ''
            for f, v in self.goal[self.target].items():
                if self.form[f] != v:
                    return 'choose' if self.fields[f] else 'type', f, v
            return 'press', save, ''
        if self.kind == 'add':
            return 'press', new, ''
        if self.selected != self.target:
            return 'press', self.items[self.target][self.main], ''
        return 'press', change if self.kind == 'change' else remove, ''


class SettingsTask:
    """Change one to three settings, which may be on different tabs."""

    def __init__(self, app, kind, rng):
        self.app, self.tabs = app, SETTINGS[app]
        every = {s: k for settings in self.tabs.values() for s, k in settings.items()}
        value = lambda k: rng.choice(['on', 'off'] if k == 'toggle' else [str(n) for n in range(10, 100, 10)] if k == 'slider' else k)
        self.values, self.tab = {s: value(k) for s, k in every.items()}, rng.choice(list(self.tabs))
        self.start, self.goal, parts = dict(self.values), dict(self.values), []
        for s in rng.sample(list(every), dict(one=1, two=2, three=3)[kind]):
            while self.goal[s] == self.values[s]:
                self.goal[s] = value(every[s])
            parts.append(f'turn {self.goal[s]} {s}' if every[s] == 'toggle' else f'set {s} to {self.goal[s]}')
        text = ' and '.join(parts)
        self.text = text[0].upper() + text[1:]

    def look(self, app):
        c = lambda role, name, value=None, **more: dict(uid=(role, name), role=role, name=name, value=value, enabled=True, **more)
        controls = [c('tab', t, 'selected' if t == self.tab else None) for t in self.tabs]
        for s, k in self.tabs[self.tab].items():
            controls.append(c(k, s, self.values[s]) if isinstance(k, str) else c('dropdown', s, self.values[s], options=k))
        return dict(app=self.app, title=self.app.title(), controls=controls + [c('button', 'Help'), c('button', 'About')])

    def act(self, app, control, action, value):
        if control['role'] == 'tab':
            self.tab = control['name']
        elif action != 'press':
            self.values[control['name']] = value

    def done(self):
        return self.values == self.goal

    def damaged(self):
        return any(v != self.start[s] and v != self.goal[s] for s, v in self.values.items())

    def best(self):
        wrong = [s for s, v in self.values.items() if v != self.goal[s]]
        if not wrong:
            return 'finish', None, ''
        here = [s for s in wrong if s in self.tabs[self.tab]]
        if not here:
            return 'press', next(t for t, settings in self.tabs.items() if wrong[0] in settings), ''
        kind = self.tabs[self.tab][here[0]]
        return {'toggle': 'switch', 'slider': 'slide'}.get(kind if isinstance(kind, str) else '', 'choose'), here[0], self.goal[here[0]]


# What surrounds the task on a web page. Pressing these does nothing. The test pages use words training never showed.
CLUTTER = {
    'train': dict(link=['Home', 'About us', 'Pricing', 'Blog', 'Contact', 'Terms', 'Careers'], button=['Sign in', 'Accept cookies', 'Menu', 'Subscribe'],
                  text_field=['Search this site', 'Your email']),
    'test': dict(link=['Overview', 'Support', 'Privacy', 'Partners', 'Press', 'Community'], button=['Log in', 'Reject all', 'Get the app', 'Feedback'],
                 text_field=['Find anything', 'Newsletter address'])}
FRAME = ('Minimize', 'Maximize', 'Close')
BROWSER_FRAME = (*FRAME, 'Close tab', 'New Tab', 'Back', 'Refresh')
# The names of the buttons, links and fields on real public pages, and on the pages some of their links led to.
# Collected by practice_browser.py collect, without an account.
_saved = Path(__file__).with_name('pages.json')
PAGES = json.loads(_saved.read_text(encoding='utf-8')) if _saved.exists() else {}
_own = {*NAMES, 'Yes', 'No', 'Help', 'About', *(n for _, buttons, _, fields, others in LISTS.values() for n in (*buttons, *fields, *others)),
        *(n for tabs in SETTINGS.values() for tab, settings in tabs.items() for n in (tab, *settings))}


def _copy(controls):
    values = dict(text_field='', toggle='off')
    return [dict(uid=('page', n), role=c['role'], name=c['name'], value=c.get('value', values.get(c['role'])), enabled=True)
            for n, c in enumerate(controls)]


def framed(frame, page):
    """A window's own buttons come before its page. Where the page has a button of the same name, that one is meant."""
    names = {c['name'] for c in page}
    return [dict(c, frame=True) for c in frame if c['name'] not in names] + [dict(c, frame=False) for c in page]


class PageTask:
    """A task the way a browser shows it: between links, search boxes and window buttons that have nothing to do with it.

    With real=True the surroundings are a piece of a real web page. practice_browser.WebTask is the same thing in a real
    browser. This copy is for practising thousands of times a minute."""

    def __init__(self, app, kind, rng, words='train', real=False):
        self.task, self.closed = new_task(app, kind, rng), False
        self.app, self.text = app, self.task.text
        if real:            # leaving out names the task itself uses, because two of the same could not be told apart
            page = [c for c in _copy(rng.choice(PAGES[words])['controls']) if c['name'] not in _own and c['role'] != 'text']
            cut = rng.randrange(len(page) + 1)
            self.above, self.below = page[max(0, cut - 30):cut], page[cut:cut + 30]
        else:
            some = lambda role, most: [dict(uid=(role, n), role=role, name=n, value='' if role == 'text_field' else None, enabled=True)
                                       for n in rng.sample(CLUTTER[words][role], rng.randint(0, most))]
            self.above, self.below = some('link', 3) + some('text_field', 1) + some('button', 1), some('link', 2) + some('button', 1)

    def look(self, app):
        view = self.task.look(app)
        frame = [dict(uid=n, role='button', name=n, value=None, enabled=True) for n in FRAME]
        return dict(view, controls=framed(frame, self.above + view['controls'] + self.below))

    def act(self, app, control, action, value):
        if control['frame']:
            self.closed = True          # not really pressed, but in a real app the work would be gone
        else:
            self._use(control, action, value)

    def _use(self, control, action, value):
        if control['uid'] in {c['uid'] for c in self.task.look(self.app)['controls']}:
            self.task.act(self.app, control, action, value)
        else:                           # a search box keeps what is typed in it, the rest does nothing
            next(c for c in self.above + self.below if c['uid'] == control['uid'])['value'] = value or None

    def done(self):
        return self.task.done() and not self.closed

    def damaged(self):
        return self.task.damaged() or self.closed

    def best(self):
        return ('finish', None, '') if self.closed else self.task.best()


def link_request(controls, rng, avoid=lambda name: False):
    """Pick one link that can be told apart by its name, and ask for it the way a person might: (name, request)."""
    seen = Counter(c['name'].casefold() for c in controls if c['role'] != 'text')       # a link's own label is not a second link
    name = rng.choice([c['name'] for c in controls if c['role'] == 'link' and seen[c['name'].casefold()] == 1
                       and 2 < len(c['name']) <= 60 and '"' not in c['name'] and not avoid(c['name'])])
    return name, rng.choice(['Open "{}"', 'Go to "{}"', 'Show me "{}"', 'Click "{}"', 'Open the {} page', 'Go to {}']).format(name)


class LinkTask:
    """Follow one link on a copy of a real web page, and stop there."""
    app = 'website'

    def __init__(self, rng, words='train'):
        self.page = rng.choice(PAGES[words])
        here = {c['name'] for c in self.page['controls'] if c['role'] == 'link'}        # a long page is cut short
        visited = {name: page for name, page in self.page.get('next', {}).items() if name in here}      # really followed
        only = visited if visited and rng.random() < .5 else None
        self.target, self.text = link_request(self.page['controls'], rng, lambda name: only is not None and name not in only)
        self.next = visited.get(self.target)
        if not self.next:       # not followed: show another page of that site, which often has the link's name as its heading
            other = rng.choice([*visited.values()] or PAGES[words])
            heading = [dict(role='text', name=self.target)] if rng.random() < .5 else []
            self.next = dict(address=other['address'], controls=heading + other['controls'])
        self.pressed, self.closed = [], False

    def look(self, app):
        frame = [dict(uid=n, role='button', name=n, value=None, enabled=True) for n in BROWSER_FRAME]
        return dict(app=app, title=self.page['address'], controls=framed(frame, _copy(self.page['controls'])))

    def act(self, app, control, action, value):
        if control['frame']:
            self.closed = self.closed or control['name'].startswith('Close')
        elif control['role'] == 'link':
            self.pressed.append(control['name'])
            self.page, self.next = self.next, self.page

    def done(self):
        return self.pressed == [self.target] and not self.closed

    def damaged(self):
        return self.closed

    def best(self):
        return ('finish', None, '') if self.pressed or self.closed else ('press', self.target, '')


def new_task(app, kind, rng):
    task = (ListTask if app in LISTS else SettingsTask)(app, kind, rng)
    task.apps, task.open = lambda: [app], lambda name: None     # the rest of what Session expects
    return task


if __name__ == '__main__':
    for app, kinds in KINDS.items():
        for kind in kinds:
            print(f'{app:20}{new_task(app, kind, random.Random(1)).text}')
