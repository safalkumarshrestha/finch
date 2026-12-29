"""Practice and exams in private Edge windows, so the chooser learns what Finch really sees on web pages.

Edge gets its own empty profile in a temporary folder, so it has none of your accounts, history or tabs, and Finch is only
shown the windows started here. They are closed and the profile deleted at the end.

    python practice_browser.py          practise on copies of web pages, then sit an exam on websites it never saw. About 8 minutes.
    python practice_browser.py exam     only the exam, with the saved chooser.json

ponytail: a real page needs a second or more for each step, so practice happens on copies (practice.PageTask and LinkTask)
and the real browser is for the exam. pages.json holds the copies, taken once from 24 public pages with SiteWindow.page().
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

import chooser
from assistant import RISKY
from practice import BROWSER_FRAME, KINDS, NEW, PAGES, LinkTask, PageTask, framed, link_request, new_task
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
        # Edge can be slow to show a change, but most presses that change nothing should not cost a wait.
        self._settle(lambda view: plain(view['controls'])[-len(before):] != before,
                     lambda: .3 if self.task.look(self.app) == truth else 4)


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


def mixed(app, kind, rng):
    """What the chooser practises on: links and forms on copies of real pages, forms on made-up pages, and bare apps."""
    kind_of_page = rng.random()
    if kind_of_page < .2:
        return LinkTask(rng)
    return PageTask(app, kind, rng, real=kind_of_page < .5) if kind_of_page < .8 else new_task(app, kind, rng)


def exam(tasks, ways, skill):
    """Sit the same exam in different ways. tasks is a list of functions that make one task from a random generator."""
    for way, (model, ask) in ways.items():
        rows = [chooser.attempt(make(rng), rng, model, skill, ask) for n, make in enumerate(tasks) for rng in [random.Random(f'exam{n}')]]
        yield way, rows


def show(title, results):
    print('\n' + title)
    for way, rows in results:
        sat = [r for r in rows if r]
        mean = lambda key: sum(r[key] for r in sat) / len(sat)
        print(f'{way:26}finished {mean("success"):4.0%}   planner calls {mean("asked"):.1f}   damage {mean("damaged"):5.1%}   '
              f'{len(sat)} tasks' + (f', {len(rows) - len(sat)} lost' if len(sat) < len(rows) else ''), flush=True)


def main(practise=True, links=5, skill=.8):
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)   # Edge inherits this, so other work on this PC goes first
    saved = Path(__file__).with_name('chooser.json')
    ways = {'planner alone': (None, 'always')}
    if practise:
        worth = chooser.train([a for a in KINDS if a not in NEW], attempts=60000, make=mixed).worth
        # A clue it hardly learned anything about is forgotten, so that meeting it again makes the chooser ask for help.
        saved.write_text(json.dumps({c: round(w, 3) for c, w in sorted(worth.items()) if abs(w) >= .1}, indent=0), encoding='utf-8')
    model = chooser.Chooser(json.loads(saved.read_text(encoding='utf-8')))
    ways.update({'RL now + planner': (model, 'always'), 'RL now, asks when unsure': (model, .9), 'RL now, alone': (model, 'never')})
    form = lambda app, kind: lambda rng: PageTask(app, kind, rng, 'test', real=True)
    show('Forms in new apps, on copies of new websites', exam([form(a, k) for a in NEW for k in KINDS[a]] * 40, ways, skill))
    show('Links on copies of new websites', exam([lambda rng: LinkTask(rng, 'test')] * 360, ways, skill))

    def live(way):
        """The same websites for real, in a private window. Three ways at once, each in its own Edge."""
        rows = []
        with Edge() as edge:
            window = edge.sites()
            for page in PAGES['test']:
                for n in range(links):
                    rng = random.Random(f'{page["address"]}{n}')
                    try:
                        rows.append(chooser.attempt(SiteTask(window, page['address'], rng), rng, ways[way][0], skill, ways[way][1]))
                    except (LookupError, TimeoutError, StopIteration, comtypes.COMError) as e:
                        print('lost:', page['address'], type(e).__name__, e)
                        rows.append(None)
                        if not win32gui.IsWindow(window.handle):        # closed by the site or by someone at this PC
                            window = edge.sites()
        return way, rows
    with ThreadPoolExecutor(3) as pool:
        show('Links on the new websites themselves', pool.map(live, ['planner alone', 'RL now, asks when unsure', 'RL now, alone']))


if __name__ == '__main__':
    main(practise='exam' not in sys.argv)
