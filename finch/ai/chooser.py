"""The decision model: learns by reinforcement which action to take next.

It sees the instruction and the controls on screen, and gives every possible action a chance of being right.
It can also be given a planner's suggestions. It starts by trusting them and learns when not to.
Learning is policy gradient with a baseline (actor-critic) on simple yes/no clues, so what it knows is a
readable table of clue -> worth.

ponytail: clues are words, so it knows nothing about words it never practised. A text encoder would fix that.

    python -m finch.ai.chooser           train on eight practice apps, test on the two left out, five times over
    python -m finch.ai.chooser final     train on all ten, test on the new apps that were never used for tuning
"""
import math
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from finch.ai.practice import KINDS, NEW, new_task

MAX_STEPS = 20
FINISHED, FAILED, DAMAGED, STEP = 1.0, -1.0, -2.0, -0.03       # rewards
FINISH = ('finish', None, '')


def scene(task, view, past):
    """Everything about this moment that the clues need, worked out once per step."""
    quoted = re.findall(r'"([^"]*)"', task)
    words = re.sub(r'"[^"]*"', ' ', task).lower().split()       # the instruction without its quoted values
    flat = task.lower().replace('"', '')
    controls = view['controls']
    options = [o for c in controls for o in c.get('options', ()) if o.lower() in words]
    shown = {c['name'] if c['value'] == 'selected' else c['value'] for c in controls if c['value']}
    names = {c['name'] for c in controls}
    fields = any(c['role'] in ('text_field', 'dropdown') for c in controls)
    changes = [name.lower() for action, name, _ in past if action not in ('press', 'finish')]
    # The situation in general terms, true for any app: filling a form, how much is missing, is the named thing visible.
    stage = 'none' if not changes else 'filling' if fields else 'filled'
    now = f'fields={fields} missing={min(3, len(set(quoted + options) - shown))} stage={stage} visible={bool(names & set(quoted))}'
    return dict(quoted=quoted, words=words, flat=flat, numbers=[w for w in words if w.isdigit()], past=past, now=now, verb=words[0],
                labels=[w for c in controls if c['role'] in ('text_field', 'dropdown') for w in c['name'].lower().split()],
                parts=max(0, flat.count(' and ') + 1 - sum(name in flat for name in changes)),
                last=(past[-1][0] + ' ' + past[-1][1].lower().split(' ')[0]) if past else 'nothing')


def possible(s, view):
    """Every action that makes sense on this screen, using only values that appear in the instruction."""
    found = [FINISH]
    for c in view['controls']:
        if not c['enabled'] or c['role'] == 'text':
            continue
        if c['role'] in ('button', 'link', 'menu', 'tab', 'item'):
            if c['value'] != 'selected':
                found.append(('press', c['name'], ''))
            continue
        if c['role'] not in ('text_field', 'document', 'toggle', 'radio', 'slider', 'dropdown'):
            continue
        action, values = {'text_field': ('type', s['quoted']), 'document': ('type', s['quoted']), 'toggle': ('switch', ('on', 'off')),
                          'radio': ('switch', ('on',)), 'slider': ('slide', s['numbers']),
                          'dropdown': ('choose', [o for o in c.get('options', ()) if o.lower() in s['words']])}[c['role']]
        found += [(action, c['name'], v) for v in values if v != c['value']]
    return found


def clues(s, option, rank=None):
    """The yes/no facts about one action that its worth is learned from. Those with [brackets] depend on an app's own words."""
    action, name, value = option
    verb, now = s['verb'], s['now']
    if action == 'finish':
        found = ['finish', f'finish {now}', f'finish {verb} {now}', f'finish parts={s["parts"]}', f'finish {verb} [after {s["last"]}]']
    else:
        label = name.lower()
        words = label.split()
        match = 'quoted' if name in s['quoted'] else 'named' if label in s['flat'] else 'other'
        used = option in s['past']
        found = [action, f'{action} {match} used={used}', f'{action} {match} {now}', f'{verb} {action} {match} {now}']
        if match != 'quoted':       # an item's own name says nothing about the next task
            for w in words:
                found += [f'{action} [{w}]', f'{verb} {action} [{w}]', f'{verb} {action} [{w}] {now}']
        if value:
            before = s['flat'].split(label if action == 'switch' else value.lower(), 1)[0].split()[-2:]
            near = before[-1] if before else ''
            if action == 'switch':
                found += [f'switch {match} as asked={near == value}']
            else:                   # 'with phone "120"': the word before a value says which field it belongs in
                fits = 'here' if any(w in before for w in words) else 'elsewhere' if near in s['labels'] else 'unclear'
                found += [f'{action} fits {fits} {match}', f'{action} fits {fits} {match} parts={min(3, s["parts"])}']
    if rank is not None:
        found += [f'rank={rank}', f'{action} rank={rank}']
    return found


def advised(s, options, ranked):
    """The clues for every option, with where the planner put it. Any step can be picked, also one the planner left out."""
    return [clues(s, o, None if not ranked else ranked.index(o) if o in ranked else 'none') for o in options]


class Chooser:
    def __init__(self, worth=None):
        self.worth = {'rank=0': 5.0, 'rank=1': 2.0} if worth is None else worth    # begin by trusting the planner's first suggestion
        self.usual = {}         # how well things normally turn out from a situation, only needed while learning

    def chances(self, found):
        """Turn the clues for each option into the chance of picking it."""
        scores = [sum(self.worth.get(f, 0) for f in clue) for clue in found]
        top = max(scores)
        weights = [math.exp(s - top) for s in scores]
        total = sum(weights)
        return [w / total for w in weights]

    def sure(self, found, chances, enough):
        """Sure means a clear favourite that does not rest on words it never met in practice."""
        best = max(range(len(found)), key=chances.__getitem__)
        return chances[best] >= enough and all(f in self.worth for f in found[best])

    def learn(self, trail, reward, rate):
        """After an attempt: make each choice more likely if it turned out better than usual, less likely if worse."""
        for steps_after, (situation, found, chances, picked) in enumerate(reversed(trail)):
            result = reward + STEP * steps_after
            better = result - sum(self.usual.get(f, 0) for f in situation)
            for f in situation:
                self.usual[f] = self.usual.get(f, 0) + .1 * better / len(situation)
            for i, clue in enumerate(found):
                change = rate * better * ((i == picked) - chances[i])
                if abs(change) > 1e-5:
                    for f in clue:
                        self.worth[f] = self.worth.get(f, 0) + change


class Tried:
    """Keeps an attempt from going in circles: drops steps that changed nothing, or were taken `most` times from the same screen."""
    most = 2

    def __init__(self):
        self.count, self.now, self.last = Counter(), None, None

    def fresh(self, view, options):
        self.now = view['title'], tuple((c['role'], c['name'], str(c.get('value'))) for c in view['controls'])
        if self.last and self.last[0] == self.now:
            self.count[self.last] = self.most
        return [o for o in options if self.count[self.now, o] < self.most]

    def took(self, option):
        self.last = self.now, option
        self.count[self.last] += 1


def planner(task, options, skill, rng):
    """A pretend planner: up to four suggestions, best guess first. It is right first time as often as `skill` says, and
    needs an rng that is the same for the same screen, because a real model repeats its mistake when asked again."""
    best = task.best()
    others = [o for o in options if o != best]
    rng.shuffle(others)
    if best not in options:             # already tried too often
        return others[:4] or [best]
    if rng.random() < skill:
        return [best] + others[:3]
    picks = others[:4]
    if picks and rng.random() < .8:
        picks[rng.randrange(1, len(picks)) if len(picks) > 1 else 0] = best
    return picks or [best]


def attempt(task, rng, chooser=None, skill=.9, ask='always', learn=0., suggest=None):
    """One go at one task. ask: 'always', 'never', or how sure the chooser must be to act without the planner.
    learn is the learning rate. While learning it picks by chance, so it tries things. Otherwise it takes the best.
    suggest(text, view, past, options) is a real planner, which knows no answers. It returns its best options in order."""
    past, trail, asked, finished, tried, salt = [], [], 0, False, Tried(), rng.random()
    general = learn and rng.random() < .4       # practise without an app's own words, as if it were new
    # Help is decided once per attempt, or it learns to stall until help arrives. Seeing the suggestions without
    # their order is the step between trusting the planner and working alone: long tasks almost never succeed by luck.
    helped = rng.choice(['ranked', 'unranked', 'alone'])
    for _ in range(MAX_STEPS):
        view = task.look(task.app)
        s = scene(task.text, view, past)
        options = tried.fresh(view, possible(s, view))
        consult = helped != 'alone' if learn else ask == 'always'
        if chooser and not consult:
            found = [clues(s, o) for o in options]
            chances = chooser.chances(found)
            consult = not learn and ask != 'never' and not chooser.sure(found, chances, ask)
        if consult:
            asked += 1
            ranked = suggest(task.text, view, past, options) if suggest else planner(
                task, options, skill, random.Random(f'{salt}{tried.now}{options}'))
            if chooser is None or learn and helped == 'unranked':
                options = ranked
            found = advised(s, options, [] if learn and helped == 'unranked' else ranked)
        if chooser is None:
            picked = 0
        else:
            if general:
                found = [[f for f in clue if '[' not in f] for clue in found]
            chances = chooser.chances(found)
            picked = rng.choices(range(len(options)), chances)[0] if learn else max(range(len(options)), key=chances.__getitem__)
            if learn:
                trail.append((['', s['now'], s['verb'] + s['now'], f'parts={s["parts"]}'], found, chances, picked))
        option = options[picked]
        past.append(option)
        tried.took(option)
        if option == FINISH:
            finished = True
            break
        control = next(c for c in view['controls'] if c['name'] == option[1] and c['role'] != 'text')
        task.act(task.app, control, option[0], option[2])
    success = finished and task.done()
    if learn:
        chooser.learn(trail, FINISHED if success else DAMAGED if task.damaged() else FAILED, learn)
    return dict(success=success, steps=len(past), asked=asked, damaged=task.damaged())


def train(apps, skill=(.4, .9), attempts=25000, seed=0, make=new_task):
    """skill: how often the pretend planner is right first time, from and to. Weak planners are where the chooser earns its keep."""
    rng, chooser = random.Random(seed), Chooser()
    for n in range(attempts):
        app = rng.choice(apps)
        attempt(make(app, rng.choice(KINDS[app]), rng), rng, chooser, rng.uniform(*skill), learn=.12 * (1 - n / attempts) + .01)
    return chooser


def _fold(job):
    unseen, skill, seed = job
    chooser = train([a for a in KINDS if a not in unseen and a not in NEW], seed=seed)
    rows = []
    for name, model, ask in (('planner alone', None, 'always'), ('RL + planner every step', chooser, 'always'),
                             ('RL, asks when unsure', chooser, .9), ('RL alone', chooser, 'never')):
        for app in unseen:
            for kind in KINDS[app]:
                for n in range(60):         # the same 60 tasks for every method
                    rng = random.Random(f'{app}{kind}{n}')
                    rows.append((name, app, attempt(new_task(app, kind, rng), rng, model, skill, ask)))
    return rows


def main():
    apps = [a for a in KINDS if a not in NEW]
    final = 'final' in sys.argv         # the apps kept back until all tuning was over
    folds = [NEW] * 5 if final else [(apps[i], apps[(i + 5) % 10]) for i in range(5)]   # else every app is unseen once
    skills = [.5, .8]
    with ProcessPoolExecutor(5) as pool:
        for skill in skills:
            rows = [r for fold in pool.map(_fold, [(f, skill, n) for n, f in enumerate(folds)]) for r in fold]
            print(f'\nPlanner right first time {skill:.0%}. Apps never seen in training.')
            print(f'{"":26}{"finished":>9}{"steps":>7}{"planner calls":>15}{"damage":>8}')
            for name in dict.fromkeys(r[0] for r in rows):
                mine = [r[2] for r in rows if r[0] == name]
                mean = lambda key: sum(m[key] for m in mine) / len(mine)
                print(f'{name:26}{mean("success"):>9.0%}{mean("steps"):>7.1f}{mean("asked"):>15.1f}{mean("damaged"):>8.1%}')


if __name__ == '__main__':
    main()
