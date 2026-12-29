"""The practice apps as real web pages in private Edge windows, so the chooser trains on what Finch really sees.

The pages come from this PC. Edge gets its own empty profile in a temporary folder, so it has none of your accounts,
history or tabs, and Finch is only shown the windows started here. Both are gone when practice ends.

    python practice_browser.py [minutes]    practise, then sit an exam on apps it never saw, and save chooser.json

ponytail: a page needs about a third of a second for each step, so most practice happens on fast copies of the same pages
(practice.PageTask) and the real browser is for finishing and for the exam.
"""
import itertools
import json
import random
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

import chooser
from practice import KINDS, NEW, PageTask, framed, new_task
from windows_apps import Windows, _owner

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

    def window(self, slot):
        """Open one more practice window and return its handle."""
        self.site.slots[str(slot)] = new_task('contacts', 'add', random.Random(0)), [], [], 0
        self.started.append(subprocess.Popen([str(EDGE), f'--user-data-dir={self.folder}', '--inprivate', f'--app={self.site.address}{slot}/',
                          '--window-size=620,820', f'--window-position={40 + slot * 90},{30 + slot * 30}', '--no-first-run',
                          '--no-default-browser-check', '--disable-sync', '--disable-extensions', '--disable-background-networking',
                          '--disable-features=CalculateNativeWinOcclusion', '--disable-renderer-backgrounding']))
        windows = Windows()
        for _ in range(100):
            time.sleep(.2)
            mine = {p.pid for p in self._processes()}
            for h, title, *_ in windows._windows():
                if title == f'Contacts {slot}.0 - [InPrivate]' and _owner(h) in mine:
                    return h
        raise RuntimeError('the practice window did not open')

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
        # Edge can be slow to show a change, but most presses that change nothing should not cost a wait.
        self._settle(lambda view: plain(view['controls'])[-len(before):] != before,
                     lambda: .3 if self.task.look(self.app) == truth else 4)


def mixed(app, kind, rng):
    return PageTask(app, kind, rng) if rng.random() < .7 else new_task(app, kind, rng)


def spread(handles, jobs, work):
    """Do every job, with one thread for each window. A job whose window did not answer gives None."""
    lock, results = threading.Lock(), []

    def run(slot):
        window = Window(handles[slot])
        while True:
            with lock:
                job = next(jobs, None)
            if job is None:
                return
            try:
                results.append((job, work(window, slot, job)))
            except (LookupError, TimeoutError, comtypes.COMError):
                results.append((job, None))
    with ThreadPoolExecutor(len(handles)) as pool:
        list(pool.map(run, range(len(handles))))
    return results


def main(minutes=3., windows=8, each=10, skill=.8):
    known = [a for a in KINDS if a not in NEW]
    before = chooser.train(known, skill)                        # the way it learned until now, without web pages
    fast = chooser.train(known, skill, 40000, make=mixed)
    model = chooser.Chooser(dict(fast.worth))
    model.usual = dict(fast.usual)
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)   # Edge inherits this, so other work on this PC goes first
    with Edge() as edge:
        handles = [edge.window(n) for n in range(windows)]

        def practise(window, slot, n):
            rng = random.Random(f'practise{n}')
            app = rng.choice(known)
            return chooser.attempt(WebTask(window, edge.site, slot, app, rng.choice(KINDS[app]), rng), rng, model, skill, learn=.01)
        end = time.time() + minutes * 60
        done = spread(handles, itertools.takewhile(lambda n: time.time() < end, itertools.count(1)), practise)
        print(f'Practised {len(done)} tasks in {windows} private windows, {sum(r is None for _, r in done)} lost.', flush=True)

        ways = {'planner alone': (None, 'always'), 'old RL + planner': (before, 'always'), 'page RL + planner': (fast, 'always'),
                'browser RL + planner': (model, 'always'), 'browser RL, asks when unsure': (model, .9)}

        def sit(window, slot, job):
            way, app, kind, n = job
            rng = random.Random(f'exam{app}{kind}{n}')           # the same tasks for every way
            return chooser.attempt(WebTask(window, edge.site, slot, app, kind, rng, 'test'), rng, ways[way][0], skill, ways[way][1])
        jobs = [(way, app, kind, n) for n in range(each) for app in NEW for kind in KINDS[app] for way in ways]
        rows = spread(handles, iter(jobs), sit)
    print(f'Exam in the real browser: {len(NEW)} apps and page words it never saw. Planner right first time {skill:.0%}.')
    for way in ways:
        mine = [r for job, r in rows if job[0] == way and r]
        mean = lambda key: sum(r[key] for r in mine) / len(mine)
        print(f'{way:30}finished {mean("success"):4.0%}   planner calls {mean("asked"):.1f}   damage {mean("damaged"):5.1%}   {len(mine)} tasks')
    print('Lost:', sum(r is None for _, r in rows))
    Path(__file__).with_name('chooser.json').write_text(
        json.dumps({clue: round(worth, 3) for clue, worth in sorted(model.worth.items()) if abs(worth) >= .001}, indent=0), encoding='utf-8')


if __name__ == '__main__':
    main(*map(float, sys.argv[1:2]))
