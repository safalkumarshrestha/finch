"""What does a task cost with Finch, and with Claude alone? The same tasks, files, model and effort, checked by the same rules.

    python -m tools.compare_tokens check                   do the rules notice a task that nobody did? Asks Claude nothing
    python -m tools.compare_tokens run <results folder> 2  every task twice on both sides, on your own Claude plan
    python -m tools.compare_tokens table <results folder>  the numbers

"Claude alone" is Claude Code with its own tools (commands, read, write, edit, search) and without plugins or settings, which would only add tokens.
FINCH_PLAIN_PYTHON may name a Python that has openpyxl and python-docx, so that Claude alone need not work without them.
Files are made in Documents\\Token test, one folder for each run.
"""
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill

from finch import assistant
from finch.files import office
from finch.files.files import Files

BASE = Path.home() / 'Documents' / 'Token test'
SIDES = 'finch', 'alone'
TOOLS = 'Bash,Read,Write,Edit,Glob,Grep'


# The files

def sheet(path, rows, chart=0):
    book = openpyxl.Workbook()
    s = book.active
    for r in rows:
        s.append(r)
    for c in s[1]:
        c.font, c.fill = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor='1F4E78')
    if chart:
        c = BarChart()
        c.add_data(Reference(s, min_col=2, min_row=1, max_row=chart), titles_from_data=True)
        c.set_categories(Reference(s, min_col=1, min_row=2, max_row=chart))
        s.add_chart(c, 'E2')
    book.save(path)


def letter(path, *lines, table=()):
    """As Word writes it: a line may be cut into pieces, here at |."""
    run = lambda t, n: f'<w:r w:rsidRPr="00B{n}"><w:rPr><w:lang w:val="en-GB"/></w:rPr><w:t xml:space="preserve">{office.escape(t)}</w:t></w:r>'
    line = lambda t: '<w:p w:rsidR="00A1">' + ''.join(run(x, n) for n, x in enumerate(t.split('|'))) + '</w:p>'
    rows = ''.join('<w:tr>' + ''.join(f'<w:tc><w:tcPr><w:tcW w:w="2600" w:type="dxa"/></w:tcPr>{line(c)}</w:tc>' for c in r) + '</w:tr>' for r in table)
    body = line(lines[0]) + (f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr>{rows}</w:tbl>' if table else '') + ''.join(map(line, lines[1:]))
    parts = office.word_file('x')
    page = parts['word/document.xml']
    parts['word/document.xml'] = page[:page.index('<w:p>')] + body + page[page.index('<w:sectPr'):]
    with zipfile.ZipFile(path, 'w') as z:
        for name, text in parts.items():
            z.writestr(name, text)


cells = lambda path: [[c.value for c in r] for r in openpyxl.load_workbook(path).worksheets[0].iter_rows()]
said = lambda number, report: re.search(rf'(?<!\d){number // 1000}[ ,.\u202f]?{number % 1000:03}(?!\d)', report) is not None

INCOME = [['Month', 'Income'], ['January', 38200], ['February', 41500], ['March', 39900], ['April', 46300], ['May', 45100], ['Total', '=SUM(B2:B6)']]
INVOICE = [['Item', 'Pieces', 'Price', 'Sum'], ['Lamp', 2, 1850, '=B2*C2'], ['Table', 1, 7400, '=B3*C3'], ['Chair', 4, 2100, '=B4*C4'], ['Total', None, None, '=SUM(D2:D4)']]
LOANS = [['Name', 'Lent', 'Paid back'], ['Suman', 9000, 8500], ['Ramesh', 5000, 1900], ['Ramila', 6200, 2000], ['Kiran', 3000, 0]]
MEETING = 'Dear parents,', 'the meeting is on 2 Mar|ch at 10:00 in room 4.', 'The school is closed on 22 March.', 'Please answer before |2 March.', 'Anita Gurung'
MOVED = 'Dear parents,', 'the meeting is on 4 March at 11:00 in room 4.', 'The school is closed on 22 March.', 'Please answer before 2 March.', 'Anita Gurung'
ROOMS = [('Room', 'Beds', 'Price'), ('Room 1', '2', '1,500'), ('Room 3', '2', '1,500'), ('Room 5', '3', '1,900'), ('Room 6', '1', '1,500')]
_r = random.Random(7)
SHOPS = [(f'2026-11-{day:02}', shop, _r.randrange(800, 9000)) for day in range(1, 16) for shop in ('Patan', 'Thamel', 'Pokhara')]
SOLD = {shop: sum(a for _, s, a in SHOPS if s == shop) for shop in ('Patan', 'Thamel', 'Pokhara')}
A, B = ['Maya', 'Bikash', 'Tara', 'Om', 'Gita'], ['Om', 'Asha', 'Maya', 'Prem']
_first, _last = 'Sunita Hari Gita Om Maya Ram Sita Bina Kiran Asha'.split(), 'Rai Lama Thapa Gurung Magar Shah Karki Tamang'.split()
PEOPLE = [['Number', 'Name', 'Town', 'Phone']] + [[1000 + n, f'{_first[n % 10]} {_last[n // 10 % 8]} {n // 80 + 1}', _r.choice(['Patan', 'Pokhara', 'Dharan', 'Butwal']), f'98000{n:05}'] for n in range(400)]
CUSTOMER = 257
PHOTOS = [f'IMG_{n}.jpg' for n in (2041, 2042, 2047, 2050, 2051, 2063, 2064, 2070, 2071, 2088)]


def _photos(where):
    for n in PHOTOS:
        (where / n).write_bytes(n.encode())


def _income(where, report):
    path = where / 'income.xlsx'
    with zipfile.ZipFile(path) as z:
        charts = ''.join(z.read(n).decode() for n in z.namelist() if n.startswith('xl/charts/chart'))
    return cells(path) == INCOME[:-1] + [['June', 44000], ['Total', '=SUM(B2:B7)']] and '$B$2:$B$7' in charts and '$A$2:$A$7' in charts


TASKS = {   # name: (make the files, what the person says, was it right?)
    'income': (lambda w: sheet(w / 'income.xlsx', INCOME, chart=6), 'In June we earned 44000. Add it to income.xlsx, the chart should show it too.', _income),
    'invoice': (lambda w: sheet(w / 'invoice.xlsx', INVOICE), 'the customer takes 3 lamps, not 2. correct invoice.xlsx and tell me the new total',
                lambda w, r: cells(w / 'invoice.xlsx') == [INVOICE[0], ['Lamp', 3, 1850, '=B2*C2'], *INVOICE[2:]] and said(21350, r)),
    'loans': (lambda w: sheet(w / 'loans.xlsx', LOANS), 'who still owes me the most, and how much? look in loans.xlsx',
              lambda w, r: 'Ramila' in r and said(4200, r) and cells(w / 'loans.xlsx') == LOANS),
    'customer': (lambda w: sheet(w / 'customers.xlsx', PEOPLE), f'{PEOPLE[CUSTOMER][1]} has a new phone number, 9812345670. correct it in customers.xlsx',
                 lambda w, r: [[str(v) for v in x] for x in cells(w / 'customers.xlsx')] == [[str(v) for v in (x if n != CUSTOMER else [*x[:3], '9812345670'])] for n, x in enumerate(PEOPLE)]),
    'letter': (lambda w: letter(w / 'letter.docx', *MEETING), 'the meeting is on 4 March at 11:00, not on 2 March at 10:00. correct letter.docx, the rest stays',
               lambda w, r: office.word_text(w / 'letter.docx').splitlines() == list(MOVED)),
    'rooms': (lambda w: letter(w / 'rooms.docx', 'Himal Lodge', 'Breakfast is included.', table=ROOMS), 'room 3 costs 1,800 now, and room 5 is closed, take it out. change rooms.docx',
              lambda w, r: office.word_text(w / 'rooms.docx').splitlines() == ['Himal Lodge', *map(' | '.join, [ROOMS[0], ROOMS[1], ('Room 3', '2', '1,800'), ROOMS[4]]), 'Breakfast is included.']),
    'menu': (lambda w: None, 'make a Word file menu.docx with the heading Himal Cafe and our prices: tea 60, coffee 120, momo 180',
             lambda w, r: (lambda t: 'Himal Cafe' in t.splitlines()[0] and all(re.search(rf'{a}\W.*{b}', t, re.I) for a, b in (('tea', 60), ('coffee', 120), ('momo', 180))))(office.word_text(w / 'menu.docx'))),
    'photos': (_photos, 'rename the photos to goa 01.jpg, goa 02.jpg and so on, in the same order',
               lambda w, r: {p.name: p.read_text() for p in w.iterdir()} == {f'goa {n:02}.jpg': name for n, name in enumerate(PHOTOS, 1)}),
    'shops': (lambda w: (w / 'sales.csv').write_text('date,shop,amount\n' + ''.join(f'{d},{s},{a}\n' for d, s, a in SHOPS), encoding='utf-8'),
              'how much did each shop sell in total? look in sales.csv and write it into summary.txt, one line for each shop',
              lambda w, r: (lambda t: all(any(shop in line and said(total, line) for line in t.splitlines()) for shop, total in SOLD.items()))((w / 'summary.txt').read_text(encoding='utf-8-sig'))),
    'guests': (lambda w: [(w / f'guests {n}.txt').write_text('\n'.join(names) + '\n', encoding='utf-8') for n, names in (('A', A), ('B', B))],
               'make one list from guests A.txt and guests B.txt, every name once, in alphabetical order, and save it as all guests.txt',
               lambda w, r: (w / 'all guests.txt').read_text(encoding='utf-8-sig').split() == sorted({*A, *B})),
}


# The two sides

def claude(*options, text, where, path=None):
    program = shutil.which('claude') or str(Path.home() / '.local' / 'bin' / 'claude.exe')
    return subprocess.run([program, *options], input=text, capture_output=True, text=True, encoding='utf-8', timeout=400, cwd=where,
                          env=dict(os.environ, PATH=(path + os.pathsep if path else '') + os.environ['PATH']), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def tokens(stdout):
    """(what one call of Claude Code used, its reply)"""
    reply = json.loads(stdout)
    reply = reply[-1] if isinstance(reply, list) else reply
    used = list(reply['modelUsage'].values())
    return dict(new=sum(u['inputTokens'] + u['cacheCreationInputTokens'] for u in used), again=sum(u['cacheReadInputTokens'] for u in used),
                written=sum(u['outputTokens'] for u in used), dollars=sum(u['costUSD'] for u in used), turns=reply['num_turns']), reply


def with_finch(task, where, log):
    used = []

    def counted(*options, text='', wait=120):
        done = claude(*options, text=text, where=tempfile.gettempdir())
        used.append(tokens(done.stdout)[0])
        return done

    class NoWindows:                    # these tasks need files only
        apps = staticmethod(lambda: [])

    assistant._claude_code = counted
    old = where.parent / f'{where.name} old'
    old.mkdir()
    session = assistant.Session(NoWindows(), assistant.claude_plan(), lambda kind, words: log.append(f'ASK {kind}: {words[:400]}') or True, log.append, careful=False,
                                files=Files(recycle=lambda p: shutil.move(p, old / f'{time.time_ns()} {Path(p).name}')))
    _, report = session.run(task)
    return report, dict({k: sum(u[k] for u in used) for k in ('new', 'again', 'written', 'dollars')}, turns=len(used))


def alone(task, where, log):
    done = claude('-p', '--model', assistant.MODEL, '--effort', 'medium', '--tools', TOOLS, '--allowedTools', TOOLS, '--strict-mcp-config', '--setting-sources', '',
                  '--disable-slash-commands', '--no-session-persistence', '--max-budget-usd', '1', '--output-format', 'json', text=task, where=where,
                  path=str(Path(os.environ['FINCH_PLAIN_PYTHON']).parent) if 'FINCH_PLAIN_PYTHON' in os.environ else None)
    used, reply = tokens(done.stdout)
    log.append(f'refused: {reply.get("permission_denials")}')
    return str(reply.get('result')), used


def one(side, name, number, out):
    make, says, right = TASKS[name]
    where, log = BASE / f'{name} {side} {number}', []
    where.mkdir(parents=True)
    make(where)
    began = time.time()
    report, used = (with_finch if side == 'finch' else alone)(f'{says}\n\nThe folder is {where}', where, log)
    row = dict(side=side, name=name, run=number, seconds=round(time.time() - began), **used, report=report, log=log)
    try:
        row['right'] = bool(right(where, report))
    except Exception as e:                      # for example a file that is missing or broken
        row['right'], row['why'] = False, repr(e)
    (out / f'{name} {side} {number}.json').write_text(json.dumps(row, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"{name:9} {side:6} {number} right={row['right']} tokens={used['new'] + used['again'] + used['written']} ${used['dollars']:.3f} {row['seconds']}s", flush=True)


def run(out, times):
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(side, name, str(n)) for n in range(1, times + 1) for name in TASKS for side in SIDES if not (out / f'{name} {side} {n}.json').exists()]
    with ThreadPoolExecutor(5) as pool:         # each in its own process, so that nothing is shared
        for done in pool.map(lambda job: subprocess.run([sys.executable, '-X', 'utf8', '-m', 'tools.compare_tokens', 'one', *job, str(out)], capture_output=True, text=True, encoding='utf-8'), jobs):
            print(done.stdout.strip() or done.stderr.strip()[-600:], flush=True)


def table(out):
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(out.glob('*.json'))]
    total = lambda r: r['new'] + r['again'] + r['written']
    pick = lambda side, name=None: [r for r in rows if r['side'] == side and name in (None, r['name'])]
    print('| Task | Finch: tokens | cost | right | Claude alone: tokens | cost | right |\n|---|---|---|---|---|---|---|')
    for name in [*TASKS, None]:
        line = [name or '**all**']
        for side in SIDES:
            found = pick(side, name)
            line += [f'{statistics.mean(map(total, found)):,.0f}', f'${statistics.mean(r["dollars"] for r in found):.3f}', f'{sum(r["right"] for r in found)} of {len(found)}'] if found else ['', '', '']
        print('| ' + ' | '.join(line) + ' |')
    for side in SIDES:
        found = pick(side)
        print(side, {k: round(statistics.mean(r[k] for r in found), 1) for k in ('new', 'again', 'written', 'turns', 'seconds')}, 'median tokens', round(statistics.median(map(total, found))))


def check():
    """Nobody does anything: every rule must say no."""
    with tempfile.TemporaryDirectory() as folder:
        for name, (make, _, right) in TASKS.items():
            where = Path(folder) / name
            where.mkdir()
            make(where)
            try:
                passed = right(where, 'Done.')
            except FileNotFoundError:
                passed = False
            assert not passed, name
    print(f'{len(TASKS)} tasks, and no rule is fooled by "Done."')


if __name__ == '__main__':
    command, *rest = sys.argv[1:] or ['help']
    if command == 'check':
        check()
    elif command == 'one':
        one(*rest[:3], Path(rest[3]))
    elif command == 'run':
        run(Path(rest[0]), int(rest[1]) if rest[1:] else 1)
    elif command == 'table':
        table(Path(rest[0]))
    else:
        print(__doc__)
