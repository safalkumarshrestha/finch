"""Word and Excel files for files.py, without Word or Excel: new ones, and changes in ones that exist.

A change touches only what it must, straight in the parts of the file, so that all Finch does not know stays as it is. Word: the words in the main
text, headers, footers and notes. Excel: the cells, the results that follow (sums.py), and when a row comes or goes everything that points below it,
such as formulas, charts, colours and notes. openpyxl only reads here. What cannot be done safely is refused, and nothing changes.

ponytail: no new footnotes, no rows inside pivot tables or formulas that fill several cells. A result that Finch is not sure of is left out:
sheets.py or Excel can work it out.
"""
import csv
import io
import posixpath
import re
import time
import zipfile
from copy import copy
from datetime import date, datetime, time as clock, timedelta
from decimal import Decimal
from html import escape, unescape
from xml.etree import ElementTree

from openpyxl.formula.tokenizer import Tokenizer, TokenizerError

from finch.files import sums
from finch.assistant import Refused

NUMBER = re.compile(r'-?(0|[1-9]\d{0,14})(\.\d+)?')


def word_file(text):
    """A plain Word document from text with "# Title", "## Heading", "- item" and **bold**, as {name inside: xml}."""
    lines = []
    for line in re.sub(r'[\x00-\x08\x0b-\x1f]', '', text.replace('\r\n', '\n')).strip('\n').split('\n'):
        mark, words = re.match(r'(#{1,3} |[-*•] )?(.*)', line).groups()
        size = {'# ': 36, '## ': 28, '### ': 24}.get(mark, 22)          # in half points
        item, runs = bool(mark) and size == 22, []
        for n, part in enumerate(words.split('**')):
            bold = '<w:b/><w:bCs/>' if n % 2 or size > 22 else ''
            bullet = '<w:t>•</w:t><w:tab/>' if item and not n else ''
            runs.append(f'<w:r><w:rPr>{bold}<w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr>{bullet}<w:t xml:space="preserve">{escape(part, quote=False)}</w:t></w:r>')
        lines.append('<w:p>' + ('<w:pPr><w:ind w:left="360" w:hanging="360"/></w:pPr>' if item else '') + ''.join(runs) + '</w:p>')
    head, kinds = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', 'http://schemas.openxmlformats.org/'
    return {'[Content_Types].xml': f'{head}<Types xmlns="{kinds}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            '_rels/.rels': f'{head}<Relationships xmlns="{kinds}package/2006/relationships"><Relationship Id="rId1" Type="{kinds}officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
            'word/document.xml': f'{head}<w:document xmlns:w="{kinds}wordprocessingml/2006/main"><w:body>{"".join(lines)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                                 '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>'}


# Changing Word and text files. One change per line: "old => new", "words =>+ new line after them", "=>+ new last line".

def _changes(text):
    for line in text.replace('\r\n', '\n').split('\n'):
        if line.strip():
            m = re.fullmatch(r'(.*?) ?=>(\+?) ?(.*)', line)
            if not m or not (m[1].strip() or m[2]):
                raise Refused(f'"{line[:200]}" is not clear. Write: old words => new words, or: words =>+ a new line after the line with these words, or: =>+ a new last line.')
            if m[1] == m[3] and not m[2]:
                raise Refused(f'"{m[1]}" is already there.')
            yield re.sub(r'^•\t', '', m[1]), bool(m[2]), re.sub(r'[\x00-\x08\x0b-\x1f]', '', m[3])


def _look_for(old, text, once):
    n = text.count(old)
    if not n:
        raise Refused(f'There is no "{old}" in one line of it. Nothing was changed. Copy the words exactly, or read it again.')
    if once and n > 1:
        raise Refused(f'"{old}" is there {n} times. Nothing was changed. Give more of the line.')


def _hits(old, new, text):
    """Where the words are. If words to delete are a whole line somewhere, only such lines go: "tent" does not touch "tent pegs"."""
    fields = [] if '{page' in old else [m.span() for m in re.finditer(r'\{pages?\}', text)]           # "page" is not a part of {page}
    hits = [m.span() for m in re.finditer(re.escape(old), text) if not any(a <= m.start() and m.end() <= b for a, b in fields)]
    whole = [(a, b) for a, b in hits if (a == 0 or text[a - 1] == '\n' or text[max(a - 2, 0):a] == '•\t') and text[b:b + 1] in ('', '\n')]
    return (whole, True) if whole and not new else (hits, False)


def text_change(text, changes):
    for old, add, new in _changes(changes):
        if add and not old:
            text += ('' if not text or text.endswith('\n') else '\n') + new + ('\n' if text.endswith('\n') else '')
            continue
        _look_for(old, text, add)
        if add:
            end = (text + '\n').index('\n', text.index(old) + len(old))
            text = text[:end] + '\n' + new + text[end:]
            continue
        hits, lines = _hits(old, new, text)
        for a, b in reversed(hits):
            text = text[:a] + new + text[b + lines:]
    return text


# The text of a Word file: words, and what stands between them. Cells of a table row have | between them, and a page number is {page}.
FIELD = (r'<w:fldSimple\b[^>]*?w:instr="\s*(PAGE|NUMPAGES)\b[^"]*"[^>]*>.*?</w:fldSimple>|'
         r'<w:fldChar\b[^>]*?w:fldCharType="begin"(?:(?!w:fldCharType="(?:begin|end)").)*?<w:instrText[^>]*>\s*(PAGE|NUMPAGES)\b(?:(?!w:fldCharType="(?:begin|end)").)*w:fldCharType="end"[^>]*>')
WORDS = re.compile(r'<w:t(?: [^>]*)?>([^<]*)</w:t>|' + FIELD + r'|((?:</w:p>|<w:p(?: [^>]*)?/>)(?:\s*</w:sdt(?:Content)?>)*\s*</w:tc>(?=\s*<w:tc[ >]))|<w:p(?: [^>]*)?/>\s*</w:tc>|</w:p>|<w:br[^>]*>|<w:tab/>', re.S)
KINDS = 'http://schemas.openxmlformats.org/'
PLACE = re.compile(r'\[(header|footer|footnote|endnote)s?(?: (\d+))?[^\]]*\] ?(.*)', re.I)


def _pieces(xml):
    return [(m, unescape(m[1]) if m[1] is not None else '{page}' if 'PAGE' in (m[2], m[3]) else '{pages}' if m[2] or m[3] else
             ' | ' if m[4] else '\t' if m[0] == '<w:tab/>' else '\n') for m in WORDS.finditer(xml)]


def _said(xml):
    return ''.join(t for _, t in _pieces(xml))


def _healthy(text):
    """Never save a file that Word or Excel cannot open."""
    try:
        ElementTree.fromstring(text)
    except ElementTree.ParseError:
        raise Refused('This file is written in an unusual way, and Finch cannot change it safely. Nothing was changed.') from None


def _related(files, main):
    """{number: (kind, part)} of what belongs to the main text."""
    folder, _, file = main.rpartition('/')
    tags = re.findall(r'<Relationship\b[^>]*>', files.get(f'{folder}/_rels/{file}.rels', b'').decode('utf-8', 'replace'))
    return {_attribute(t, 'Id'): (_attribute(t, 'Type').rpartition('/')[2], posixpath.normpath(posixpath.join(folder, _attribute(t, 'Target'))).lstrip('/')) for t in tags}


def _word_parts(files):
    """[(what it is called, on which pages, its part)] of a Word file: the main text first, then the headers, footers and notes that a reader sees."""
    m = re.search(r'<Relationship\b(?=[^>]*/officeDocument")[^>]*? Target="/?([^"]*)"', files.get('_rels/.rels', b'').decode('utf-8', 'replace'))
    main = m[1] if m and m[1] in files else 'word/document.xml'
    xml, related = files[main].decode('utf-8'), _related(files, main)
    found = {'header': [], 'footer': [], 'footnote': [], 'endnote': []}
    first = any(not re.search('"(0|false|off)"', t) for t in re.findall(r'<w:titlePg\b[^>]*>', xml))
    even = b'<w:evenAndOddHeaders' in files.get('word/settings.xml', b'')
    for kind, tag in re.findall(r'<w:(header|footer)Reference\b([^>]*)>', xml):
        part, when = related.get(_attribute(tag, r'\w+:id'), ('', ''))[1], _attribute(tag, 'w:type')
        if part in files and (when == 'default' or (when == 'first' and first) or (when == 'even' and even)) and part not in [p for _, p in found[kind]]:
            found[kind].append(({'first': ', only on the first page', 'even': ', on even pages'}.get(when, ''), part))
    for some in (found['header'], found['footer']):
        some.sort(key=lambda p: ['', ', only on the first page', ', on even pages'].index(p[0]))
    for what, part in related.values():
        if what in ('footnotes', 'endnotes') and part in files:
            found[what[:-1]].append(('', part))
    return [('', '', main)] + [(kind + ('s' if 'note' in kind else f' {n}' if len(some) > 1 else ''), when, part) for kind, some in found.items() for n, (when, part) in enumerate(some, 1)]


def word_text(path):
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist() if n.endswith(('.xml', '.rels'))}
    parts = [(name, when, _said(files[part].decode('utf-8')).strip()) for name, when, part in _word_parts(files)]
    return '\n'.join(text if not name else f'[{name}{when}]\n{text}' for name, when, text in parts if text or not name)


def _around(xml, at, tag):
    """(start, end) of the innermost <w:tag> around a place, or None."""
    begun = []
    for m in re.finditer(rf'<w:{tag}(?: [^>]*)?(?<!/)>|</w:{tag}>', xml):
        if m[0][1] != '/':
            begun.append(m.start())
        elif begun and (start := begun.pop()) <= at < m.end():
            return start, m.end()


def _line_like(model, text):
    """A new paragraph with the look of another one."""
    look = re.sub(r'<w:sectPr.*?</w:sectPr>', '', (re.search(r'<w:pPr>.*?</w:pPr>', model, re.S) or [''])[0], flags=re.S)
    rest = re.sub(r'<w:pPr>.*?</w:pPr>', '', model, flags=re.S)
    style = (re.search(r'<w:r(?: [^>]*)?>\s*(<w:rPr>.*?</w:rPr>)', rest, re.S) or ['', ''])[1]
    dot = '<w:t>•</w:t><w:tab/>' if '<w:t>•</w:t><w:tab/>' in model else ''
    return f'<w:p>{look}<w:r>{style}{dot}<w:t xml:space="preserve">{escape(text, quote=False)}</w:t></w:r></w:p>'


def _row_like(model, text):
    """A new table row with the look of another one."""
    cells, values = re.findall(r'<w:tc(?: [^>]*)?>.*?</w:tc>', model, re.S), text.split(' | ')
    if '<w:tbl>' in model:
        raise Refused('That line is in a table inside a table. Finch cannot add a row there. Nothing was changed.')
    if len(cells) != len(values):
        raise Refused(f'That line is a table row and has {len(cells)} cells. Write the new row like: words =>+ {" | ".join("abcdefgh"[:len(cells)])}. Nothing was changed.')
    look = re.sub(r'<w:tblHeader[^>]*/>', '', (re.search(r'<w:trPr>.*?</w:trPr>', model, re.S) or [''])[0])
    return f'<w:tr>{look}' + ''.join(
        f'<w:tc>{(re.search(r"<w:tcPr>.*?</w:tcPr>", c, re.S) or [""])[0]}{_line_like((re.search(r"<w:p(?: [^>]*)?(?<!/)>.*?</w:p>", c, re.S) or [""])[0], v.strip())}</w:tc>'
        for c, v in zip(cells, values)) + '</w:tr>'


def _place(pieces):
    """A function that finds the part of the file for a place in its text."""
    starts, at = [], 0
    for _, t in pieces:
        starts.append(at)
        at += len(t)
    return lambda position: next(m.start() for (m, t), s in zip(pieces, starts) if s <= position < s + len(t)), starts


def _last_line(xml, new):
    """A new last line. An empty header has one empty line, which is filled."""
    pieces = _pieces(xml)
    last = next((m.start() for m, t in reversed(pieces) if t.strip(' |\t\n')), None)
    small = re.search(r'</w:(?:hdr|ftr)>\s*$', xml)
    if small and last is None and (empty := list(re.finditer(r'<w:p(?: [^>]*)?/>|<w:p(?: [^>]*)?(?<!/)>(?:(?!</?w:p[ >]).)*</w:p>', xml, re.S))):
        return xml[:empty[-1].start()] + _line_like(empty[-1][0], new) + xml[empty[-1].end():]
    model = xml[slice(*_around(xml, last, 'p'))] if last is not None else ''
    end = small.start() if small else xml.rfind('<w:sectPr') if xml.rfind('<w:sectPr') > xml.rfind('</w:p>') else xml.rfind('</w:body>')
    return xml[:end] + _line_like(model, new) + xml[end:]


def _line_after(xml, old, new):
    pieces = _pieces(xml)
    at = _place(pieces)[0](_said(xml).index(old))
    row = _around(xml, at, 'tr')
    if row and xml[slice(*row)].count('</w:tc>') > 1:
        return xml[:row[1]] + _row_like(xml[slice(*row)], new) + xml[row[1]:]
    start, end = _around(xml, at, 'p')
    return xml[:end] + _line_like(xml[start:end], new) + xml[end:]


def _replaced(xml, old, new, lines):
    """A sentence is often cut into several pieces, each with its own look, so a new word goes where the old one began."""
    pieces = _pieces(xml)
    (place, starts), text = _place(pieces), _said(xml)
    now, gone = {}, set()           # new words for pieces, and whole lines that go
    for a, b in reversed(_hits(old, new, text)[0]):
        if lines:
            row, line = _around(xml, place(a), 'tr'), _around(xml, place(a), 'p')
            alone = lambda a, b: _said(xml[a:b]).strip('•\t\n') == old.strip('•\t\n')
            whole_row = row and alone(*row)
            start, end = row if whole_row else line
            if (whole_row or (not row and alone(start, end))) and not re.search('<w:(sectPr|drawing|pict|object|footnoteRef|endnoteRef)[ />]', xml[start:end]):
                gone.add((start, end, ''))
                continue
        cut = r'( \| |\t|\{pages?\})' if '{page' in old else r'( \| |\t)'          # the edge of a cell, a tab stop and a page number stay where they are
        olds, news = re.split(cut, text[a:b]), re.split(cut, new)
        if (new or '{page' in old) and olds[1::2] != news[1::2]:
            raise Refused(f'Keep the |, the tabs and page numbers such as {{page}} as they are in "{old}", and put the same ones in the new words. A page number can only go with its whole line. Nothing was changed.')
        for n in range(len(olds) - 1, -1, -2):
            begin = a + sum(map(len, olds[:n]))
            finish, put = begin + len(olds[n]), news[n] if new else ''
            for i, ((m, t), s) in enumerate(zip(pieces, starts)):
                if m[1] is not None and s < finish and s + len(t) > begin:
                    before = now.get(i, t)
                    now[i] = before[:max(begin - s, 0)] + put + before[finish - s:]
                    put = ''
    changed = {(pieces[i][0].start(), pieces[i][0].end(), f'<w:t xml:space="preserve">{escape(t, quote=False)}</w:t>') for i, t in now.items()}
    for start, end, words in sorted(changed | gone, reverse=True):
        xml = xml[:start] + words + xml[end:]
    return re.sub(r'(<w:(hdr|ftr)\b[^>]*>)\s*(</w:\2>)', r'\1<w:p/>\3', xml)            # it must have a line


def _numbers(xml):
    """Turn {page} and {pages} in the words into real page numbers."""
    def run(m):
        style = (re.search(r'<w:rPr>.*?</w:rPr>', m[0], re.S) or [''])[0]
        return re.sub(r'\{(page|pages)\}', lambda f: f'</w:t></w:r><w:fldSimple w:instr=" {"PAGE" if f[1] == "page" else "NUMPAGES"} "><w:r>{style}<w:t>1</w:t></w:r></w:fldSimple><w:r>{style}<w:t xml:space="preserve">', m[0])
    return re.sub(r'<w:r(?: [^>]*)?>(?:(?!</w:r>).)*?\{pages?\}.*?</w:r>', run, xml, flags=re.S)


def _new_part(files, kind, when):
    """An empty header or footer for every page (default) or for the first one."""
    main = _word_parts(files)[0][2]
    folder, _, file = main.rpartition('/')
    name = next(f'{kind}{n}.xml' for n in range(1, 999) if f'{folder}/{kind}{n}.xml' not in files)
    rels, types = f'{folder}/_rels/{file}.rels', files['[Content_Types].xml'].decode('utf-8')
    number, tag = f'finch{kind}{when}', 'hdr' if kind == 'header' else 'ftr'
    files.setdefault(rels, f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{KINDS}package/2006/relationships"></Relationships>'.encode())
    one = f'<Relationship Id="{number}" Type="{KINDS}officeDocument/2006/relationships/{kind}" Target="{name}"/>'
    text = re.sub(r'<Relationships\b([^>]*)/>', r'<Relationships\1></Relationships>', files[rels].decode('utf-8'))
    files[rels] = text.replace('</Relationships>', one + '</Relationships>').encode('utf-8')
    more = '' if 'Extension="rels"' in types else '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    more += f'<Override PartName="/{folder}/{name}" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>'
    if '</Types>' not in types or '</Relationships>' not in files[rels].decode('utf-8'):
        raise Refused(f'This file is written in an unusual way, and Finch cannot add a {kind}. Nothing was changed.')
    files['[Content_Types].xml'] = types.replace('</Types>', more + '</Types>').encode('utf-8')
    files[f'{folder}/{name}'] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:{tag} xmlns:w="{KINDS}wordprocessingml/2006/main"><w:p/></w:{tag}>'.encode()
    xml, here = files[main].decode('utf-8'), f'<w:{kind}Reference xmlns:r="{KINDS}officeDocument/2006/relationships" w:type="{when}" r:id="{number}"/>'
    xml = re.sub(r'<w:sectPr\b([^>]*)/>', r'<w:sectPr\1></w:sectPr>', xml)
    if '<w:sectPr' not in xml:
        xml = xml.replace('</w:body>', '<w:sectPr></w:sectPr></w:body>')
    files[main] = re.sub(r'<w:sectPr\b[^>]*>', lambda m: m[0] + here, xml, count=1).encode('utf-8')         # later sections take over the header of the first


def word_change(raw, changes):
    """The file with other words. Only the parts with these words are different."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        files = {i.filename: z.read(i) for i in infos}
    old_files = dict(files)
    for line in changes.replace('\r\n', '\n').split('\n'):
        kind, number, line = m.groups() if (m := PLACE.fullmatch(line)) else ('', '', line)
        kind = kind.lower()
        for old, add, new in _changes(line):
            parts = _word_parts(files)
            named = lambda p: p[0].rstrip('s0123456789 ') == kind and (not number or p[0].endswith(f' {number}') or (number == '1' and p[0] == kind))
            chosen = [p for p in parts if named(p)] if kind else parts if not add else parts[:1]
            text = lambda p: _said(files[p[2]].decode('utf-8'))
            if kind in ('header', 'footer') and add and not old and not number and not any(text(p).strip() for p in chosen):
                there, xml = [p[1] for p in chosen], files[parts[0][2]].decode('utf-8')
                for when, mark in (('default', ''), ('first', ', only on the first page')):
                    if mark not in there and (not mark or '<w:titlePg/>' in xml):
                        _new_part(files, kind, when)
                chosen = [p for p in _word_parts(files) if named(p)]
            if not chosen:
                raise Refused(f'There is no {kind} {number or ""}'.strip() + f' in this file. Nothing was changed. ' + ('Finch cannot make a new footnote or endnote, only change one.' if 'note' in kind else
                                                                                                                    f'To make one, write: [{kind}] =>+ its words'))
            if add and not old:
                if 'note' in kind:
                    raise Refused('Finch cannot make a new footnote or endnote, only change one. Nothing was changed.')
                for p in chosen:
                    files[p[2]] = _last_line(files[p[2]].decode('utf-8'), new).encode('utf-8')
            else:
                if not any(old in text(p) for p in chosen) and (other := next((p for p in parts if old in text(p)), None)):
                    raise Refused(f'"{old}" is in the {other[0] or "main text"}, not here. Nothing was changed. Write: {f"[{other[0]}] " if other[0] else ""}{line}')
                _look_for(old, '\n'.join(map(text, chosen)), add)
                lines = not add and any(_hits(old, new, text(p))[1] for p in chosen)
                for p in chosen:
                    xml = files[p[2]].decode('utf-8')
                    if old in _said(xml):
                        files[p[2]] = (_line_after(xml, old, new) if add else _replaced(xml, old, new, lines)).encode('utf-8')
            if re.search(r'\{pages?\}', new):
                for p in chosen:
                    files[p[2]] = _numbers(files[p[2]].decode('utf-8')).encode('utf-8')
    for name, body in files.items():
        if body != old_files.get(name):
            _healthy(body)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for i in infos:
            z.writestr(i, files[i.filename])
        for name in files.keys() - old_files.keys():
            z.writestr(name, files[name])
    return out.getvalue()


def word_new(text):
    """A new Word file. Lines such as "[header] Goldstar" and "[footer] Page {page}" stand on every page."""
    lines = text.replace('\r\n', '\n').split('\n')
    small = [m for line in lines if (m := PLACE.fullmatch(line)) and m[1].lower() in ('header', 'footer') and m[3].strip()]
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, body in word_file('\n'.join(line for line in lines if line not in [m[0] for m in small])).items():
            z.writestr(name, body)
    return word_change(out.getvalue(), '\n'.join(f'[{m[1].lower()}] =>+ {m[3]}' for m in small)) if small else out.getvalue()


# Excel: reading, and which results are still right

def _shown(v):
    return '' if v is None else str(v.date() if isinstance(v, datetime) and v.time() == clock() else v)


def _formulas(book):
    return {(s.title, *at): c for s in book.worksheets for at, c in s._cells.items() if c.data_type == 'f'}


def _today(text):
    return re.search(r'\b(TODAY|NOW)\(', str(text), re.I)


def _results(book, known, touched, given={}):
    """({(sheet, row, column): result} of the formulas, the ones that may be different now). A result that Excel saved stays if nothing it uses
    has changed, and so do the given ones, from somewhere else. The others are worked out here, or None if Finch is not sure."""
    formulas = _formulas(book)
    if not formulas:
        return {}, set()
    work, until = sums.Book(book), time.monotonic() + 5
    new, areas = {s.title: set() for s in book.worksheets}, {}
    for sheet, r, c in touched:
        new[sheet].add((r, c))
    for at in sorted(formulas):
        areas[at] = work.needs(at)
        if areas[at] is None or _today(formulas[at].value):         # not certain what it uses, or another result every day
            new[at[0]].add(at[1:])

    def hit(some):
        for sheet, r1, c1, r2, c2 in some:
            there = new.get(sheet, ())
            if any((r, c) in there for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)) if (r2 - r1 + 1) * (c2 - c1 + 1) < len(there) else any(r1 <= r <= r2 and c1 <= c <= c2 for r, c in there):
                return True
    left, more = {at: some for at, some in areas.items() if at[1:] not in new[at[0]]}, True
    while more:
        more = False
        for at, some in list(left.items()):
            if time.monotonic() > until or hit(some):
                new[at[0]].add(at[1:])
                del left[at]
                more = True
    stay = {at: known[at] for at in formulas if at[1:] not in new[at[0]] and known.get(at) is not None} | given
    return dict.fromkeys(formulas) | sums.worked_out(book, stay) | stay, {(sheet, *at) for sheet, some in new.items() for at in some}


def _as_seen(value, cell):
    """A result as the cell shows it: 46387 is a date in a cell for dates."""
    from openpyxl.styles.numbers import is_date_format
    from openpyxl.utils.datetime import from_excel
    if isinstance(value, (int, float)) and not isinstance(value, bool) and is_date_format(cell.number_format) and 1 <= value < 2958466:
        return from_excel(value)
    return value


def excel_text(path):
    """Every sheet with its row numbers, without empty rows. A formula is shown after its value."""
    file, lines = _Excel(path.read_bytes()), []
    results = file.results()
    for sheet in file.book.worksheets:
        lines.append(f'[{sheet.title}] columns from A')
        rows = {}
        for (r, c), cell in sorted(sheet._cells.items()):
            shown = cell.value
            if cell.data_type == 'f':
                v = _as_seen(results.get((sheet.title, r, c)), cell)
                shown = sums.plain(shown) if isinstance(shown, str) else 'a formula'
                shown = shown if v is None else f'{_shown(v)} ({shown})'
            if shown is not None:
                row = rows.setdefault(r, [])
                row += [''] * (c - 1 - len(row)) + [_shown(shown)]
        lines += (f'{r}: ' + ' | '.join(row) for r, row in rows.items())
    for name, body in file.files.items():
        if re.fullmatch(r'xl/charts/chart\d+\.xml', name):
            refs = dict.fromkeys(unescape(r) for r in re.findall(r'<(?:c:)?f>([^<]*)</', body.decode('utf-8', 'replace')))
            lines.append(f'[a chart of {", ".join(refs) or "its own numbers"}]')
    return '\n'.join(lines)


# Excel: the file itself. Only what changes is written, straight into its parts, so charts and all that Finch does not know stay as they are.

ROW = re.compile(r'<row\b([^>]*?)(?:/>|>(.*?)</row>)', re.S)
CELL = re.compile(r'<c\b([^>]*?)(?:/>|>(.*?)</c>)', re.S)
FORMULA = re.compile(r'<f\b([^>]*?)(?:/>|>([^<]*)</f>)')


def _attribute(tag, name):
    return next(iter(re.findall(rf'(?:^|\s){name}="([^"]*)"', tag)), '')


def _split(ref):
    from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
    letters, row = coordinate_from_string(ref)
    return row, column_index_from_string(letters)


def _corners(ref):
    a, _, b = ref.replace('$', '').partition(':')
    return *_split(a), *_split(b or a)


def _typed(value, epoch):
    """(the kind of a value, the value) as Excel writes them."""
    from openpyxl.cell.cell import ERROR_CODES
    from openpyxl.utils.datetime import to_excel
    if isinstance(value, bool):
        return ' t="b"', str(int(value))
    if isinstance(value, str):
        return ' t="e"' if value in ERROR_CODES else ' t="str"', escape(value, quote=False)
    return '', repr(to_excel(value, epoch) if isinstance(value, (date, clock, timedelta)) else value)


def _saved(book):
    """A new workbook as a file, with the results filled in. openpyxl leaves them empty, and a phone or a mail preview would show nothing."""
    out = io.BytesIO()
    book.save(out)
    file = _Excel(out.getvalue())
    file.fill({}, _formulas(file.book))
    return file.raw()


def _set_cell(xml, cell, epoch, style=''):
    """The sheet with one other cell. All else stays."""
    from openpyxl.utils.cell import column_index_from_string
    find = lambda name: re.search(rf'<c(?=[^>]* r="{name}")( [^>]*?)(?:/>|>(.*?)</c>)', xml, re.S)
    old, above = find(cell.coordinate), find(f'{cell.column_letter}{cell.row - 1}') if cell.row > 2 else None
    if old and '<f' in (old[2] or ''):
        kind = _attribute(FORMULA.search(old[2])[1], 't')
        if kind == 'shared':            # others may use it
            xml = _unshared(xml)
            old = find(cell.coordinate)
        elif kind:
            raise Refused(f'{cell.coordinate} holds a formula for many cells at once, and Finch cannot replace it. Nothing was changed.')
    style = style or ((re.search(r' s="\d+"', (old or above)[1]) or [''])[0] if old or above else '')
    left = cell.parent._cells.get((cell.row, cell.column - 1))
    if not style and cell.has_style and left is not None and left._style == cell._style and (beside := find(left.coordinate)):
        style = (re.search(r' s="\d+"', beside[1]) or [''])[0]
    kind, value = ('', '') if cell.value is None else _typed(cell.value, epoch)
    if cell.data_type == 'f':
        kind, inside = '', f'<f>{escape(cell.value[1:], quote=False)}</f>'
    elif isinstance(cell.value, str):
        kind, inside = ' t="inlineStr"', f'<is><t xml:space="preserve">{value}</t></is>'
    else:
        inside = f'<v>{value}</v>' if value else ''
    new = f'<c r="{cell.coordinate}"{style}{kind}>{inside}</c>'
    if old:
        return xml[:old.start()] + new + xml[old.end():]
    xml = re.sub(r'<dimension [^>]*/>', '', xml, count=1)
    row = re.search(rf'<row(?=[^>]* r="{cell.row}")( [^>]*?)(?:/>|>(.*?)</row>)', xml, re.S)
    if row:
        place = 0
        for m in CELL.finditer(row[2] or ''):
            if column_index_from_string(re.match('[A-Z]+', _attribute(m[1], 'r'))[0]) < cell.column:
                place = m.end()
        inside = (row[2] or '')[:place] + new + (row[2] or '')[place:]
        look = re.sub(r' spans="[^"]*"', '', row[1])
        return f'{xml[:row.start()]}<row{look}>{inside}</row>{xml[row.end():]}'
    xml = re.sub(r'<sheetData ?/>', '<sheetData></sheetData>', xml, count=1)
    place = next((m.start() for m in re.finditer(r'<row(?=[^>]* r="(\d+)")', xml) if int(m[1]) > cell.row), xml.index('</sheetData>'))
    return f'{xml[:place]}<row r="{cell.row}">{new}</row>{xml[place:]}'


def _unshared(xml):
    """Excel writes a formula once for many cells. Now each cell gets its own."""
    from openpyxl.formula.translate import Translator
    first = {}

    def cell(m):
        f = FORMULA.search(m[2] or '')
        if not f or _attribute(f[1], 't') != 'shared':
            return m[0]
        at, number = _attribute(m[1], 'r'), _attribute(f[1], 'si')
        text = unescape(f[2] or '').replace('\r\n', '\n')
        if number in first:
            text = Translator('=' + first[number][0], first[number][1]).translate_formula(at)[1:]
        else:
            first[number] = text, at
        return m[0].replace(f[0], f'<f>{escape(text, quote=False)}</f>', 1)
    return CELL.sub(cell, xml) if 't="shared"' in xml else xml


def _numbered(xml):
    """Some programs leave out the names of the cells, as they only count."""
    from openpyxl.utils.cell import get_column_letter
    r = 0

    def row(m):
        nonlocal r
        r = int(_attribute(m[1], 'r') or r + 1)
        c = 0

        def cell(m):
            nonlocal c
            name = _attribute(m[1], 'r')
            c = _split(name)[1] if name else c + 1
            return m[0] if name else f'<c r="{get_column_letter(c)}{r}"' + m[0][2:]
        inside = CELL.sub(cell, m[0])
        return inside if _attribute(m[1], 'r') else f'<row r="{r}"' + inside[4:]
    return ROW.sub(row, xml) if re.search(r'<(row|c)(?![^>]* r=")(?=[ />])', xml) else xml


def _moved(ref, at, by, grow=True):
    """What B2:B9 is called after a new row (by=1) at `at`, or after that row is gone (by=-1). None: it was in that row.
    A list that ends just above the new row grows with it."""
    m = re.fullmatch(r'(\$?[A-Z]{0,3}\$?)(\d+)(?::(\$?[A-Z]{0,3}\$?)(\d+))?', ref)
    if not m:
        return ref                  # whole columns, names, parts of tables
    a, b = int(m[2]), int(m[4] or m[2])
    if by > 0:
        down = m[4] and (a < b or m[1].strip('$') == m[3].strip('$'))         # B2:B2 is a list with one item, B2:D2 is a row
        a, b = a + (a >= at), min(b + (b >= at or bool(grow and down and b == at - 1)), 1048576)
    elif a == b == at:
        return None
    else:
        a, b = a - (a > at), b - (b >= at)
    return f'{m[1]}{a}' + (f':{m[3]}{b}' if m[4] else '')


class _Excel:
    """An Excel file: its parts, and the workbook as openpyxl understands it."""

    def __init__(self, raw):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.infos = z.infolist()
            self.files = {i.filename: z.read(i) for i in self.infos}
        self.old = dict(self.files)
        self.load()

    def load(self):
        from openpyxl.reader.excel import ExcelReader, _find_workbook_part
        light = io.BytesIO()
        with zipfile.ZipFile(light, 'w') as z:          # openpyxl need not build the charts, pictures and pivot tables. That is slow, and it stumbles over some
            for name, body in self.files.items():
                if name.endswith('.xml.rels') and '/worksheets/' in name:
                    body = re.sub(rb'<(?:\w+:)?Relationship\b[^>]*/relationships/(?:drawing|pivotTable)"[^>]*?(?:/>|>\s*</(?:\w+:)?Relationship>)', b'', body)
                elif b'pivotCaches>' in body or b'mergeCells' in body:
                    body = re.sub(rb'<((?:\w+:)?(?:pivotCaches|mergeCells))\b[^>]*>.*?</\1>', b'', body, flags=re.S)
                z.writestr(name, body)
        reader = ExcelReader(light, rich_text=True)
        reader.read()
        self.book, self.parts = reader.wb, {s.name: rel.target.lstrip('/') for s, rel in reader.parser.find_sheets()}
        self.merged = {title: [_corners(r) for r in re.findall(r'<(?:\w+:)?mergeCell\b[^>]*? ref="([^"]*)"', self.files[name].decode('utf-8', 'replace'))] for title, name in self.parts.items() if name in self.files}
        self.workbook = _find_workbook_part(reader.package).PartName.lstrip('/')

    def inside(self, title, r, c):
        """The first cell of the larger cell that this one is a hidden part of, or None."""
        from openpyxl.utils.cell import get_column_letter
        return next((f'{get_column_letter(c1)}{r1}' for r1, c1, r2, c2 in self.merged.get(title, ()) if r1 <= r <= r2 and c1 <= c <= c2 and (r, c) != (r1, c1)), None)

    def raw(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            for i in self.infos:
                if i.filename in self.files:
                    z.writestr(i, self.files[i.filename])
        return out.getvalue()

    def known(self):
        """The results that are saved in the file."""
        found = {}
        for title in {at[0] for at in _formulas(self.book)}:
            for m in CELL.finditer(self.xml(self.parts[title]).partition('<sheetData')[2]):
                v = re.search(r'<v>([^<]*)</v>', m[2] or '')
                if v and '<f' in m[2]:
                    kind, text = _attribute(m[1], 't'), unescape(v[1])
                    try:
                        found[(title, *_split(_attribute(m[1], 'r')))] = text if kind in ('str', 'e', 'd') else text == '1' if kind == 'b' else float(text) if re.search('[.eE]', text) else int(text)
                    except ValueError:
                        continue
        return found

    def results(self):
        """What the formulas give today: saved in the file, or worked out here. None if nobody knows."""
        formulas = _formulas(self.book)
        known = self.known() if formulas else {}
        old = any(known.get(at) is None or _today(c.value) for at, c in formulas.items())
        found = _results(self.book, known, ())[0] if old else known
        return {at: known.get(at) if v is None else v for at, v in found.items()}

    def xml(self, name):
        """A part as text, in the way that Excel itself writes it."""
        text = self.files[name].decode('utf-8-sig')
        m = re.search(r'<(\w+):(?:worksheet|workbook|table|comments|pivotCacheDefinition|pivotTableDefinition)\b[^>]*>', text)
        if m:
            if ' xmlns="' in m[0]:
                raise Refused('This file is written in an unusual way, and Finch cannot change it. Nothing was changed.')
            text = re.sub(rf'(</?){m[1]}:', r'\1', text).replace(f'xmlns:{m[1]}=', 'xmlns=')
        return _numbered(text) if '<sheetData' in text else text

    def put(self, name, text):
        _healthy(text.encode('utf-8'))
        self.files[name] = text.encode('utf-8')

    def near(self, name):
        """The parts that belong to a part: a drawing, comments, tables."""
        folder, _, file = name.rpartition('/')
        rels = self.files.get(f'{folder}/_rels/{file}.rels', b'').decode('utf-8', 'replace')
        targets = [unescape(t) for m in re.findall(r'<(?:\w+:)?Relationship\b[^>]*>', rels) if 'TargetMode="External"' not in m for t in [_attribute(m, 'Target')]]
        return [t for t in (t[1:] if t.startswith('/') else posixpath.normpath(f'{folder}/{t}') for t in targets) if t in self.files]

    def write(self, cells):
        """Put these cells of the workbook into the file."""
        for title in {c.parent.title for c in cells}:
            xml = self.xml(self.parts[title])
            if '<sheetData' not in xml:
                raise Refused('This file is written in an unusual way, and Finch cannot change it. Nothing was changed.')
            for c in cells:
                if c.parent.title == title:
                    model = _dated(c)
                    look = re.search(rf'<c(?=[^>]* r="{model.coordinate}")[^>]*?( s="\d+")', xml) if model is not None else None
                    xml = _set_cell(xml, c, self.book.epoch, look[1] if look else '')
            self.put(self.parts[title], xml)

    # Rows

    def move(self, sheet, at, by):
        """Put an empty row in at `at` (by=1), or take that row out (by=-1), and move everything that points below it.
        Returns the cells with formulas that have lost something."""
        part, lost = self.parts[sheet.title], set()
        if by > 0 and (last := [_shown(c.value) for (r, _), c in sheet._cells.items() if r == 1048576]):
            raise Refused(f'No row fits into {sheet.title}, because its very last row (1048576) is in use: {", ".join(last) or "an empty cell with a look"}. Nothing was changed.')

        def formula(text, home, where, row=0):
            if home != sheet.title and sheet.title.casefold() not in text.replace("''", "'").casefold():
                return text
            if home == sheet.title and '!' not in text and all(int(n) < at - 1 for n in re.findall(r'(?:\b[A-Z]{1,3}|[:$])\$?(\d+)', text, re.I)):
                return text
            try:
                tokens = Tokenizer('=' + text)
            except (TokenizerError, IndexError):
                raise Refused(f'{where} has a formula that Finch cannot read: {text}. So it cannot move rows. Nothing was changed.') from None
            changed = False
            for t in tokens.items:
                if t.type == 'OPERAND' and t.subtype == 'RANGE':
                    name, mark, ref = t.value.rpartition('!')
                    name = name.strip("'").replace("''", "'").casefold()
                    if ':' in name and '[' not in name:
                        raise Refused(f'{where} adds up several sheets at once: {text}. Finch cannot move rows then. Nothing was changed.')
                    if (name == sheet.title.casefold()) if mark else home == sheet.title:
                        new = _moved(ref, at, by, grow=not (home == sheet.title and row == at - 1))         # a balance in the last row does not grow
                        if new is None:
                            raise Refused(f'Row {at} cannot go, because {where} uses it: {text}. Nothing was changed.')
                        if new != ref:
                            t.value, changed = t.value[:len(t.value) - len(ref)] + new, True
            return tokens.render()[1:] if changed else text

        def told(home, where):
            """For re.sub: the formula in the second group, moved."""
            def one(m):
                new = formula(unescape(m[2]), home, where)
                return m[0] if new == unescape(m[2]) else m[1] + escape(new, quote=False) + m[3]
            return one

        def areas(text, grow=True):
            return ' '.join(filter(None, (_moved(r, at, by, grow) for r in text.split())))

        for title, name in self.parts.items():
            if name not in self.files or (title != sheet.title and sheet.title.casefold() not in self.files[name].decode('utf-8', 'replace').replace("''", "'").casefold()):
                continue
            xml = re.sub(r'<sheetData\s*/>', '<sheetData></sheetData>', _unshared(self.xml(name)), count=1)
            head, mark, rest = xml.partition('<sheetData')
            data, end, tail = rest.partition('</sheetData>')
            mine = title == sheet.title

            def cell(m, r):
                f = FORMULA.search(m[2] or '')
                if not f:
                    return m[0]
                ref, kind = _attribute(m[1], 'r'), _attribute(f[1], 't')
                where, tag = ref if mine else f'{title}!{ref}', f[1]
                if mine and kind in ('array', 'dataTable'):
                    a, b = (int(n) for n in (re.findall(r'\d+', _attribute(tag, 'ref')) * 2)[:2])
                    if kind == 'dataTable' or a < at <= b or (by < 0 and a <= at <= b and a != b):
                        raise Refused(f'{where} has a formula for many cells at once. Finch cannot move rows there. Nothing was changed.')
                    tag = tag.replace(_attribute(tag, 'ref'), _moved(_attribute(tag, 'ref'), at, by, grow=False))
                text = unescape(f[2] or '').replace('\r\n', '\n')
                new = formula(text, title, where, r) if text else ''
                if by < 0 and new != text and _heights(new) != _heights(text):
                    lost.add((title, r - (mine and r > at), _split(ref)[1]))
                if new == text and tag == f[1]:
                    return m[0]
                return m[0].replace(f[0], f'<f{tag}>{escape(new, quote=False)}</f>' if new else f'<f{tag}/>', 1)

            def row(m):
                r = int(_attribute(m[1], 'r'))
                if mine and by < 0 and r == at:
                    return ''
                text = m[0] if '<f' not in m[0] else m[0][:m.start(2) - m.start()] + CELL.sub(lambda c: cell(c, r), m[2]) + '</row>'
                if mine and r >= at:
                    text = re.sub(rf'(<(?:row|c)\b[^>]*? r="[A-Z]*){r}"', rf'\g<1>{r + by}"', text)
                return text
            data = ROW.sub(row, data)
            if mine and by > 0:
                place = next((m.start() for m in ROW.finditer(data) if int(_attribute(m[1], 'r')) >= at), len(data))
                data = data[:place] + self._like(data, at) + data[place:]
            head, tail = (self._around(x, title, mine, formula, told, areas, at, by) for x in (head, end + tail))
            self.put(name, head + mark + data + tail)

        for name in self.near(part):
            self._beside(name, formula, areas, sheet, at, by)
        for name in list(self.files):
            if re.match(r'xl/(charts|chartsheets)/[^/]*\.xml', name):
                text = self.files[name].decode('utf-8-sig')
                new = re.sub(r'(<(?:\w+:)?(?:f|sqref)>)([^<]*)(</)', told(None, 'a chart'), text)
                if new != text:
                    self.put(name, new)
            elif name.startswith('xl/pivotCache/pivotCacheDefinition'):
                self._source(name, sheet, at, by)
        book = self.xml(self.workbook)
        new = re.sub(r'(<definedName\b[^>]*>)([^<]*)(</definedName>)', lambda m: told(None, f'the name {_attribute(m[1], "name")}')(m), book)
        if new != book:
            self.put(self.workbook, new)
        self._drop('xl/calcChain.xml')
        return lost

    def _like(self, data, at):
        """An empty row with the look of the one above it, or of the one below if the one above is a heading. The rows below have moved already."""
        near = {int(_attribute(m[1], 'r')): m for m in ROW.finditer(data) if int(_attribute(m[1], 'r')) in (at - 1, at + 1)}
        above, below = near.get(at - 1), near.get(at + 1)
        numbers = above and re.search(r'<v>', re.sub(r'<c\b[^>]* t="(s|str|inlineStr)"[^>]*>.*?</c>', '', above[2] or '', flags=re.S))        # a heading has none
        model = above if numbers or not (below and re.search('<v>|<is>|<f', below[2] or '')) else below
        if not model:
            return f'<row r="{at}"></row>'
        look = ''.join(f' {n}="{_attribute(model[1], n)}"' for n in ('s', 'customFormat') if _attribute(model[1], n))
        cells = ''.join(f'<c r="{re.match("[A-Z]+", _attribute(c[1], "r"))[0]}{at}" s="{_attribute(c[1], "s")}"/>' for c in CELL.finditer(model[2] or '') if _attribute(c[1], 's'))
        return f'<row r="{at}"{look}>{cells}</row>'

    @staticmethod
    def _around(xml, title, mine, formula, told, areas, at, by):
        """What stands before and after the cells of a sheet: larger cells, colours, choices, links, small charts."""
        xml = re.sub(r'(<(?:\w+:)?(?:formula|formula1|formula2|f)>)([^<]*)(</)', lambda m: told(title, 'a rule or a list of choices')(m) if by > 0 or not mine else _gone(m, told(title, '')), xml)
        if not mine:
            return re.sub(r'<(\w+:)?(\w+)\b[^>]*><\1?gone/>.*?</\1\2>', '', xml)
        xml = re.sub(r'<dimension [^>]*/>', '', xml)
        for tag, name, grow in (('mergeCell', 'ref', False), ('hyperlink', 'ref', False), ('conditionalFormatting', 'sqref', True), ('dataValidation', 'sqref', True), ('autoFilter', 'ref', True), ('sortState', 'ref', True),
                                ('sortCondition', 'ref', True), ('protectedRange', 'sqref', True), ('ignoredError', 'sqref', True), ('cellWatch', 'r', False)):
            xml = re.sub(rf'(<{tag}\b[^>]*? {name}=")([^"]*)"', lambda m: f'{m[1]}{areas(m[2], grow)}"', xml)
            xml = re.sub(rf'<{tag}\b(?=[^>]* {name}="")[^>]*?(?:/>|>.*?</{tag}>)', '', xml, flags=re.S)
        xml = re.sub(r'(<rowBreaks\b.*?</rowBreaks>)', lambda m: re.sub(r'(<brk\b[^>]*? id=")(\d+)', lambda b: f'{b[1]}{int(b[2]) + by * (int(b[2]) >= at)}', m[0]), xml, flags=re.S)
        xml = re.sub(r'(<xm:sqref>)([^<]*)(</)', lambda m: m[1] + areas(m[2]) + m[3], xml)
        for tag in ('sparkline', 'conditionalFormatting', 'dataValidation'):
            xml = re.sub(rf'<x14:{tag}\b(?:(?!</x14:{tag}>).)*<xm:sqref></xm:sqref>(?:(?!</x14:{tag}>).)*</x14:{tag}>', '', xml, flags=re.S)
        if by < 0:
            for tag in ('mergeCells', 'hyperlinks', 'dataValidations', 'protectedRanges', 'ignoredErrors', 'cellWatches', 'x14:sparklines', 'x14:sparklineGroup', 'x14:sparklineGroups', 'x14:conditionalFormattings', 'x14:dataValidations'):
                xml = re.sub(rf'(<{tag}\b[^>]*?) count="\d+"', r'\1', xml)
                xml = re.sub(rf'<{tag}\b[^>]*>\s*</{tag}>', '', xml)
            xml = re.sub(r'<ext\b[^>]*>\s*</ext>', '', xml)
            xml = re.sub(r'<extLst>\s*</extLst>', '', xml)
        return _anchors(xml, at, by)

    def _beside(self, name, formula, areas, sheet, at, by):
        """What belongs to the sheet but stands in a file of its own."""
        if name.startswith('xl/drawings/') and name.endswith('.vml'):
            text = self.files[name].decode('utf-8', 'surrogateescape')

            def shape(m):
                row = re.search(r'<\w+:Row>\s*(\d+)\s*</', m[0])
                if row and by < 0 and int(row[1]) == at - 1:
                    return ''
                new = m[0] if not row or int(row[1]) < at - 1 else m[0][:row.start(1)] + str(int(row[1]) + by) + m[0][row.end(1):]

                def anchor(a):
                    parts = [int(n) for n in a[2].split(',')]
                    for n in (2, 6):
                        parts[n] += by * (parts[n] >= at - (by > 0) if row is None else int(row[1]) >= at - 1)
                    return a[1] + ', '.join(map(str, parts)) + a[3]
                return re.sub(r'(<\w+:Anchor>)([\s\d,]+)(</)', anchor, new)
            self.files[name] = re.sub(r'<(\w+):shape\b.*?</\1:shape>', shape, text, flags=re.S).encode('utf-8', 'surrogateescape')
        elif re.match(r'xl/drawings/[^/]*\.xml$', name):
            text = self.files[name].decode('utf-8-sig')
            new = _anchors(text, at, by)
            if new != text:
                self.put(name, new)
        elif re.match(r'xl/(comments|threadedComments)[^.]*\.xml$', name) or '/comments' in name:
            text = self.xml(name)
            if by < 0:
                text = re.sub(rf'<(comment|threadedComment)\b(?=[^>]* ref="[A-Z]+{at}")[^>]*?(?:/>|>.*?</\1>)', '', text, flags=re.S)
            self.put(name, re.sub(r'(<(?:comment|threadedComment)\b[^>]*? ref=")([^"]*)', lambda m: m[1] + areas(m[2], False), text))
        elif name.startswith('xl/tables/tableSingleCells'):
            text = self.xml(name)
            if by < 0 and re.search(rf'<singleXmlCell\b[^>]*? r="[A-Z]+{at}"', text):
                raise Refused(f'Row {at} holds a cell that gets its value from imported data. Nothing was changed.')
            self.put(name, re.sub(r'(<singleXmlCell\b[^>]*? r=")([^"]*)', lambda m: m[1] + areas(m[2], False), text))
        elif name.startswith('xl/tables/'):
            text = self.xml(name)
            ref, total = re.search(r'<table\b[^>]*? ref="([^"]*)"', text)[1], int(_attribute(re.search(r'<table\b[^>]*>', text)[0], 'totalsRowCount') or 0)
            top, bottom = (int(n) for n in (re.findall(r'\d+', ref) * 2)[:2])          # H4 alone is a table of one cell
            first = top + (_attribute(re.search(r'<table\b[^>]*>', text)[0], 'headerRowCount') != '0')
            if by < 0 and top <= at <= bottom and (at < first or first == bottom - total or at > bottom - total):
                raise Refused(f'Row {at} cannot go: it is the heading, the total or the only row of a table. Nothing was changed.')
            text = re.sub(r'(<(?:table|autoFilter|sortState|sortCondition)\b[^>]*? ref=")([^"]*)', lambda m: m[1] + (areas(m[2], not total) or m[2]), text)
            self.put(name, re.sub(r'(<(?:calculatedColumnFormula|totalsRowFormula)\b[^>]*>)([^<]*)(</)', lambda m: m[1] + escape(formula(unescape(m[2]), sheet.title, 'a table'), quote=False) + m[3], text))
        elif name.startswith('xl/pivotTables/'):
            text = self.xml(name)
            a, b = (int(n) for n in (re.findall(r'\d+', re.search(r'<location\b[^>]*? ref="([^"]*)"', text)[1]) * 2)[:2])
            if a < at <= b or (by < 0 and a <= at <= b):
                raise Refused(f'Row {at} is inside a pivot table, and Excel fills those by itself. Nothing was changed.')
            self.put(name, re.sub(r'(<location\b[^>]*? ref=")([^"]*)', lambda m: m[1] + areas(m[2], False), text))
        elif name.startswith('xl/ctrlProps/'):
            text = self.files[name].decode('utf-8-sig')
            self.put(name, re.sub(r'( fmla(?:Link|Range|Txbx|Group)=")([^"]*)(")', lambda m: m[1] + escape(formula(unescape(m[2]), sheet.title, 'a button or a list'), quote=True) + m[3], text))

    def _source(self, name, sheet, at, by):
        """A pivot table that counts these cells. Excel counts again when it opens the file."""
        text = self.xml(name)
        source = re.search(r'<worksheetSource\b[^>]*>', text)
        if source and unescape(_attribute(source[0], 'sheet')).casefold() == sheet.title.casefold() and _attribute(source[0], 'ref'):
            new = source[0].replace(f'ref="{_attribute(source[0], "ref")}"', f'ref="{_moved(_attribute(source[0], "ref"), at, by) or _attribute(source[0], "ref")}"')
            text = text.replace(source[0], new)
            if 'refreshOnLoad="1"' not in text:
                text = re.sub(r' refreshOnLoad="\w+"', '', text, count=1)
                text = re.sub(r'<pivotCacheDefinition\b', r'\g<0> refreshOnLoad="1"', text, count=1)
            self.put(name, text)

    def _drop(self, name):
        """Take a part out of the file, and all that is said about it. Excel makes the order of calculation anew."""
        if self.files.pop(name, None) is None:
            return
        types, rels = '[Content_Types].xml', next(n for n in self.files if n.endswith('_rels/workbook.xml.rels'))
        self.files[types] = re.sub(rb'<(?:\w+:)?Override\b[^>]*PartName="/' + re.escape(name.encode()) + rb'"[^>]*?(?:/>|>\s*</(?:\w+:)?Override>)', b'', self.files[types])
        self.files[rels] = re.sub(rb'<(?:\w+:)?Relationship\b[^>]*Target="[^"]*' + re.escape(name.rpartition('/')[2].encode()) + rb'"[^>]*?(?:/>|>\s*</(?:\w+:)?Relationship>)', b'', self.files[rels])

    # Results

    def fill(self, known, touched, given={}):
        """Write the results that follow from the changed cells, also into the charts. Returns the cells whose result waits for Excel."""
        results, new = _results(self.book, known, touched, given)
        waiting = [at for at in results if at in new and results[at] is None]
        for title, name in self.parts.items():
            busy = self.files[name] != self.old.get(name) or any(at[0] == title for at in new)        # where something is written anyway, empty results are filled in too
            mine = {at[1:] for at in results if at[0] == title and (at in new or (busy and known.get(at) is None and results[at] is not None))}
            if not mine:
                continue

            def one(m):
                f = FORMULA.search(m[2] or '')
                at = _split(_attribute(m[1], 'r')) if f else None
                if at not in mine:
                    return m[0]
                value = results[(title, *at)]
                kind, value = ('', None) if value is None else _typed(value, self.book.epoch)
                look = re.sub(r' t="[a-zA-Z]*"', '', m[1])
                return f'<c{look}{kind}>{f[0]}' + ('' if value is None else f'<v>{value}</v>') + '</c>'
            xml = self.xml(name)
            changed = CELL.sub(one, xml)
            if changed != xml:
                self.put(name, changed)
        self._charts(results, touched, new)
        if waiting:                     # Excel works the others out when it opens the file
            text = self.xml(self.workbook)
            if 'fullCalcOnLoad="1"' not in text:
                if '<calcPr' in text:
                    text = text.replace('<calcPr', '<calcPr fullCalcOnLoad="1"', 1)
                else:
                    after = max(text.rfind(x) + len(x) for x in ('</sheets>', '</externalReferences>', '</definedNames>') if x in text)
                    text = f'{text[:after]}<calcPr fullCalcOnLoad="1"/>{text[after:]}'
                self.put(self.workbook, text)
        return waiting

    def _charts(self, results, touched, new):
        """A chart holds a copy of its numbers, which a phone or a mail preview shows."""
        changed, work = {(*at,) for at in touched} | new, None
        for name, body in list(self.files.items()):
            if not re.fullmatch(r'xl/charts/chart\d+\.xml', name) or b'Cache>' not in body:
                continue
            work = work or sums.Book(self.book, {at: v for at, v in results.items() if v is not None})

            def cache(m):
                p, kind = m[1], m[2]
                try:
                    area = work.place(unescape(m[3]), ('', 0, 0))
                    places = [(area.sheet, r, c) for r in range(area.r1, area.r2 + 1) for c in range(area.c1, area.c2 + 1)]
                    if len(places) > 1e5:
                        return m[0]
                    if not changed.intersection(places) and f'ptCount val="{len(places)}"' in m[4]:
                        return m[0]
                    if any(at[:2] in work.hidden for at in places):
                        raise sums.Unsure('a chart does not show hidden rows')
                    points = []
                    for n, at in enumerate(places):
                        v = work.read(at)
                        if kind == 'str' and v is not None:
                            v = sums.shown(v, self.book[at[0]]._cells[at[1:]].number_format)
                        if v is not None and (kind == 'str' or (isinstance(v, (int, float)) and not isinstance(v, bool))):
                            points.append(f'<{p}pt idx="{n}"><{p}v>{escape(str(v), quote=False)}</{p}v></{p}pt>')
                except (sums.Unsure, sums.Bad, RecursionError):
                    return f'<{p}{kind}Ref><{p}f>{m[3]}</{p}f></{p}{kind}Ref>'          # better no copy than an old one
                look = (re.search(rf'<{p}formatCode>[^<]*</{p}formatCode>', m[4]) or [''])[0]
                return f'<{p}{kind}Ref><{p}f>{m[3]}</{p}f><{p}{kind}Cache>{look}<{p}ptCount val="{len(places)}"/>{"".join(points)}</{p}{kind}Cache></{p}{kind}Ref>'
            text = body.decode('utf-8-sig')
            newer = re.sub(r'<((?:\w+:)?)(num|str)Ref>\s*<\1f>([^<]*)</\1f>\s*<\1\2Cache>((?:(?!</\1\2Cache>).)*)</\1\2Cache>\s*</\1\2Ref>', cache, text, flags=re.S)
            if newer != text:
                self.put(name, newer)


def _heights(text):
    return [int(b) - int(a) for a, b in re.findall(r'(\d+):\$?[A-Z]{0,3}\$?(\d+)', text)]


def _gone(m, one):
    """A rule that looks only at the deleted row goes with it."""
    try:
        return one(m)
    except Refused:
        return f'{m[1]}FALSE{m[3]}'


def _anchors(xml, at, by):
    """Pictures and charts below the row move with it, and one that stands across it grows. One that is fixed to its place stays."""
    def anchor(m):
        kind = _attribute(m[2], 'editAs') or ('oneCell' if _attribute(m[2], 'sizeWithCells') in ('0', 'false') and 'sizeWithCells' in m[2] else 'twoCell')
        if kind == 'absolute':
            return m[0]
        rows = [int(n) for n in re.findall(r'<(?:\w+:)?row>(\d+)<', m[0])]
        if not rows:
            return m[0]
        new = [rows[0] + by * (rows[0] >= at - (by > 0))]
        if len(rows) > 1:
            new.append(rows[1] + (new[0] - rows[0] if kind == 'oneCell' else by * (rows[1] >= at - (by > 0))))
        some = iter(new)
        return re.sub(r'(<(?:\w+:)?row>)(\d+)(<)', lambda r: f'{r[1]}{next(some, r[2])}{r[3]}', m[0])
    return re.sub(r'<((?:\w+:)?(?:twoCellAnchor|oneCellAnchor|anchor))\b([^>]*)>.*?</\1>', anchor, xml, flags=re.S)


def _dated(cell):
    """The cell whose look a new formula should have because its result is a date: in =A2+30 that is A2."""
    if cell.data_type != 'f' or cell.number_format != 'General':
        return None
    from openpyxl.styles.numbers import is_date_format

    def source(node):
        if node[0] == 'ref' and sums.REF.fullmatch(node[1]) and ':' not in node[1]:
            there = cell.parent._cells.get(_split(node[1].replace('$', '')))
            return there if there is not None and is_date_format(there.number_format) else None
        if node[0] == 'op' and node[1] in '+-':
            left, right = source(node[2]), source(node[3])
            return None if left is not None and right is not None else left if left is not None or node[1] == '-' else right
        if node[0] == 'call' and node[1] in ('EDATE', 'EOMONTH', 'WORKDAY') and node[2] and node[2][0]:
            return source(node[2][0])
    try:
        return source(sums.parsed(cell.value))
    except sums.Unsure:
        return None


# Excel: new files and changes

def _put(cell, text, like=None):
    """Write text into a cell as what it means there: a number, a date, a percentage, a harmless formula or text."""
    look = like.number_format if like is not None else cell.number_format
    before = like.value if like is not None else cell.value
    from openpyxl.formula.translate import Translator
    from openpyxl.styles.numbers import is_date_format
    if (m := re.match(r'([A-Z][A-Z.]*)\(', text)) and m[1] in sums.KNOWN and sums.harmless('=' + text):
        text = '=' + text
    if NUMBER.fullmatch(text) and look != '@' and not (isinstance(before, str) and NUMBER.fullmatch(before)):      # phone numbers kept as text stay text
        cell.value = float(text) if '.' in text else int(text)
    elif '%' in look and re.fullmatch(r'-?\d+(\.\d+)?%', text):
        cell.value = float(Decimal(text[:-1]) / 100)
    elif is_date_format(look) and re.search(r'\d', text) and not text.startswith('='):
        for kind in (datetime, clock):
            try:
                cell.value = kind.fromisoformat(text)
                break
            except ValueError:
                continue
        else:
            raise Refused(f'{cell.coordinate} holds a date. Write it like 2026-12-31, or 14:30 for a time.')
        cell.number_format = look
    else:
        cell.value = text or None
        same = like is not None and like.data_type == 'f' and isinstance(like.value, str) and Translator(like.value, like.coordinate).translate_formula(cell.coordinate) == text
        if text.startswith('=') and not same:
            if sums.harmless(text):
                cell.value = sums.stored(text)
            else:
                cell.data_type = 's'            # a formula from somewhere else must not run


def excel_file(text, path):
    """A new sheet from lines with commas or tabs. The first line is the heading."""
    import openpyxl
    from openpyxl.styles import Font
    lines = text.strip().splitlines()
    book = openpyxl.Workbook()
    for r, row in enumerate(csv.reader(lines, delimiter='\t' if '\t' in lines[0] else ','), 1):
        for c, value in enumerate(row, 1):
            _put(book.active.cell(r, c), value.strip())
            if r == 1:
                book.active.cell(r, c).font = Font(bold=True)
    for column in book.active.columns:
        book.active.column_dimensions[column[0].column_letter].width = min(60, max(len(str(c.value or '')) for c in column) + 3)
    path.write_bytes(_saved(book))


LINE = re.compile(r"(?:'?(?P<sheet>[^'!=]+)'?!)?(?P<gone>delete )?(?:row (?P<row>\d{1,7})|(?P<cell>[A-Z]{1,3}[1-9]\d{0,6}))(?P<equals> *= ?(?P<value>.*))?", re.I)


def excel_change(raw, changes):
    """(the new file, what changed, whether anything that was there is replaced, what to say about results that are not there yet)"""
    from openpyxl.formula.translate import Translator
    file = _Excel(raw)
    if not file.book.worksheets:
        raise Refused('There is no sheet with cells in it.')
    notes, replaced, pending, touched, moved = [], False, [], set(), False

    def flush():
        """What was said so far goes into the file, before rows move or at the end."""
        file.write(pending)
        touched.update((c.parent.title, c.row, c.column) for c in pending)
        pending.clear()

    for line in filter(None, map(str.strip, changes.splitlines())):
        m = LINE.fullmatch(line)
        if not m or bool(m['gone']) == bool(m['equals']) or (m['gone'] and not m['row']) or m['row'] == '0':
            raise Refused(f'"{line[:200]}" is not clear. Nothing was changed. Write one per line: B5 = 1450, or row 7 = Taxi, 500 for a new row above row 7, or delete row 7.')
        book = file.book
        sheet = next((s for s in book.worksheets if s.title.casefold() == m['sheet'].strip().casefold()), None) if m['sheet'] else book.worksheets[0]
        if sheet is None:
            raise Refused(f'There is no sheet {m["sheet"]}. Nothing was changed. The sheets are: {", ".join(s.title for s in book.worksheets)}')
        if sheet.protection.sheet:
            raise Refused(f'The sheet {sheet.title} is locked against changes. Only the person can unlock it.')
        name, value = f'{sheet.title}!' if len(book.worksheets) > 1 else '', (m['value'] or '').strip()
        at = int(m['row'] or 0)
        if at:
            there = [_shown(c.value) for c in sheet[at]] if at <= sheet.max_row and sheet.max_row * sheet.max_column < 2e6 else [_shown(sheet._cells[k].value) for k in sorted(sheet._cells) if k[0] == at]
            if m['gone'] and not any(there):
                raise Refused(f'Row {at} is empty. Nothing was changed.')
            flush()
            gone, by = {k[1] for k in sheet._cells if k[0] == at}, -1 if m['gone'] else 1
            lost = file.move(sheet, at, by)
            touched = {(t, r + by * (r >= at), c) if t == sheet.title else (t, r, c) for t, r, c in touched if by > 0 or (t, r) != (sheet.title, at)} | lost
            file.load()
            sheet = file.book[sheet.title]
        if m['gone']:
            touched |= {(sheet.title, at, c) for c in gone}         # for sums of a whole column
            notes.append(f'{name}row {at} deleted: {" | ".join(there)}')
            replaced = True
        elif at:
            values = next(csv.reader([value], delimiter='\t' if '\t' in value else ',', skipinitialspace=True), [])
            above, below = ({c: sheet._cells[r, c] for r, c in sheet._cells if r == n} for n in (at - 1, at + 1))
            numbers = any(isinstance(c.value, (int, float, date)) or c.data_type == 'f' for c in above.values())      # a heading has none
            model = above if numbers or not any(c.value is not None for c in below.values()) else below
            row = []
            for c in range(1, max([len(values), *(k for k, x in model.items() if x.value is not None)]) + 1):
                cell, like, new = sheet.cell(at, c), model.get(c), values[c - 1].strip() if c <= len(values) else ''
                if not new and like is not None and like.data_type == 'f' and isinstance(like.value, str) and ':' not in like.value:
                    new = Translator(like.value, like.coordinate).translate_formula(cell.coordinate)
                if new and file.inside(sheet.title, at, c):
                    raise Refused(f'{cell.coordinate} would be inside a larger cell. Leave that column empty. Nothing was changed.')
                if new:
                    _put(cell, new, like)
                    pending.append(cell)
                row.append(sums.plain(_shown(cell.value)))
            touched |= {(sheet.title, at, c) for c in range(1, len(row) + 1)}
            notes.append(f'{name}new row {at}: {" | ".join(row)}')
        else:
            cell = sheet[m['cell'].upper()]
            if first := file.inside(sheet.title, cell.row, cell.column):
                raise Refused(f'{cell.coordinate} is part of a larger cell. Use {first}. Nothing was changed.')
            old, like = cell.value, None
            if old is None and not cell.has_style and cell.row > 2:         # the row above may be the heading
                like = sheet.cell(cell.row - 1, cell.column)
                cell._style = copy(like._style)
            left = sheet._cells.get((cell.row, cell.column - 1))
            if old is None and not cell.has_style and left is not None and isinstance(left.value, str) and left.data_type != 'f' and (left.font.b or left.fill.fill_type):
                cell._style = copy(left._style)                     # a new heading beside the others
            _put(cell, value, like)
            if cell.value == old:
                continue
            notes.append(f'{name}{cell.coordinate}: {_shown(old) or "empty"} -> {sums.plain(_shown(cell.value)) or "empty"}')
            replaced = replaced or old is not None
            pending += [cell] * (cell not in pending)
    if not notes:
        raise Refused('The file already says that. Nothing was changed.')
    flush()
    waiting = file.fill(file.known(), touched)
    some = ', '.join((f'{s}!' if len(file.book.worksheets) > 1 else '') + file.book[s]._cells[r, c].coordinate for s, r, c in waiting[:8])
    return file.raw(), '\n'.join(notes), replaced, waiting and (f'\nThe results of {some}{" and others" if len(waiting) > 8 else ""} wait until Excel or a similar program '
                                                                'opens the file: Finch cannot work them out for certain. The action google_sheets can often do it, and asks the person first.')
