"""Practice and exams in private Edge windows, so the chooser learns what Finch really sees on web pages.

Edge gets its own empty profile in a temporary folder, so it has none of your accounts, history or tabs, and Finch is only
shown the windows started here. They are closed and the profile deleted at the end.

    python -m tools.practice_browser          practise on copies of web pages, then sit an exam on websites it never saw. About 8 minutes.
    python -m tools.practice_browser exam     only the exam, with the saved chooser.json
    python -m tools.practice_browser collect  visit the public pages in sites.txt again and save what they show, about 15 minutes

ponytail: a real page needs a second or more for each step, so practice happens on copies (practice.PageTask and LinkTask)
and the real browser is for collecting them and for the exam. A copy remembers which page a link really led to.
"""
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import comtypes
import psutil
import win32gui

from finch.ai import chooser
from finch.assistant import RISKY
from finch.ai.practice import BROWSER_FRAME, KINDS, NEW, PAGES, LinkTask, PageTask, framed, link_request, new_task
from finch.apps.windows_apps import Windows, _owner

EDGE = next((p for p in (Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
                         Path(r'C:\Program Files\Microsoft\Edge\Application\msedge.exe')) if p.exists()), None)

PAGE = b"""<!doctype html><meta charset=utf-8><title>Practice</title><link rel=icon href=data:,>
<style>body{font:15px system-ui;margin:12px}nav a,button{margin:3px}label{display:block;margin:6px}[role=option],[role=tab]{padding:5px;cursor:pointer}
[aria-selected=true]{background:#cde}footer{margin-top:12px;color:#555}</style><nav></nav><main></main><footer></footer>
<script>
const here=location.pathname, $=s=>document.querySelector(s);
const send=(c,action,value)=>fetch(here+'act',{method:'POST',body:JSON.stringify({role:c.role,name:c.name,action,value:String(value)})}).then(draw);
function make(c,live){
  const el=(tag,more)=>Object.assign(document.createElement(tag),more), go=(a,v)=>live&&send(c,a,v);
  if(c.role=='text')return el('p',{textContent:c.name});
  if(c.role=='link')return el('a',{textContent:c.name,href:'#',onclick:e=>e.preventDefault()});
  if(c.role=='button')return el('button',{textContent:c.name,disabled:!c.enabled,onclick:()=>go('press','')});
  if(c.role=='item'||c.role=='tab'){
    const e=el('div',{textContent:c.name,tabIndex:0,onclick:()=>go('press','')});
    e.setAttribute('role',c.role=='tab'?'tab':'option');e.setAttribute('aria-selected',c.value=='selected');return e}
  const label=el('label',{textContent:c.name+' '});let e;
  if(c.role=='dropdown'){e=el('select',{onchange:()=>go('choose',e.value)});c.options.forEach(o=>e.append(el('option',{textContent:o})));e.value=c.value}
  else if(c.role=='toggle')e=el('input',{type:'checkbox',checked:c.value=='on',onchange:()=>go('switch',e.checked?'on':'off')});
  else if(c.role=='slider')e=el('input',{type:'range',min:0,max:100,value:c.value,onchange:()=>go('slide',e.value)});
  else e=el('input',{value:c.value||'',oninput:()=>go('type',e.value)});
  label.append(e);return label}
let last='';
async function draw(){
  const v=await(await fetch(here+'view')).json(), now=JSON.stringify(v);
  if(now==last)return;last=now;document.title=v.title;
  for(const [place,list] of [['nav',v.above],['footer',v.below]])$(place).replaceChildren(...list.map(c=>make(c,false)));
  const main=$('main');main.replaceChildren();
  for(const [kind,role] of [['item','listbox'],['tab','tablist']]){
    const some=v.controls.filter(c=>c.role==kind);
    if(some.length){const box=document.createElement('div');box.setAttribute('role',role);box.append(...some.map(c=>make(c,true)));main.append(box)}}
  main.append(...v.controls.filter(c=>c.role!='item'&&c.role!='tab').map(c=>make(c,true)))}
draw();setInterval(draw,150);
</script>"""


class Site:
    """Serves one page for each window. A page shows whatever task is in its slot."""

    def __init__(self):
        self.slots = slots = {}         # slot -> (task, clutter above, clutter below, how many tasks it has shown)

        class Handler(BaseHTTPRequestHandler):
            def reply(self, body, kind='application/json'):
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                _, slot, what = self.path.split('/', 2)
                if what != 'view':
                    return self.reply(PAGE, 'text/html')
                task, above, below, shown = slots[slot]
                view = task.look(task.app)
                self.reply(json.dumps(dict(title=f'{view["title"]} {slot}.{shown}', controls=view['controls'], above=above, below=below)).encode())

            def do_POST(self):
                sent = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                task = slots[self.path.split('/')[1]][0]
                if any((c['role'], c['name']) == (sent['role'], sent['name']) for c in task.look(task.app)['controls']):
                    task.act(task.app, sent, sent['action'], sent['value'])
                self.reply(b'{}')

            def log_message(self, *args):
                pass
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = f'http://127.0.0.1:{self.server.server_port}/'


class Edge:
    """A private Edge with its own empty profile. Use it in a with block, so it is always closed and deleted."""

    def __enter__(self):
        self.folder, self.site, self.started = tempfile.mkdtemp(prefix='finch-practice-'), Site(), []
        return self

    def _open(self, *where):
        self.started.append(subprocess.Popen([
            str(EDGE), f'--user-data-dir={self.folder}', '--inprivate', '--no-first-run', '--no-default-browser-check', '--disable-sync',
            '--disable-extensions', '--disable-background-networking', '--disable-features=CalculateNativeWinOcclusion',
            '--disable-renderer-backgrounding', *where]))

    def _wait_for(self, wanted):
        windows = Windows()
        for _ in range(100):
            time.sleep(.2)
            mine = {p.pid for p in self._processes()}
            for h, title, *_ in windows._windows():
                if wanted(title) and _owner(h) in mine:
                    return h
        raise RuntimeError('the practice window did not open')

    def sites(self):
        """A private window for real websites, as Finch sees it."""
        self._open('--window-size=1200,900', 'about:blank')
        return SiteWindow(self._wait_for(lambda title: '[InPrivate]' in title), self)

    def window(self, slot):
        """Open one more practice window and return its handle."""
        self.site.slots[str(slot)] = new_task('contacts', 'add', random.Random(0)), [], [], 0
        self._open(f'--app={self.site.address}{slot}/', '--window-size=620,820', f'--window-position={40 + slot * 90},{30 + slot * 30}')
        return self._wait_for(lambda title: title == f'Contacts {slot}.0 - [InPrivate]')

    def _processes(self):
        """Only the programs started here: they carry this practice folder in their command line."""
        found = []
        for p in psutil.process_iter(['name']):
            try:
                if p.info['name'] == 'msedge.exe' and any(self.folder in part for part in p.cmdline()):
                    found.append(p)
            except psutil.Error:
                continue
        return found

    def __exit__(self, *error):
        self.site.server.shutdown()
        self.site.server.server_close()
        mine = self._processes()
        for p in mine:
            try:
                p.kill()
            except psutil.Error:
                pass            # it closed along with another one
        psutil.wait_procs(mine, timeout=10)
        for p in self.started:
            p.wait(10)
        shutil.rmtree(self.folder, ignore_errors=True)


class Window(Windows):
    """Finch, able to see one practice window and nothing else."""
    dropdowns = threading.RLock()       # Windows closes an open dropdown when another opens, so windows take turns

    def __init__(self, handle):
        super().__init__()
        self.handle = handle

    @contextmanager
    def _opened(self, dropdown, expand):
        with self.dropdowns, super()._opened(dropdown, expand) as options:
            yield options

    def options(self, control):
        element = self.elements[control['uid']]
        with self._opened(element, self._pattern(element, 'ExpandCollapse')) as found:
            return [o.CurrentName for o in found]

    def _windows(self):
        h = self.handle
        return [(h, win32gui.GetWindowText(h), ['practice'], win32gui.GetClassName(h))] if win32gui.IsWindow(h) else []


class SiteWindow(Window):
    """Finch in one private window on real websites. Pages open there, never in the person's own Edge."""

    def __init__(self, handle, edge):
        super().__init__(handle)
        self.edge = edge

    def _windows(self):
        return [(h, title, ['msedge', 'edge'], kind) for h, title, _, kind in super()._windows()]

    def _browse(self, front, address):
        self.edge._open(address)

    def page(self):
        """The page's own controls and its address, without the browser around it."""
        for _ in range(20):
            controls = self.look('edge')['controls']
            start = next((n for n, c in enumerate(controls) if c['role'] == 'text' and '://' in str(c['value'])), None)
            if start is not None:
                return controls[start + 1:], controls[start]['value']
            time.sleep(.3)              # between two pages there is none
        raise TimeoutError('no page')


class WebTask(PageTask):
    """A practice page seen and used only through Windows. The score still comes from the task itself."""
    options = {}        # (app, dropdown) -> its options, read once, because opening a dropdown brings its window to the front

    def __init__(self, window, site, slot, app, kind, rng, words='train'):
        super().__init__(app, kind, rng, words)
        self.window = window
        shown = site.slots[str(slot)][3] + 1
        site.slots[str(slot)] = self.task, self.above, self.below, shown
        self._settle(lambda view: view['title'].startswith(f'{app.title()} {slot}.{shown} '), lambda: 5)

    def _settle(self, ready, limit):
        """Read the page until it is ready and has stopped changing, for at most limit() seconds."""
        start, last = time.time(), None
        while True:
            view = self.window.look('practice')
            if ready(view) and last == view['controls'] or time.time() - start > limit():
                break
            last = view['controls']
            time.sleep(.02)
        page = next((n for n, c in enumerate(view['controls']) if str(c['value']).startswith('http://127.0.0.1')), 0)
        view['controls'] = framed(view['controls'][:page], view['controls'][page:])
        for c in view['controls']:
            if c['role'] == 'dropdown':
                if not self.options.get((self.app, c['name'])):
                    self.options[self.app, c['name']] = self.window.options(c)
                c['options'] = self.options[self.app, c['name']]
        self.view = view

    def look(self, app):
        return self.view

    def _use(self, control, action, value):
        plain = lambda controls: [(c['uid'], c['name'], c['value'], c['enabled']) for c in controls if not c.get('frame')]
        before, truth = plain(self.view['controls']), self.task.look(self.app)
        try:
            self.window.act('practice', control, action, value)
        except LookupError:
            pass                        # it changed or cannot be used, so nothing happened
        # Edge can be slow to show a change, and the page to report one, but most presses that change nothing should not cost a wait.
        told, seen = lambda: self.task.look(self.app) != truth, []

        def ready(view):
            if plain(view['controls'])[-len(before):] != before:
                seen.append(True)
            return seen and told()
        self._settle(ready, lambda: 4 if seen or told() else .3)


class SiteTask:
    """Follow one link on a real website, and stop there. It cannot do anything else: no buttons, no typing, no risky words,
    no downloads. The site is opened as any visitor would, without an account."""
    app = 'website'

    def __init__(self, window, address, rng):
        self.window, self.pressed, self.moved, self.closed = window, [], False, False
        window.open_page('edge', address)
        self._read()
        self.target, self.text = link_request([c for c in self.view['controls'] if not c['frame']], rng,
                                              lambda name: RISKY.search(name) or not self._address(name))

    def _read(self):
        controls, self.address = self.window.page()
        frame = [dict(uid=n, role='button', name=n, value=None, enabled=True) for n in BROWSER_FRAME]
        self.view = dict(app=self.app, title=self.address, controls=framed(frame, [c for c in controls if c['name']]))

    def _address(self, name):
        """Where a link leads, or '' for anything that is not a plain web page."""
        link = next(c for c in self.view['controls'] if c['role'] == 'link' and c['name'] == name)
        value = self.window._pattern(self.window.elements[link['uid']], 'Value')
        address = (value.CurrentValue if value else '') or ''
        if address.rstrip('/') == self.address.rstrip('/'):
            return ''
        return address if re.fullmatch(r'https?://[^\s"<>]+', address) and not re.search(
            r'\.(?!html?\b|php\b|org\b|com\b|int\b|dev\b)\w{2,4}$|#', address) else ''

    def look(self, app):
        return self.view

    def act(self, app, control, action, value):
        if control['frame']:
            self.closed = self.closed or control['name'].startswith('Close')
            return
        if control['role'] != 'link' or RISKY.search(control['name']) or not self._address(control['name']):
            return
        names = lambda: {c['name'] for c in self.view['controls']}
        before, listed = self.address, names()
        self.pressed.append(control['name'])
        self.window.act('edge', control, 'press', '')
        for n in range(16):
            time.sleep(.3)
            self._read()
            if n > 6 and names() - listed:      # some links open a menu on the same page instead of going anywhere
                self.moved = True
                return
            if self.address != before:
                self.moved = True
                self.window._loaded('edge', self.address)
                self._read()
                return

    def done(self):
        return self.pressed == [self.target] and self.moved and not self.closed

    def damaged(self):
        return self.closed

    def best(self):
        return ('finish', None, '') if self.pressed or self.closed else ('press', self.target, '')


PRIVATE = re.compile(r'@|\d+\.\d+\.\d+\.\d+|\+?\d[\d ()-]{8,}\d')      # addresses and phone numbers are not worth keeping

WALL = re.compile(r'verify (that )?you are human|checking your browser|just a moment', re.I)      # not passed, and not learned from


def _keep(controls, also=()):
    """What a copy of a page needs: names of things that can be used, and texts that repeat the name of a link."""
    named = [c for c in controls if c['name'] and len(c['name']) <= 120 and not PRIVATE.search(c['name'])]
    links = {c['name'].casefold() for c in named if c['role'] == 'link'} | {name.casefold() for name in also}
    return [dict(role=c['role'], name=c['name'], **({'value': 'selected'} if c['value'] == 'selected' else {})) for c in named
            if c['role'] in ('link', 'button', 'text_field', 'tab', 'toggle', 'item', 'menu')
            or c['role'] == 'text' and c['name'].casefold() in links][:150]


def _visit(addresses, follow=2):
    """Open each page once in one private Edge, then the pages behind a few of its plain, harmless links."""
    found = []
    with Edge() as edge:
        window = edge.sites()
        for address in addresses:
            try:
                if not win32gui.IsWindow(window.handle):
                    window = edge.sites()
                task = SiteTask(window, address, random.Random(address))
                page = dict(address=address, controls=_keep(task.view['controls'][len(BROWSER_FRAME):]), next={})
                rng, names = random.Random(address), {task.target: task._address(task.target)}
                for _ in range(20):
                    if len(names) < follow:
                        name = link_request(task.view['controls'], rng, lambda name: RISKY.search(name) or not task._address(name))[0]
                        names.setdefault(name, task._address(name))
                for name, leads_to in names.items():
                    window.open_page('edge', leads_to)
                    controls, at = window.page()
                    wall = '__cf_chl' in at or any(WALL.search(c['name']) for c in controls)
                    if at.rstrip('/') != address.rstrip('/') and len(controls) > 8 and not wall:
                        page['next'][name] = dict(address=at.split('?')[0], controls=_keep(controls, [name]))
            except (LookupError, TimeoutError, StopIteration, comtypes.COMError, win32gui.error) as e:
                print('skipped:', address, type(e).__name__, e, flush=True)
                continue
            if len(page['controls']) >= 8:
                found.append(page)
    return found


def collect():
    """Fill pages.json from sites.txt, where each line is 'train' or 'test' and an address. Saves as it goes."""
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    here = Path(chooser.__file__).parent
    lines = [line.split() for line in Path(__file__).with_name('sites.txt').read_text(encoding='utf-8').splitlines() if line.strip()]
    pages, start = dict(train=[], test=[]), time.time()
    jobs = [(kind, some[n:n + 6]) for kind in pages for some in [[a for k, a in lines if k == kind]] for n in range(0, len(some), 6)]
    with ThreadPoolExecutor(3) as pool:         # a new Edge for every six sites, because every page opens in its own tab
        for (kind, _), found in zip(jobs, pool.map(lambda job: _visit(job[1]), jobs)):
            pages[kind] += found
            print(f'{time.time() - start:.0f}s: {len(pages["train"])} + {len(pages["test"])} sites', flush=True)
            (here / 'pages.new.json').write_text(json.dumps(pages, ensure_ascii=False, indent=0), encoding='utf-8')
    (here / 'pages.new.json').replace(here / 'pages.json')


def mixed(app, kind, rng):
    """What the chooser practises on: links and forms on copies of real pages, forms on made-up pages, and bare apps."""
    kind_of_page = rng.random()
    if kind_of_page < .2:
        return LinkTask(rng)
    return PageTask(app, kind, rng, real=kind_of_page < .5) if kind_of_page < .8 else new_task(app, kind, rng)


def exam(tasks, ways, skill):
    """Sit the same exam in different ways. tasks is a list of functions that make one task from a random generator."""
    for way, (model, ask) in ways.items():
        yield way, [chooser.attempt(make(rng), rng, model, skill, ask) for n, make in enumerate(tasks) for rng in [random.Random(f'exam{n}')]]


def live(job):
    """Follow links on a few real websites in a private Edge. An attempt that the site or the browser broke off counts as None."""
    addresses, links, (model, ask), skill = job
    rows = []
    with Edge() as edge:
        window = edge.sites()
        for address in addresses:
            for n in range(links):
                rng = random.Random(f'{address}{n}')
                try:
                    if not win32gui.IsWindow(window.handle):        # closed by the site or by someone at this PC
                        window = edge.sites()
                    task = SiteTask(window, address, rng)
                    rows.append(chooser.attempt(task, rng, model, skill, ask))
                    if not rows[-1]['success']:
                        print(f'  missed: {address} {task.text} | pressed {task.pressed} | moved {task.moved}', flush=True)
                except (LookupError, TimeoutError, StopIteration, comtypes.COMError, win32gui.error) as e:
                    print('  lost:', address, type(e).__name__, e, flush=True)
                    rows.append(None)
    return rows


def show(title, results):
    print('\n' + title)
    for way, rows in results:
        sat = [r for r in rows if r]
        mean = lambda key: sum(r[key] for r in sat) / len(sat)
        print(f'{way:26}finished {mean("success"):4.0%}   planner calls {mean("asked"):.1f}   damage {mean("damaged"):5.1%}   '
              f'{len(sat)} tasks' + (f', {len(rows) - len(sat)} lost' if len(sat) < len(rows) else ''), flush=True)


def main(practise=True, links=2, skill=.65):
    """skill: how often the pretend planner is right first time. It repeats its mistakes, like a real one."""
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)   # Edge inherits this, so other work on this PC goes first
    saved, ways = Path(chooser.__file__).with_name('chooser.json'), {'planner alone': (None, 'always')}
    load = lambda: chooser.Chooser(json.loads(saved.read_text(encoding='utf-8')))
    if practise:
        if saved.exists():
            ways['planner + RL before'] = load(), 'always'
        worth = chooser.train([a for a in KINDS if a not in NEW], attempts=60000, make=mixed).worth
        # A clue it hardly learned anything about is forgotten, so that meeting it again makes the chooser ask for help.
        saved.write_text(json.dumps({c: round(w, 3) for c, w in sorted(worth.items()) if abs(w) >= .1}, indent=0), encoding='utf-8')
    ways.update({'planner + RL now': (load(), 'always'), 'RL now, alone': (load(), 'never')})
    form = lambda app, kind: lambda rng: PageTask(app, kind, rng, 'test', real=True)
    show('Forms in new apps, on copies of new websites', exam([form(a, k) for a in NEW for k in KINDS[a]] * 30, ways, skill))
    show('Links on copies of new websites', exam([lambda rng: LinkTask(rng, 'test')] * 300, ways, skill))

    sites = [page['address'] for page in PAGES['test']]
    jobs = [(way, (sites[n:n + 6], links, ways[way], skill)) for n in range(0, len(sites), 6) for way in ways]
    rows = {way: [] for way in ways}
    with ThreadPoolExecutor(3) as pool:         # three private windows at once is what this PC can take
        for (way, _), got in zip(jobs, pool.map(lambda job: live(job[1]), jobs)):
            rows[way] += got
    show('Links on the new websites themselves', rows.items())


if __name__ == '__main__':
    collect() if 'collect' in sys.argv else main(practise='exam' not in sys.argv)
