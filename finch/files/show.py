"""A Word or Excel file as a page in the browser, for a PC without Word and Excel. It is only for looking, and it stays on this PC.

page(path) gives the HTML. Everything comes out of the file as plain text, and the page may not run or load anything (Content-Security-Policy).
The drawing functions pie_slice, column, line_path, short and ticks were written by a free AI in the browser (Step 3.7 Flash on Hugging Face) and tested here.

ponytail: one long page instead of printed ones, and no borders, no colours that depend on a value, no own colours of charts.
"""
import base64
import colorsys
import io
import math
import re
import shutil
import tempfile
import textwrap
import time
import zipfile
from html import escape
from pathlib import Path
from xml.etree import ElementTree

from finch.files import office
from finch.files import sums
from finch.assistant import Refused

ROWS, COLUMNS, SERIES = 1000, 60, 8
EMPTY = '<p class="note">This sheet is empty.</p>'
PICTURES = {'png': 'png', 'jpg': 'jpeg', 'jpeg': 'jpeg', 'gif': 'gif', 'bmp': 'bmp', 'webp': 'webp'}
KINDS = {'barChart': 'bar', 'bar3DChart': 'bar', 'lineChart': 'line', 'line3DChart': 'line', 'areaChart': 'area', 'area3DChart': 'area', 'pieChart': 'pie', 'pie3DChart': 'pie',
         'doughnutChart': 'pie', 'ofPieChart': 'pie', 'scatterChart': 'dots', 'radarChart': 'radar', 'bubbleChart': 'bubble', 'stockChart': 'stock', 'surfaceChart': 'surface', 'surface3DChart': 'surface'}
CSS = """
:root{color-scheme:light;--ink:#191919;--soft:#5f6368;--line:#dfe2e6;--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;--s9:#a3a8ae}
*{box-sizing:border-box}
body{margin:0;background:#eceef1;color:var(--ink);font:15px/1.5 "Segoe UI",Calibri,Arial,sans-serif}
.top{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;gap:4px 18px;align-items:baseline;padding:10px 24px;background:#fff;border-bottom:1px solid var(--line)}
.top b{font-size:16px}.top span,.note{color:var(--soft);font-size:13px}.top nav{display:flex;flex-wrap:wrap;gap:4px}
.top nav a{padding:2px 12px;border-radius:6px;background:#eceef1;color:var(--ink);text-decoration:none}.top nav a:hover,.top nav a:focus-visible{background:#d9e7fb}
main{padding:20px 24px 48px}section{margin:0 0 32px;scroll-margin-top:64px}section>h2{margin:0 0 8px;font-size:17px}
.grid{overflow:auto;max-height:78vh;width:fit-content;max-width:100%;background:#fff;border:1px solid var(--line)}
.grid table{table-layout:fixed;border-collapse:separate;border-spacing:0;font:14px/1.35 Calibri,"Segoe UI",Arial,sans-serif}
.grid th{position:sticky;background:#f4f5f7;color:var(--soft);font-weight:400;font-size:12px;border:solid var(--line);border-width:0 1px 1px 0}
.grid thead th{top:0;z-index:2}.grid tbody th,.grid thead th:first-child{left:0;z-index:1}.grid thead th:first-child{z-index:3}
.grid td{height:21px;padding:1px 4px;overflow:hidden;white-space:pre;vertical-align:bottom;border:solid #e9ebee;border-width:0 1px 1px 0}
.grid td.n{text-align:right}.grid td.c{text-align:center}.grid td.o{overflow:visible}.grid td.w{white-space:pre-wrap;overflow-wrap:break-word}
figure{display:inline-block;vertical-align:top;margin:16px 16px 0 0;padding:16px 18px;width:min(680px,100%);background:#fff;border:1px solid var(--line)}
figcaption{font-weight:600;margin-bottom:4px}figure svg{display:block;width:100%;height:auto}figure text{font-size:12px;fill:var(--soft)}
.key{display:flex;flex-wrap:wrap;gap:2px 16px;margin:0 0 6px;padding:0;list-style:none;font-size:13px}.key.tall{flex-direction:column;justify-content:center}
.key i{display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:2px}.pie{display:flex;gap:24px;align-items:center}.pie svg{width:240px;flex:none}
.rule{stroke:#e6e8eb;stroke-width:1}.zero{stroke:#a9adb3;stroke-width:1}.line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.wash{opacity:.12}
.dot{stroke:#fff;stroke-width:2}.hit{fill:transparent}.hit:hover{fill:var(--ink)}.mark:hover,.slice:hover{opacity:.8}.slice{stroke:#fff;stroke-width:2}
.bars{display:grid;grid-template-columns:minmax(60px,max-content) 1fr;gap:2px 10px;font-size:13px;line-height:18px}.bars div{height:18px;display:flex;align-items:center;gap:6px}
.bars i{height:16px;min-width:1px}.bars i:last-of-type{border-radius:0 4px 4px 0}.bars .last{margin-bottom:6px}
.paper{max-width:820px;margin:0 auto;padding:56px 72px;background:#fff;border:1px solid var(--line);font:11pt/1.4 Calibri,"Segoe UI",Arial,sans-serif;overflow-wrap:break-word}
.paper .p{margin:0 0 7px;min-height:1.2em;white-space:pre-wrap}.paper h1,.paper h2,.paper h3{margin:14px 0 6px;line-height:1.25;white-space:pre-wrap}.paper h1{font-size:19pt}.paper h2{font-size:15pt}.paper h3{font-size:12.5pt}
.paper table{border-collapse:collapse;margin:0 0 10px;max-width:100%}.paper td{padding:3px 7px;vertical-align:top}.paper .b>tbody>tr>td{border:1px solid #b9bec5}.paper td .p{margin:0}
.paper img{max-width:100%;height:auto;vertical-align:middle}.edge{color:var(--soft)}.head{border-bottom:1px solid var(--line);margin-bottom:28px}.foot{border-top:1px solid var(--line);margin-top:36px;padding-top:8px}
.li{display:inline-block;min-width:22px;padding-right:6px}.box{display:block;border:1px solid var(--line);padding:6px 10px;margin:4px 0}.field{color:var(--soft);background:#eceef1;border-radius:4px;padding:0 5px;font-size:.9em}
.note{max-width:820px;margin:14px 0 0}.paper+.note{margin:14px auto 0}
@media(max-width:700px){.paper{padding:28px 20px}main{padding:12px}.pie{flex-wrap:wrap}}
"""


def pages(name, body, menu='', note=''):
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(name)}</title><style>{CSS}</style></head><body><div class="top"><b>{escape(name)}</b>{menu}'
            f'<span>Shown by Finch, only for looking. To change something, ask Finch.</span></div><main>{body}{f"""<p class="note">{escape(note)}</p>""" if note else ""}</main></body></html>')


def page(path):
    """The whole page for a .docx or .xlsx file."""
    raw = Path(path).read_bytes()
    try:
        return (_word if Path(path).suffix.lower() == '.docx' else _excel)(raw, Path(path).name)
    except Exception as e:              # damaged files fail in many ways
        raise Refused(f'Finch cannot show {Path(path).name} as a page. It may be damaged or written in an unusual way. Try read instead.') from e


def show(path):
    """Open the page. Pages from yesterday are thrown away, so that no copies of the person's files pile up."""
    from finch.websites import builder
    for old in Path(tempfile.gettempdir()).glob('finch-show-*'):
        if time.time() - old.stat().st_mtime > 86400:
            shutil.rmtree(old, ignore_errors=True)
    html = page(path)
    file = Path(tempfile.mkdtemp(prefix='finch-show-')) / f'{Path(path).name}.html'
    file.write_text(html, encoding='utf-8')
    builder.show(file.as_uri())


def _tree(raw):
    """XML without the names of its families: <w:p w:val="1"> is p with val."""
    root = ElementTree.fromstring(raw)
    for e in root.iter():
        e.tag = e.tag.rpartition('}')[2]
        for name in [n for n in e.attrib if n[0] == '{']:
            e.attrib[name.rpartition('}')[2]] = e.attrib.pop(name)
    return root


def _value(e, path, name='val', other=None):
    e = e.find(path) if e is not None else None
    return other if e is None else e.get(name, other)


def _links(files, part):
    """{number: address} of the links to websites. Other addresses are not shown, they could be a trap."""
    folder, _, file = part.rpartition('/')
    tags = re.findall(r'<Relationship\b[^>]*TargetMode="External"[^>]*>', files.get(f'{folder}/_rels/{file}.rels', b'').decode('utf-8', 'replace'))
    return {office._attribute(t, 'Id'): _safe(office._attribute(t, 'Target')) for t in tags}


def _safe(address):
    return address if re.match(r'(https?://|mailto:)[^\s"<>]+$', address or '', re.I) else ''


def _link(address, inside):
    return f'<a href="{escape(address)}" target="_blank" rel="noreferrer">{inside}</a>' if address else inside


def _picture(files, part, size=''):
    kind = PICTURES.get(part.rpartition('.')[2].lower())
    if part in files and kind:
        return f'<img alt="a picture" {size}src="data:image/{kind};base64,{base64.b64encode(files[part]).decode()}">'
    return '<span class="field">a picture that a browser cannot show</span>'


# Excel

def _excel(raw, name):
    file = office._Excel(raw)
    results = file.results()
    work = sums.Book(file.book, {at: v for at, v in results.items() if v is not None})
    theme, sheets, body = _theme(file.book.loaded_theme), {s.title: s for s in file.book.worksheets}, []
    titles = [t for t in file.parts if t not in sheets or sheets[t].sheet_state == 'visible']
    for n, title in enumerate(titles):
        inside = _sheet(file, sheets[title], results, theme) if title in sheets else ''
        charts = ''
        for kind, part in _drawn(file.files, file.parts[title]):
            charts += _chart(file.files[part], lambda ref: _read(file.book, work, ref)) if kind == 'chart' else f'<figure>{_picture(file.files, part)}</figure>'
        body.append(f'<section id="s{n}"><h2>{escape(title)}</h2>{inside + charts or EMPTY}</section>')
    menu = f'<nav>{"".join(f"""<a href="#s{n}">{escape(t)}</a>""" for n, t in enumerate(titles))}</nav>' if len(titles) > 1 else ''
    note = 'Point at a number to see its formula, or at a chart to see its numbers. Borders, and colours that depend on a value, are not shown, and charts have the colours of Finch.'
    hidden = len(file.parts) - len(titles)
    return pages(name, ''.join(body), menu, note + (f' {hidden} hidden sheet{"s are" if hidden > 1 else " is"} not shown.' if hidden else ''))


def _drawn(files, sheet):
    """[(chart or image, part)] on a sheet, in the order of the file."""
    found = []
    for kind, part in office._related(files, sheet).values():
        if kind == 'drawing' and part in files:
            there = office._related(files, part)
            for m in re.finditer(r'\br:(?:id|embed)="([^"]*)"', files[part].decode('utf-8', 'replace')):
                what, target = there.get(m[1], ('', ''))
                if what in ('chart', 'image') and target in files:
                    found.append((what, target))
    return list(dict.fromkeys(found))


def _theme(raw):
    """The twelve colours of the workbook."""
    try:
        colours = [next(iter(c)).get('lastClr') or next(iter(c)).get('val') for c in next(_tree(raw).iter('clrScheme'))] if raw else []
    except (StopIteration, ElementTree.ParseError):
        return []
    return [colours[i] for i in (1, 0, 3, 2)] + colours[4:] if len(colours) > 4 else []


def _colour(c, theme):
    from openpyxl.styles.colors import COLOR_INDEX
    if c is None:
        return ''
    code = c.rgb[-6:] if c.type == 'rgb' and isinstance(c.rgb, str) else theme[c.theme] if c.type == 'theme' and c.theme < len(theme) else \
        COLOR_INDEX[c.indexed][-6:] if c.type == 'indexed' and c.indexed < 64 else ''
    if not re.fullmatch('[0-9A-Fa-f]{6}', code or ''):
        return ''
    if c.tint:
        h, light, s = colorsys.rgb_to_hls(*(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        light = light * (1 + c.tint) if c.tint < 0 else light * (1 - c.tint) + c.tint
        code = ''.join(f'{round(x * 255):02X}' for x in colorsys.hls_to_rgb(h, light, s))
    return f'#{code.upper()}'


def _text(value, code, late=False):
    """A value as the cell shows it. late: this file counts its days from 1904."""
    from openpyxl.styles.numbers import is_date_format
    if late and isinstance(value, (int, float)) and not isinstance(value, bool) and is_date_format(code):
        value += 1462
    try:
        text = sums.shown(str(value) if isinstance(value, list) else value, code)
    except (sums.Unsure, ValueError, OverflowError, ArithmeticError):
        text = office._shown(value)
    return text if len(text) < 3000 else text[:3000] + '…'


def _sheet(file, sheet, results, theme):
    from openpyxl.utils import get_column_letter
    cells = {at: c for at, c in sheet._cells.items() if c.value is not None}
    if not cells:
        return ''
    late = file.book.epoch.year == 1904
    height, width = max(r for r, _ in cells), max(c for _, c in cells)
    wide, away = {}, set()
    for d in sheet.column_dimensions.values():
        for c in range(d.min or 0, min(d.max or 0, COLUMNS) + 1):
            wide[c] = d.width * 7 + 5 if d.customWidth or d.width != 13 else 64
            if d.hidden:
                away.add(c)
    columns = [c for c in range(1, min(width, COLUMNS) + 1) if c not in away]
    first = {(r1, c1): (r2, c2) for r1, c1, r2, c2 in file.merged.get(sheet.title, ())}
    height = max([height] + [r2 for at, (r2, _) in first.items() if at in cells])
    covered = {(r, c) for (r1, c1), (r2, c2) in first.items() for r in range(r1, min(r2, ROWS) + 1) for c in range(c1, min(c2, COLUMNS) + 1)} - first.keys()
    rows, texts = [r for r in range(1, min(height, ROWS) + 1) if not sheet.row_dimensions[r].hidden], {}
    for (r, c), cell in cells.items():
        if r > ROWS or c > COLUMNS:
            continue
        v = results.get((sheet.title, r, c)) if cell.data_type == 'f' else cell.value
        texts[r, c] = v, '?' if v is None else _text(v, cell.number_format, late)
        if isinstance(v, (int, float)) or not isinstance(v, str) and (r, c) not in first:
            wide[c] = max(wide.get(c, 64), len(texts[r, c][1]) * 7.5 + 12)            # Excel would show ####
    need = 0                    # empty columns at the end for text that is longer than its cell, as in Excel
    for (r, c), (v, text) in texts.items():
        if isinstance(v, str) and '\n' not in text and (r, c) not in first and not any((r, x) in texts for x in range(c + 1, width + 1)) and not sheet._cells[r, c].alignment.wrap_text:
            need = max(need, len(text) * 7.2 * (sheet._cells[r, c].font.sz or 11) / 11 + 8 - sum(wide.get(x, 64) for x in columns if x >= c))
    columns += range(width + 1, min(width + math.ceil(need / 64), width + 12) + 1)
    out = []
    for r in rows:
        tall = sheet.row_dimensions[r].height
        out.append(f'<tr{f""" style="height:{min(tall, 400):g}pt" """ if tall else ""}><th>{r}</th>')
        for c in columns:
            if (r, c) in covered:
                continue
            cell = sheet._cells.get((r, c))
            value, text = texts.get((r, c), (None, ''))
            r2, c2 = first.get((r, c), (r, c))
            down, over = sum(r <= x <= r2 for x in rows), sum(c <= x <= c2 for x in columns)
            span = (f' colspan="{over}"' if over > 1 else '') + (f' rowspan="{down}"' if down > 1 else '')
            if cell is None:
                out.append(f'<td{span}></td>')
                continue
            kind, look = _cell_look(cell, value, text, theme)
            if 'n' not in kind and 'w' not in kind and over == 1 and (r, c + 1) not in texts:
                kind += ' o'
            hint = ''
            if cell.data_type == 'f':
                formula = sums.plain(cell.value) if isinstance(cell.value, str) else 'a formula for several cells'
                hint = f' title="{escape(formula if value is not None else "Finch cannot work out this formula: " + formula)}"'
            link = _safe(cell.hyperlink.target) if cell.hyperlink else ''
            out.append(f'<td{span}{f""" class="{kind.strip()}" """.rstrip() if kind.strip() else ""}{hint}{f""" style="{look}" """.rstrip() if look else ""}>{_link(link, escape(text))}</td>')
        out.append('</tr>')
    sizes = [min(wide.get(c, 64), 700) for c in columns]
    more = [f'the first {n:,} of {total:,} {what}' for n, total, what in ((ROWS, height, 'rows'), (COLUMNS, width, 'columns')) if total > n]
    return (f'<div class="grid"><table style="width:{sum(sizes) + 46:.0f}px"><colgroup><col style="width:46px">{"".join(f"""<col style="width:{s:.0f}px">""" for s in sizes)}</colgroup>'
            f'<thead><tr><th></th>{"".join(f"<th>{get_column_letter(c)}</th>" for c in columns)}</tr></thead><tbody>{"".join(out)}</tbody></table></div>'
            + (f'<p class="note">This page shows only {" and ".join(more)}.</p>' if more else ''))


def _cell_look(cell, value, text, theme):
    """(classes, css) of a cell."""
    kind = '' if isinstance(value, str) and value not in sums.ERRORS else ' c' if isinstance(value, (bool, str)) or value is None and text else ' n' if value is not None else ''
    css = []
    if cell.has_style:
        font, fill, place = cell.font, cell.fill, cell.alignment
        css += ['font-weight:bold'] * bool(font.b) + ['font-style:italic'] * bool(font.i)
        lines = ['underline'] * (font.u not in (None, 'none')) + ['line-through'] * bool(font.strike)
        css += [f'text-decoration:{" ".join(lines)}'] * bool(lines)
        if (colour := _colour(font.color, theme)) not in ('', '#000000'):
            css.append(f'color:{colour}')
        if font.sz and font.sz != 11:
            css.append(f'font-size:{min(font.sz, 72):g}pt')
        if fill.fill_type == 'solid' and (colour := _colour(fill.fgColor, theme)):
            css.append(f'background:{colour}')
        if place.horizontal in ('left', 'right', 'center', 'centerContinuous', 'justify'):
            css.append(f'text-align:{place.horizontal.replace("Continuous", "")}')
        if place.vertical in ('top', 'center'):
            css.append(f'vertical-align:{place.vertical.replace("center", "middle")}')
        if place.indent:
            css.append(f'padding-left:{4 + 9 * min(int(place.indent), 20)}px')
        kind += ' w' * bool(place.wrap_text)
    return kind + (' w' if '\n' in text and ' w' not in kind else ''), ';'.join(css)


def _read(book, work, ref):
    """[(value, text)] of the cells that a chart uses, or None. A chart leaves out hidden rows."""
    late = book.epoch.year == 1904
    try:
        area = work.place(ref, ('', 0, 0))
        if not isinstance(area, sums.Area) or (area.r2 - area.r1 + 1) * (area.c2 - area.c1 + 1) > 20000:
            return None
        found = []
        for at in ((area.sheet, r, c) for r in range(area.r1, area.r2 + 1) for c in range(area.c1, area.c2 + 1)):
            if at[:2] not in work.hidden:
                value, cell = work.read(at), book[area.sheet]._cells.get(at[1:])
                found.append((value, _text(value, cell.number_format, late) if cell is not None else ''))
        return found
    except (sums.Unsure, sums.Bad, RecursionError, KeyError):
        return None


# Charts

def _points(node, read):
    """[(value, text)] of the names or numbers of a series: from the cells, or else the copy in the chart."""
    if node is None:
        return []
    ref, several = node.find('.//f'), node.find('.//lvl')
    if ref is not None and ref.text and several is None and (found := read(ref.text)) is not None:
        return found
    copies = {int(p.get('idx', 0)): (p.findtext('v') or '') for p in (several if several is not None else node).iter('pt')}
    if not copies:
        return [(v.text, v.text) for v in node.findall('v') if v.text]
    count = min(int(_value(node, './/ptCount', other=0)), 20000)
    return [(copies.get(n), copies.get(n, '')) for n in range(max(count, max(copies) + 1 if max(copies) < 20000 else 0))]


def _number(v):
    try:
        v = float(v) if not isinstance(v, bool) and v is not None and v != '' else None
        return v if v is not None and math.isfinite(v) else None
    except ValueError:
        return None


def _chart(raw, read=lambda ref: None):
    try:
        root = _tree(raw)
    except ElementTree.ParseError:
        return ''
    area, title, groups = root.find('.//plotArea'), root.find('./chart/title'), []
    for e in area if area is not None else ():
        if e.tag in KINDS:
            series = []
            for s in e.findall('ser'):
                name = next((t for _, t in _points(s.find('tx'), read)), '')
                values = [(_number(v), t if _number(v) is not None else '') for v, t in _points(s.find('val') if s.find('val') is not None else s.find('yVal'), read)]
                series.append((name, _points(s.find('cat') if s.find('cat') is not None else s.find('xVal'), read), values))
            if series:
                groups.append((KINDS[e.tag], _value(e, 'grouping', other=''), _value(e, 'barDir', other='col'), series))
    words = ''.join(t.text or '' for t in title.iter('t')) or next((t for _, t in _points(title.find('tx'), read)), '') if title is not None else ''
    if not words and sum(len(g[3]) for g in groups) == 1 and _value(root, './chart/autoTitleDeleted') != '1':
        words = groups[0][3][0][0]
    out, colour = '', 1
    for kind, grouping, way, series in groups:                  # each kind on its own, so that no chart needs two scales
        shown = series[:SERIES]
        names = [n or f'Series {i}' for i, (n, _, _) in enumerate(shown, 1)]
        labels = [t for _, t in max((s[1] for s in shown), key=len)]
        size = max(len(s[2]) for s in shown)
        labels += [str(i) for i in range(len(labels) + 1, size + 1)]
        if kind == 'pie':
            out += _pie(labels, shown[0][2])
        elif kind not in ('bar', 'line', 'area', 'dots') or not any(v is not None for s in shown for v, _ in s[2]):
            out += f'<p class="note">{f"This is a {kind} chart. Finch cannot draw it" if kind not in ("bar", "line", "area", "dots") else "This chart has no numbers"}.</p>'
        else:
            out += _key(names, colour) if len(shown) > 1 else ''
            out += _dots(names, shown, colour) if kind == 'dots' else _plot(kind, 'ercentStacked' in grouping, 'tacked' in grouping, way, names, labels, [s[2] for s in shown], colour)
        if len(series) > SERIES:
            out += f'<p class="note">{len(series) - SERIES} more series are not drawn.</p>'
        colour = (colour + len(shown) - 1) % SERIES + 1
    return f'<figure>{f"<figcaption>{escape(words)}</figcaption>" if words else ""}{out or """<p class="note">Finch cannot draw this kind of chart.</p>"""}</figure>'


def _shade(n):
    return (n - 1) % SERIES + 1


def _key(names, colour):
    return '<ul class="key">' + ''.join(f'<li><i style="background:var(--s{_shade(colour + n)})"></i>{escape(name)}</li>' for n, name in enumerate(names)) + '</ul>'


def _frame(low, high, bottom=26):
    """(svg of the lines and numbers at the side, place(value), left, right, top, foot)."""
    marks = ticks(low, high if high > low else low + 1)
    names = [short(m) for m in marks]
    left, right, top, foot = max(map(len, names)) * 7 + 12, 636, 10, 300 - bottom
    place = lambda v: foot - (v - marks[0]) / (marks[-1] - marks[0]) * (foot - top)
    lines = ''.join(f'<line class="{"zero" if abs(m) < 1e-12 else "rule"}" x1="{left}" x2="{right}" y1="{place(m):.1f}" y2="{place(m):.1f}"/><text x="{left - 8}" y="{place(m) + 4:.1f}" text-anchor="end">{n}</text>' for m, n in zip(marks, names))
    return lines, place, left, right, top, foot


def _plot(kind, shares, stacked, way, names, labels, series, colour):
    texts = [[t for _, t in s] for s in series]
    values = [[v for v, _ in s] + [None] * (len(labels) - len(s)) for s in series]
    count, many = len(labels), len(series)
    if shares:
        whole = [sum(abs(s[i] or 0) for s in values) or 1 for i in range(count)]
        values = [[None if v is None else v / whole[i] * 100 for i, v in enumerate(s)] for s in values]
    hint = lambda s, i: f'<title>{escape(labels[i])}{f", {escape(names[s])}" if many > 1 else ""}: {escape(texts[s][i])}{f" ({values[s][i]:.0f}%)" if shares else ""}</title>'
    if kind == 'bar' and way == 'bar' and all((v or 0) >= 0 for s in values for v in s) and count * (1 if stacked else many) <= 60:
        return _bars(names, labels, values, texts, stacked, colour)
    ends, up, down = [], [0] * count, [0] * count             # where each value begins and ends
    for s in values:
        ends.append([])
        for i, v in enumerate(s):
            base = (up if (v or 0) >= 0 else down) if stacked else [0] * count
            ends[-1].append((base[i], base[i] + (v or 0)))
            base[i] += v or 0
    there = [e for s, v in zip(ends, values) for pair, x in zip(s, v) if x is not None for e in (pair if kind != 'line' else pair[1:])]
    low, high = min(there), max(there)
    if kind != 'line' or 0 <= low < high * 5 / 6:           # as Excel does: only lines that change little do not begin at 0
        low, high = min(low, 0), max(high, 0)
    room = 560 / count / 6.6                # letters that fit under one value: a name on two lines, else only every second or third name
    two = [textwrap.wrap(l, max(1, int(room)), break_long_words=False) or [''] for l in labels]
    fits = all(len(l) < 3 and max(map(len, l)) <= room for l in two)
    lines, place, left, right, top, foot = _frame(low, high, 40 if fits and any(len(l) > 1 for l in two) else 26)
    slot, marks = (right - left) / count, ''
    middle = lambda i: left + slot * (i + .5)
    if kind == 'bar':
        side = 1 if stacked else many
        width = max(1, min(24, (slot * .8 - 2 * (side - 1)) / side))
        for s in range(many):
            for i in range(count):
                if values[s][i]:
                    a, b = place(ends[s][i][0]), place(ends[s][i][1])
                    x = middle(i) - (width * side + 2 * (side - 1)) / 2 + (0 if stacked else s * (width + 2))
                    gap = 2 if stacked and ends[s][i][0] and abs(a - b) > 3 else 0
                    marks += f'<path class="s{_shade(colour + s)} mark" fill="var(--s{_shade(colour + s)})" d="{column(x, width, a - math.copysign(gap, a - b), b)}">{hint(s, i)}</path>'
    else:
        for s in range(many):
            points, ink = [None if v is None else (middle(i), place(ends[s][i][1])) for i, v in enumerate(values[s])], f'var(--s{_shade(colour + s)})'
            real = [p for p in points if p]
            if not real:
                continue
            if kind == 'area':
                under = [(middle(i), place(ends[s][i][0])) for i, v in reversed(list(enumerate(values[s]))) if v is not None]
                marks += f'<path class="wash" fill="{ink}" d="{line_path(real + under)} Z"/>'
            marks += f'<path class="s{_shade(colour + s)} line" stroke="{ink}" d="{line_path(points)}"/><circle class="dot" fill="{ink}" cx="{real[-1][0]:.1f}" cy="{real[-1][1]:.1f}" r="5"/>'
            marks += ''.join(f'<circle class="hit" cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{max(3, min(8, slot / 2)):.1f}">{hint(s, i)}</circle>' for i, p in enumerate(points) if p)
    step = 1 if fits else math.ceil(min(max(map(len, labels)), 14) / room)
    brief = lambda l: l if len(l) <= room * step else l[:max(int(room * step) - 1, 1)] + '…'
    names_ = ''.join(f'<text y="{foot + 4}" text-anchor="middle">{"".join(f"<tspan x={chr(34)}{middle(i):.1f}{chr(34)} dy={chr(34)}14{chr(34)}>{escape(t)}</tspan>" for t in (two[i] if fits else [brief(l)]))}<title>{escape(l)}</title></text>'
                     for i, l in enumerate(labels) if i % step == 0)
    return f'<svg viewBox="0 0 640 300" role="img">{lines}{marks}{names_}</svg>'


def _bars(names, labels, values, texts, stacked, colour):
    """Bars that lie down, with their names in full."""
    most = max(sum(s[i] or 0 for s in values) if stacked else max(s[i] or 0 for s in values) for i in range(len(labels))) or 1
    bar = lambda s, i: f'<i class="mark" style="width:{(values[s][i] or 0) / most * 82:.2f}%;background:var(--s{_shade(colour + s)})" title="{escape(labels[i])}{f", {escape(names[s])}" if len(names) > 1 else ""}: {escape(texts[s][i])}"></i>'
    out = ''
    for i, label in enumerate(labels):
        there = [s for s in range(len(values)) if values[s][i] is not None]
        if stacked:
            out += f'<span>{escape(label)}</span><div class="last" style="gap:2px">{"".join(bar(s, i) for s in there)}</div>'
        else:
            for s in there or [None]:
                out += f'<span>{escape(label) if s in (None, there[0] if there else None) else ""}</span><div{""" class="last" """.rstrip() if s is None or s == there[-1] else ""}>{f"{bar(s, i)}<span>{escape(texts[s][i])}</span>" if s is not None else ""}</div>'
    return f'<div class="bars">{out}</div>'


def _dots(names, series, colour):
    points = [[(x if (x := _number(px[0])) is not None else i, v, px[1], t) for i, (px, (v, t)) in enumerate(zip(xs or [(None, str(n)) for n in range(1, len(ys) + 1)], ys), 1) if v is not None] for _, xs, ys in series]
    flat = [p for s in points for p in s]
    lows, highs = zip(*((min(some) if min(some) < 0 or min(some) > max(some) * 5 / 6 else 0, max(some)) for some in ([p[0] for p in flat], [p[1] for p in flat])))
    lines, place, left, right, top, foot = _frame(lows[1], highs[1])
    marks = ticks(lows[0], highs[0] if highs[0] > lows[0] else lows[0] + 1)
    across = lambda x: left + (x - marks[0]) / (marks[-1] - marks[0]) * (right - left - 10)
    out = ''.join(f'<text x="{across(m):.1f}" y="{foot + 18}" text-anchor="middle">{short(m)}</text>' for m in marks)
    for s, some in enumerate(points):
        out += ''.join(f'<circle class="dot mark" fill="var(--s{_shade(colour + s)})" cx="{across(x):.1f}" cy="{place(y):.1f}" r="5"><title>{escape(names[s])}: {escape(tx)}, {escape(ty)}</title></circle>' for x, y, tx, ty in some[:3000])
    return f'<svg viewBox="0 0 640 300" role="img">{lines}{out}</svg>'


def _pie(labels, values):
    parts = [(l, v, t) for l, (v, t) in zip(labels, values) if v and v > 0]
    if not parts:
        return '<p class="note">This chart has no numbers.</p>'
    whole = sum(v for _, v, _ in parts)
    if len(parts) > SERIES:             # too many slices to tell apart
        return _bars([''], [l for l, _, _ in parts[:60]], [[v for _, v, _ in parts[:60]]], [[f'{t} ({v / whole * 100:.0f}%)' for _, v, t in parts[:60]]], False, 1)
    slices, key, at = '', '', 0
    for n, (label, v, text) in enumerate(parts, 1):
        words = f'{escape(label)}: {escape(text)} ({v / whole * 100:.0f}%)'
        slices += f'<path class="s{n} slice" fill="var(--s{n})" d="{pie_slice(120, 120, 114, at, at + v / whole)}"><title>{words}</title></path>'
        key += f'<li><i style="background:var(--s{n})"></i>{words}</li>'
        at += v / whole
    return f'<div class="pie"><svg viewBox="0 0 240 240" role="img">{slices}</svg><ul class="key tall">{key}</ul></div>'


# Drawing. These five are the work of the AI in the browser.

def pie_slice(x, y, r, start, end):
    """The SVG path of a slice of a circle. start and end are parts of the whole circle, clockwise from the top."""
    if end - start >= 0.9999:
        top = y - r
        bottom = y + r
        return f"M {x:.2f} {top:.2f} A {r:.2f} {r:.2f} 0 1 1 {x:.2f} {bottom:.2f} A {r:.2f} {r:.2f} 0 1 1 {x:.2f} {top:.2f} Z"
    start_angle = start * 2 * math.pi - math.pi/2
    end_angle = end * 2 * math.pi - math.pi/2
    x1 = x + r * math.cos(start_angle)
    y1 = y + r * math.sin(start_angle)
    x2 = x + r * math.cos(end_angle)
    y2 = y + r * math.sin(end_angle)
    large = 1 if (end - start) > 0.5 else 0
    return f"M {x:.2f} {y:.2f} L {x1:.2f} {y1:.2f} A {r:.2f} {r:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} Z"


def column(x, width, zero, tip):
    """The SVG path of a column that stands on zero and ends at tip, where its corners are round."""
    c = min(4, width / 2, abs(zero - tip))
    a = tip + c if tip < zero else tip - c
    fmt = lambda v: f"{round(v, 2):.2f}".rstrip('0').rstrip('.')
    return " ".join([
        "M", fmt(x), fmt(zero),
        "L", fmt(x), fmt(a),
        "Q", fmt(x), fmt(tip), fmt(x + c), fmt(tip),
        "L", fmt(x + width - c), fmt(tip),
        "Q", fmt(x + width), fmt(tip), fmt(x + width), fmt(a),
        "L", fmt(x + width), fmt(zero),
        "Z"
    ])


def line_path(points):
    """The SVG path of a line through (x, y) points. None is a gap."""
    def fmt(n):
        s = f"{n:.2f}"
        if '.' in s:
            s = s.rstrip('0').rstrip('.')
        return s

    segments = []
    current = []
    for p in points:
        if p is None:
            if current:
                segments.append(current)
                current = []
        else:
            current.append(p)
    if current:
        segments.append(current)

    parts = []
    for seg in segments:
        if not seg:
            continue
        x, y = seg[0]
        parts.append(f"M {fmt(x)} {fmt(y)}")
        for x, y in seg[1:]:
            parts.append(f"L {fmt(x)} {fmt(y)}")
    return " ".join(parts)


def short(x):
    """A number of an axis as short text: 1,500, 12.5K, 2M."""
    ax = abs(x)
    if ax < 10_000:
        s = f"{x:,.4f}"
        if '.' in s:
            s = s.rstrip('0').rstrip('.')
        return s
    if ax >= 1_000_000_000:
        divisor, suffix = 1_000_000_000, 'B'
    elif ax >= 1_000_000:
        divisor, suffix = 1_000_000, 'M'
    else:
        divisor, suffix = 1_000, 'K'
    scaled = x / divisor
    s = f"{scaled:.2f}"
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return f"{s}{suffix}"


def ticks(low, high):
    """Four to eight round numbers for an axis, from below low to above high."""
    if low >= high:
        raise ValueError("low must be less than high")
    range_ = high - low
    rough = range_ / 5.0
    exp = math.floor(math.log10(rough))
    steps = [10**exp, 2*10**exp, 5*10**exp, 10**(exp+1)]
    step = None
    for s in steps:
        count = math.ceil(range_ / s) + 1
        if 4 <= count <= 8:
            step = s
            break
    if step is None:
        step = 10**(exp+1)
    start = math.floor(low / step) * step
    end = math.ceil(high / step) * step
    n = int(round((end - start) / step)) + 1
    return [start + i * step for i in range(n)]


# Word

def _on(e, path):
    """Is something like <w:b/> or <w:b w:val="1"/> there?"""
    return _value(e, path, other='0' if e is None or e.find(path) is None else '1') not in ('0', 'false', 'off', 'none')


def _run_look(e, css):
    """The look that <w:rPr> adds to css."""
    if e is None:
        return css
    css = dict(css)
    for name, key, yes in (('b', 'font-weight', 'bold'), ('i', 'font-style', 'italic'), ('caps', 'text-transform', 'uppercase'), ('smallCaps', 'font-variant', 'small-caps')):
        if e.find(name) is not None:
            css[key] = yes if _on(e, name) else 'normal' if key != 'text-transform' else 'none'
    lines = ['underline'] * _on(e, 'u') + ['line-through'] * (_on(e, 'strike') or _on(e, 'dstrike'))
    if lines or e.find('u') is not None:
        css['text-decoration'] = ' '.join(lines) or 'none'
    for name, key in (('color', 'color'), ('shd', 'background')):
        code = _value(e, name, 'val' if name == 'color' else 'fill', '')
        if re.fullmatch('[0-9A-Fa-f]{6}', code):
            css[key] = f'#{code.upper()}'
    if _value(e, 'highlight', other='none') != 'none':
        css['background'] = re.sub('[^a-z]', '', _value(e, 'highlight').lower())
    if (size := _value(e, 'sz', other='')).isdigit():
        css['font-size'] = f'{min(int(size), 288) / 2:g}pt'
    if _value(e, 'vertAlign') in ('superscript', 'subscript'):
        css['vertical-align'] = _value(e, 'vertAlign').replace('script', '')
    if re.fullmatch(r'[\w .-]+', font := _value(e, 'rFonts', 'ascii', '') or ''):
        css['font-family'] = f"'{font}',Calibri,sans-serif"
    return css


def _style(css):
    return f' style="{escape(";".join(f"{k}:{v}" for k, v in css.items()))}"' if css else ''


def _count(n, kind):
    """A number of a list: 3, c, C, iii or III."""
    if kind in ('lowerLetter', 'upperLetter'):
        word = chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1)
    elif kind in ('lowerRoman', 'upperRoman') and 0 < n < 4000:
        word = ''
        for size, sign in ((1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'), (100, 'c'), (90, 'xc'), (50, 'l'), (40, 'xl'), (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
            word += sign * (n // size)
            n %= size
    else:
        return str(n).rjust(2, '0') if kind == 'decimalZero' else str(n)
    return word.upper() if kind.startswith('upper') else word


class _Letter:
    """A Word file on its way to HTML."""
    AWAY = {'del', 'moveFrom', 'pPr', 'rPr', 'sdtPr', 'sdtEndPr', 'delText', 'instrText', 'tblPr', 'tblGrid', 'trPr', 'tcPr', 'sectPr', 'fldData', 'delInstrText'}

    def __init__(self, files):
        self.files, self.notes, self.counts, self.fields = files, [], {}, []
        self.parts = office._word_parts(files)
        kinds = {kind: part for kind, part in office._related(files, self.parts[0][2]).values()}
        self.styles, self.base, self.normal, self.lists, self.numbers = {}, {}, None, {}, {}
        for e in self._read(kinds.get('styles')):
            if e.tag == 'style':
                self.styles[e.get('styleId')] = e
                if e.get('type') == 'paragraph' and e.get('default') in ('1', 'true'):
                    self.normal = e.get('styleId')
            elif e.tag == 'docDefaults':
                self.base = _run_look(e.find('rPrDefault/rPr'), {})
        for e in self._read(kinds.get('numbering')):
            if e.tag == 'abstractNum':
                self.lists[e.get('abstractNumId')] = {l.get('ilvl'): l for l in e.findall('lvl')}
            elif e.tag == 'num':
                self.numbers[e.get('numId')] = _value(e, 'abstractNumId')

    def _read(self, part):
        try:
            return _tree(self.files[part]) if part in self.files else ()
        except ElementTree.ParseError:
            return ()

    def html(self, part):
        self.related, self.links = office._related(self.files, part), _links(self.files, part)
        root = _tree(self.files[part])
        return self.blocks(root.find('body') if root.find('body') is not None else root)

    def chain(self, name):
        """A style and the ones it is based on, the most general one first."""
        found = []
        while name in self.styles and self.styles[name] not in found:
            found.insert(0, self.styles[name])
            name = _value(found[0], 'basedOn')
        return found

    def blocks(self, e):
        out = ''
        for x in e:
            if x.tag == 'p':
                out += self.paragraph(x)
            elif x.tag == 'tbl':
                out += self.table(x)
            elif x.tag not in self.AWAY and x.tag != 'r':
                out += self.blocks(x)
        return out

    def paragraph(self, e):
        look, styles = e.find('pPr'), self.chain(_value(e, 'pPr/pStyle') or self.normal)
        css, place, number, level = dict(self.base), {}, None, 0
        for s in [x.find('pPr') for x in styles] + [look]:
            if s is None:
                continue
            if (side := {'center': 'center', 'right': 'right', 'end': 'right', 'both': 'justify', 'left': 'left', 'start': 'left'}.get(_value(s, 'jc'))):
                place['text-align'] = side
            left = _value(s, 'ind', 'left') or _value(s, 'ind', 'start') or ''
            if re.fullmatch(r'\d+', left):
                place['margin-left'] = f'{min(int(left) / 20, 400):g}pt'
            number = s.find('numPr') if s.find('numPr') is not None else number
            if (outline := _value(s, 'outlineLvl', other='')).isdigit():
                level = int(outline) + 1
        for s in styles:
            css = _run_look(s.find('rPr'), css)
            if m := re.fullmatch(r'heading (\d)|(title)', _value(s, 'name', other=''), re.I):
                level = int(m[1] or 1)
        inside = self.dot(number, place) + self.inline(e, css)
        if not inside:
            return '<div class="p"></div>'
        tag = f'h{level}' if 0 < level < 4 else 'div class="p"'
        return f'<{tag}{_style(place | {k: v for k, v in css.items() if k in ("font-size", "font-family")} if level else place)}>{inside}</{tag.split()[0]}>'

    def dot(self, number, place):
        """The dot or number before an item of a list."""
        kind, level = self.numbers.get(_value(number, 'numId')), _value(number, 'ilvl', other='0')
        item = self.lists.get(kind, {}).get(level)
        if item is None:
            return ''
        place.setdefault('margin-left', f'{18 * (int(level) + 1)}pt')
        form = _value(item, 'numFmt', other='decimal')
        if form == 'none':
            return ''
        if form == 'bullet':
            return '<span class="li">•</span>'
        counts = self.counts.setdefault(kind, {})
        counts[int(level)] = counts.get(int(level), int(_value(item, 'start', other='1')) - 1) + 1
        for deeper in [n for n in counts if n > int(level)]:
            del counts[deeper]
        forms = {n: _value(l, 'numFmt', other='decimal') for n, l in self.lists[kind].items()}
        text = re.sub(r'%(\d)', lambda m: _count(counts.get(int(m[1]) - 1, 1), forms.get(str(int(m[1]) - 1), 'decimal')), _value(item, 'lvlText', other='%1.'))
        return f'<span class="li">{escape(text)}</span>'

    def inline(self, e, css):
        out = ''
        for x in e:
            if x.tag == 'r':
                out += self.run(x, css)
            elif x.tag == 'hyperlink':
                out += _link(self.links.get(x.get('id'), ''), self.inline(x, css))
            elif x.tag == 'fldSimple' and (kind := self.field(x.get('instr', ''))):
                out += kind
            elif x.tag == 'AlternateContent':
                out += self.either(x, lambda y: self.inline(y, css))
            elif x.tag not in self.AWAY:
                out += self.inline(x, css)
        return out

    @staticmethod
    def field(code):
        kind = re.match(r'\s*(PAGE|NUMPAGES|SECTIONPAGES)\b', code)
        return '' if not kind else f'<span class="field">{"number" if kind[1] == "PAGE" else "total"}</span>'

    @staticmethod
    def either(e, work):
        """Word keeps some drawings in a new and in an old way. One is enough."""
        return next((done for y in e if (done := work(y))), '')

    def run(self, e, css):
        style = _value(e, 'rPr/rStyle')
        for s in self.chain(style):
            css = _run_look(s.find('rPr'), css)
        css = _run_look(e.find('rPr'), css)
        out = self.pieces(e)
        if not out or _on(e, 'rPr/vanish'):
            return ''
        return f'<span{_style(css)}>{out}</span>' if css else out

    def pieces(self, e):
        out = ''
        for x in e:
            if x.tag == 'fldChar':
                kind = x.get('fldCharType')
                if kind == 'begin':
                    if (box := x.find('ffData/checkBox')) is not None:
                        out += '☒' if _on(box, 'checked' if box.find('checked') is not None else 'default') else '☐'
                    self.fields.append(['', False])
                elif self.fields and kind == 'separate':
                    self.fields[-1][1] = bool(self.field(self.fields[-1][0]))
                elif self.fields and kind == 'end':
                    out += self.field(self.fields.pop()[0])
            elif x.tag == 'instrText' and self.fields:
                self.fields[-1][0] += x.text or ''
            elif self.fields and self.fields[-1][1]:
                continue                            # the page number of another page
            elif x.tag == 't':
                out += escape(x.text or '')
            elif x.tag in ('tab', 'ptab'):
                out += '\t'
            elif x.tag in ('br', 'cr'):
                out += '<br>'
            elif x.tag == 'noBreakHyphen':
                out += '-'
            elif x.tag in ('footnoteReference', 'endnoteReference'):
                self.notes.append((x.tag[:-9], x.get('id')))
                out += f'<sup>{len(self.notes)}</sup>'
            elif x.tag in ('drawing', 'pict', 'object'):
                out += self.drawing(x)
            elif x.tag == 'AlternateContent':
                out += self.either(x, self.pieces)
        return out

    def drawing(self, e):
        boxes = list(e.iter('txbxContent'))
        if boxes:
            return ''.join(f'<span class="box">{self.blocks(b)}</span>' for b in boxes)
        out, size = '', ''
        if (wide := _value(e, './/extent', 'cx', '')).isdigit():
            size = f'width="{round(int(wide) / 9525)}" '
        for x in e.iter():
            part = self.related.get(x.get('embed') if x.tag == 'blip' else x.get('id') if x.tag in ('imagedata', 'chart') else None, ('', ''))[1]
            if part in self.files:
                out += _chart(self.files[part]) if x.tag == 'chart' else _picture(self.files, part, size)
        return out

    def table(self, e):
        rows = [[] for _ in range(sum(1 for _ in self.inner(e, 'tr')))]
        for row, tr in zip(rows, self.inner(e, 'tr')):
            at = 0
            for tc in self.inner(tr, 'tc'):
                look = tc.find('tcPr')
                wide = max(1, min(int(_value(look, 'gridSpan', other='1') or 1), 60))
                merged = look.find('vMerge') if look is not None else None
                row.append((at, wide, None if merged is None else merged.get('val', 'continue'), tc))
                at += wide
        out = ''
        for n, row in enumerate(rows):
            out += '<tr>'
            for at, wide, merged, tc in row:
                if merged == 'continue' and n:
                    continue
                tall = 1
                while merged and n + tall < len(rows) and any(c[0] == at and c[2] == 'continue' for c in rows[n + tall]):
                    tall += 1
                fill = _value(tc.find('tcPr'), 'shd', 'fill', '')
                css = {'background': f'#{fill}'} if re.fullmatch('[0-9A-Fa-f]{6}', fill or '') else {}
                out += f'<td{f""" colspan="{wide}" """.rstrip() if wide > 1 else ""}{f""" rowspan="{tall}" """.rstrip() if tall > 1 else ""}{_style(css)}>{self.blocks(tc)}</td>'
            out += '</tr>'
        look = e.find('tblPr')
        lines = [x.get('val') for x in (look.find('tblBorders') if look is not None and look.find('tblBorders') is not None else ())]
        framed = any(v not in ('nil', 'none') for v in lines) if lines else _value(look, 'tblStyle') not in (None, 'TableNormal') or e.find('.//tcBorders') is not None
        return f'<table{""" class="b" """.rstrip() if framed else ""}><tbody>{out}</tbody></table>'

    def inner(self, e, tag):
        """The rows of a table or the cells of a row, also in a content control, but not the ones of a table inside."""
        for x in e:
            if x.tag == tag:
                yield x
            elif x.tag not in self.AWAY and x.tag not in ('tr', 'tc', 'tbl', 'p'):
                yield from self.inner(x, tag)


def _word(raw, name):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {i.filename: z.read(i) for i in z.infolist()}
    letter = _Letter(files)
    body, sides, several = letter.html(letter.parts[0][2]), {'header': '', 'footer': ''}, []
    for title, when, part in letter.parts[1:]:
        kind = title.split()[0]
        if kind in sides and (inside := letter.html(part)):
            sides[kind] += f'<div class="edge {"head" if kind == "header" else "foot"}">{inside}{f"""<span class="field">{when.strip(", ")}</span>""" if when else ""}</div>'
    notes = ''
    for n, (kind, number) in enumerate(letter.notes, 1):
        part = next((p for title, _, p in letter.parts if title == f'{kind}s'), None)
        if part:
            letter.related, letter.links = office._related(files, part), _links(files, part)
            there = next((x for x in letter._read(part) if x.get('id') == number), None)
            notes += f'<div class="p"><sup>{n}</sup> {"".join(re.sub("^<[^>]*>|</div>$", "", letter.blocks([p])) for p in (there if there is not None else ()))}</div>'
    return pages(name, f'<article class="paper">{sides["header"]}{body}{f"""<hr>{notes}""" if notes else ""}{sides["footer"]}</article>',
                 note='Finch shows the file as one long page.' + (' In Word, the header and footer stand on every page.' if sides['header'] or sides['footer'] else ''))
