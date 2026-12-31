"""The free brain: a language model on this PC plans, the chooser (RL) decides every step with it, Session checks each one.

1. The model turns a request in any words into exact jobs: an app or web page, and an instruction with its values in "quotes".
2. The person approves that plan once. Risky steps still ask by themselves, as every rule in assistant.Session still holds.
3. For each step the model ranks the possible ones and the chooser has the last word.

The chooser never acts without the model. Everything stays on this PC: Ollama answers on 127.0.0.1 and nothing is saved.

ponytail: each job works in one app with values known from the start, so nothing can be copied from one app into the next yet.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from finch.ai import chooser as rl
from finch.assistant import ROLES, Refused, Session, Stop

SERVER = 'http://127.0.0.1:11434/api/'
# The first one that is installed is used. gemma:7b is left out on purpose: with it, half the practice tasks did damage.
MODELS = ('qwen3.5:9b', 'qwen3.5:4b')
MOST = 40               # steps the model is shown at once
MAX_STEPS = 25          # for one job
WINDOW_BUTTONS = {'minimize', 'maximize', 'restore', 'close', 'close tab', 'system'}
SAY = {'press': 'press "{0}"', 'type': 'type "{1}" into "{0}"', 'switch': 'turn {1} "{0}"', 'slide': 'set "{0}" to {1}',
       'choose': 'choose "{1}" in "{0}"', 'finish': 'finish: everything asked for is already done and saved'}

PLAN = """Turn a person's request into exact jobs for a program that operates Windows apps.

Each job has:
- app: the plain name of one Windows app, such as notepad, calculator, settings or edge. For websites use edge.
- address: the full web address if the job is on a website, otherwise empty.
- request: one short instruction. Start with a verb. Put every name and every text to type in "double quotes", next to the word for its field. Write texts out in full, ready to use.

Example request: put dentist in my calendar for friday 3pm
Example job: app calendar, address empty, request: Add an event called "Dentist" with day Friday and time 15:00

Example request: mail sam@example.com that I am late
Example job: app edge, address https://mail.google.com/, request: Send an email with to "sam@example.com" and subject "Running late" and message "Hi Sam, I am running late. Sorry!"

Use as few jobs as possible, and only what was asked. If something needed is missing or unclear, give no jobs and ask for it in question.

Request: """

STEP = """You operate a Windows app for a person, one step at a time.

Task: {task}

Done so far:
{done}

On screen now, in "{title}":
{screen}

Possible next steps:
{options}

Which step comes next? Give the numbers of the best three, best first. Never do more than the task asks. Save when a form is filled in. Finish only when the task is complete and saved."""


def _object(**properties):
    return dict(type='object', properties=properties, required=list(properties))


def _call(path, body=None, wait=120):
    data = json.dumps(body).encode() if body else None
    try:
        with urllib.request.urlopen(urllib.request.Request(SERVER + path, data, {'Content-Type': 'application/json'}), timeout=wait) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as e:
        raise Stop(f'The model on this PC returned an error: {e.read().decode(errors="replace")[:200]}') from e
    except OSError as e:
        raise Stop('The model on this PC does not answer. Start Ollama and try again.') from e


def installed():
    """The best model on this PC that may operate real apps, or None."""
    try:
        have = {m['name'] for m in _call('tags', wait=5)['models']}
    except Stop:
        return None
    return next((m for m in MODELS if m in have), None)


class Brain:
    def __init__(self, model=None, chooser=None):
        self.model = model or installed()
        if not self.model:
            raise Stop('This needs a language model that is good enough, and none was found on this PC. In Ollama, install one of: ' + ', '.join(MODELS))
        saved = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'chooser.json'
        self.chooser = chooser or rl.Chooser(json.loads(saved.read_text(encoding='utf-8')))

    def _ask(self, prompt, schema, length):
        """One answer in exactly the given shape. A reply that was cut off is tried once more, then the task ends."""
        body = dict(model=self.model, messages=[dict(role='user', content=prompt)], format=schema, stream=False, keep_alive='5m',
                    options=dict(temperature=0, num_ctx=4096, num_predict=length))
        if self.model.startswith('qwen'):
            body['think'] = False
        for _ in range(2):
            try:
                return json.loads(_call('chat', body)['message']['content'])
            except ValueError:
                body['options'].update(temperature=.3, num_predict=length * 2)
        raise Stop('The model on this PC gave an answer that could not be read.')

    def plan(self, task):
        text = dict(type='string')
        jobs = dict(type='array', maxItems=6, items=_object(app=text, address=text, request=text))
        return self._ask(PLAN + task, _object(jobs=jobs, question=text), 700)

    def suggest(self, task, view, past, options):
        """The model's best three of the possible steps, in order."""
        say = lambda o: SAY[o[0]].format(o[1], o[2])
        screen = [f'- {c["role"]} "{c["name"][:80]}"' + (f' = {str(c["value"])[:200]}' if c.get('value') not in (None, '') else '')
                  for c in view['controls'] if c['role'] == 'text' or c.get('value') not in (None, '') or len(view['controls']) <= MOST]
        prompt = STEP.format(task=task, title=view['title'], done='\n'.join('- ' + say(o) for o in past) or '- nothing yet',
                             screen='\n'.join(screen[:MOST * 2]), options='\n'.join(f'{i}. {say(o)}' for i, o in enumerate(options, 1)))
        number = dict(type='integer', enum=list(range(1, len(options) + 1)))
        best = self._ask(prompt, _object(best=dict(type='array', items=number, minItems=1, maxItems=3)), 40)['best']
        return [options[i - 1] for i in dict.fromkeys(best) if 0 < i <= len(options)] or options[:1]

    def choose(self, task, view, past, options):
        """The model and the chooser together pick one step."""
        s = rl.scene(task, view, past)
        likely = self.chooser.chances([rl.clues(s, o) for o in options])
        order = sorted(range(len(options)), key=lambda i: -likely[i])
        kept = [options[i] for i in sorted(order[:MOST])]
        ranked = self.suggest(task, view, past, kept)
        chances = self.chooser.chances(rl.advised(s, options, ranked))
        return options[max(range(len(options)), key=chances.__getitem__)]


class Worker(Session):
    """A Session whose steps come from a Brain instead of from tool calls. All of Session's rules apply unchanged."""

    def _loop(self, messages):
        plan = self.think.plan(messages[0]['content'])
        jobs = [j for j in plan['jobs'] if j['app'].strip() and j['request'].strip()]
        if not jobs:
            return False, plan['question'].strip() or 'I could not work out what to do. Please say it another way.'
        lines = [(f'Open {j["address"]} in {j["app"]}. ' if j['address'] else f'In {j["app"]}: ') + j['request'] for j in jobs]
        try:
            self.propose_plan(list(dict.fromkeys(j['app'] for j in jobs)), lines, 'Each step above is done.')
            for job in jobs:
                self._open(job)
                self._work(job['app'], job['request'])
        except Refused as e:
            return False, f'I stopped: {e}'
        steps = [what for what, ok in self.record if ok is not False]
        if not steps:
            return False, 'I found nothing that needed doing. Please check whether it was already done.'
        return True, 'Steps done:\n' + '\n'.join('- ' + s for s in steps)

    def _open(self, job):
        if job['address']:
            self.open_app(job['app'])
            self.open_page(job['app'], job['address'])
            return
        try:
            self._view(self._app(job['app']))
        except Refused:
            self.open_app(job['app'])

    def _work(self, app, task):
        """Take steps in one app until the model and the chooser agree that the job is finished."""
        name, past, tried = self._app(app), [], rl.Tried()
        for _ in range(MAX_STEPS):
            if self.stopped():
                raise Stop('You pressed Stop.')
            view, controls = self._view(name)
            self.seen[name] = controls
            self.known = dict(self.seen)
            view = dict(view, controls=list(controls.values()))         # without password fields
            options = [o for o in tried.fresh(view, rl.possible(rl.scene(task, view, past), view))
                       if (o[0] != 'press' or o[1].lower() not in WINDOW_BUTTONS or o[1].lower() in task.lower())]
            option = self.think.choose(task, view, past, options)
            if option == rl.FINISH:
                return
            tried.took(option)
            action, target, value = option
            number = next(n for n, c in controls.items() if c['name'] == target and c['role'] in ROLES[action] and c.get('enabled', True))
            try:
                self.act(app, number, action, value, False)
            except Refused as e:
                if self.declined:
                    raise
                self.failures += 1
                if self.failures > 2:
                    raise Refused(f'three steps in a row did not work. The last problem: {e}') from e
                continue
            past.append(option)
        raise Refused(f'"{task}" was not finished after {MAX_STEPS} steps.')


Brain.session = Worker
