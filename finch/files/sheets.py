"""Results that Finch cannot work out, from an empty Google sheet in the person's own browser. The person is asked every time.

Only the cells that these formulas use go to Google: no names of files or sheets, no other cells. They are laid out anew: column A has the results
as exact text, column B the formulas, then one block for every area they use. A formula that depends on where it stands, or that could load or send
something, never goes out. An answer that is not certain is not used.
"""
import csv
import io
import re

from openpyxl.formula.tokenizer import Tokenizer, TokenizerError
from openpyxl.utils import get_column_letter

from finch.files import office
from finch.files import sums
from finch.assistant import Refused

ADDRESS = 'https://docs.google.com/spreadsheets/create'
BROWSERS = ('edge', 'chrome', 'brave', 'vivaldi', 'opera')
PLACES = {'ROW', 'COLUMN', 'ADDRESS', 'OFFSET', 'INDIRECT', 'AREAS', 'SHEET', 'SHEETS', 'FORMULATEXT', 'RAND', 'RANDBETWEEN', 'RANDARRAY', 'TODAY', 'NOW', 'SUBTOTAL', 'AGGREGATE', 'DOLLAR'}
# These have another result elsewhere, tomorrow, where no rows are hidden or in an account of another country. The next ones differ from Excel if a number is missing.
FULL = {'SUMX2MY2', 'SUMX2PY2', 'SUMXMY2', 'DEVSQ', 'AVEDEV'}
CELLS = 20000
EXACT = '=IF(ISERROR({0}),"e"&ERROR.TYPE({0}),IF(ISNUMBER({0}),"n"&TEXT({0},"0.00000000000000E+00"),IF(ISLOGICAL({0}),"b"&IF({0},1,0),"t"&{0})))'


def _written(v):
    """A value as something to type into a cell that cannot be mistaken for something else."""
    if v is None:
        return ''
    if v == '':
        raise sums.Unsure('an empty text, which is 0 for Google and an error for Excel')
    if isinstance(v, sums.Wrong):
        raise sums.Unsure('an error in a cell')
    if isinstance(v, (bool, int, float)):
        return str(int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e15 else v).upper()
    text = str(v).replace('"', '""')
    return '="' + re.sub(r'[\x00-\x1f]', lambda m: f'"&CHAR({ord(m[0])})&"', text) + '"'


class Question:
    """What Google is asked about one Excel file."""

    def __init__(self, raw):
        self.file = office._Excel(raw)
        self.known = self.file.results()
        self.work = sums.Book(self.file.book, {at: v for at, v in self.known.items() if v is not None})
        missing = sorted(at for at, v in self.known.items() if v is None)
        if not missing:
            raise Refused('In this file no result is missing. There is nothing to ask Google.')
        self.formulas = {}
        for at in missing if self.file.book.epoch.year != 1904 else ():
            try:
                self.formulas[at] = self._split(at)
            except (sums.Unsure, sums.Bad, TokenizerError, RecursionError):
                continue
        while bad := [at for at, (_, areas) in self.formulas.items() if any(c not in self.formulas for a in areas.values() for c in self._cells(a) if self._open(c))]:
            for at in bad:
                del self.formulas[at]
        wanted = [at for at in self.formulas if self._hard(at)]
        for at in wanted:               # and what those need, if that is open too
            wanted += [c for a in self.formulas[at][1].values() for c in self._cells(a) if self._open(c) and c not in wanted]
        self.formulas = {at: self.formulas[at] for at in sorted(wanted)}
        self.text = self._laid_out() if self.formulas else ''
        if not self.formulas:
            raise Refused(f'The result of {self.names(missing)} is missing, but such a formula cannot go to Google Sheets: it loads something, depends on its place, or Google does not have it. Only Excel can work it out.')

    def names(self, some):
        several = len(self.file.book.worksheets) > 1
        return ', '.join((f'{s}!' if several else '') + f'{get_column_letter(c)}{r}' for s, r, c in some[:8]) + (f' and {len(some) - 8} more' if len(some) > 8 else '')

    def _hard(self, at):
        """Could Finch not do it either if it knew all the other missing results?"""
        self.trial = getattr(self, 'trial', None) or sums.Book(self.file.book, {k: 1.0 if v is None else v for k, v in self.known.items()})
        del self.trial.done[at]
        try:
            self.trial.read(at)
        except (sums.Unsure, RecursionError):
            return True
        except sums.Bad:
            pass
        finally:
            self.trial.done[at] = 1.0
        return False

    def _open(self, at):
        return at in self.known and self.known[at] is None

    def _split(self, at):
        """(the pieces of a formula, {number of a piece: the area it means})."""
        formula, areas = self.work.formulas[at], {}
        if formula.many:
            raise sums.Unsure('a formula for several cells')
        tokens = Tokenizer(sums.plain(str(formula)))
        if not any(t.type == 'FUNC' and t.subtype == 'OPEN' and t.value[:-1].upper() not in sums.KNOWN for t in tokens.items):
            raise sums.Unsure('Finch knows all of it, so this is one of the odd cases, where Google differs from Excel')
        for n, t in enumerate(tokens.items):
            if t.type == 'FUNC' and t.subtype == 'OPEN' and (t.value[:-1].upper() not in sums.SAFE or t.value[:-1].upper() in PLACES):
                raise sums.Unsure('not a formula for Google')
            if t.type in ('ARRAY', 'OPERATOR-INFIX') and t.value == ' ' or t.type == 'OPERAND' and t.subtype == 'ERROR':
                raise sums.Unsure('unusual')
            if t.type == 'OPERAND' and t.subtype == 'RANGE':
                area = self.work.place(t.value, at)
                if not isinstance(area, sums.Area):
                    raise sums.Unsure('a name that is not an area')
                bottom, right = self.work.last[area.sheet]
                areas[n] = area._replace(r2=min(area.r2, max(bottom, area.r1)), c2=min(area.c2, max(right, area.c1)))
        if sum((a.r2 - a.r1 + 1) * (a.c2 - a.c1 + 1) for a in areas.values()) > CELLS:
            raise sums.Unsure('too many cells')
        full = any(t.type == 'FUNC' and t.value[:-1].upper() in FULL for t in tokens.items)
        for a in areas.values():
            some = [self.work.read(c) for c in self._cells(a) if not self._open(c)]
            for v in some:
                _written(v)
            if full and (len(some) < (a.r2 - a.r1 + 1) * (a.c2 - a.c1 + 1) or any(isinstance(v, (str, bool)) for v in some)):
                raise sums.Unsure('a number is missing')
        return tokens, areas

    def _cells(self, a):
        return [(a.sheet, r, c) for r in range(a.r1, a.r2 + 1) for c in range(a.c1, a.c2 + 1) if (a.sheet, r, c) in self.work.cells]

    def _laid_out(self):
        rows = {at: n for n, at in enumerate(self.formulas, 2)}
        table, blocks, column = {(1, 1): '=IF(SUM(1.5,2.5)=4,"Finch","")'}, {}, 3
        for _, areas in self.formulas.values():
            for a in areas.values():
                if a not in blocks:
                    blocks[a] = column
                    for at in self._cells(a):
                        table[at[1] - a.r1 + 1, at[2] - a.c1 + column] = f'=$B${rows[at]}' if at in rows else _written(self.work.read(at))
                    column += a.c2 - a.c1 + 1
        self.sent = len({at for a in blocks for at in self._cells(a)})
        if len(table) > CELLS:
            raise Refused('These formulas need too many cells to send them to Google Sheets.')
        for at, (tokens, areas) in self.formulas.items():
            for n, a in areas.items():
                first, last = blocks[a], blocks[a] + a.c2 - a.c1
                where = f'${get_column_letter(first)}$1'
                tokens.items[n].value = where if a.r1 == a.r2 and first == last else f'{where}:${get_column_letter(last)}${a.r2 - a.r1 + 1}'
            formula = tokens.render()
            table[rows[at], 2] = f'=ARRAYFORMULA({formula[1:]})' if self.work.formulas[at].wide else formula
            table[rows[at], 1] = EXACT.format(f'B{rows[at]}')
        return '\n'.join('\t'.join(table.get((r, c), '') for c in range(1, column)) for r in range(1, max(r for r, _ in table) + 1))

    def example(self):
        """What goes out, for the person to see."""
        cells = dict.fromkeys(at for _, areas in self.formulas.values() for a in areas.values() for at in self._cells(a) if not self._open(at))
        some = [office._shown(self.file.book[s]._cells[r, c].value) if (s, r, c) not in self.work.formulas else office._shown(self.work.read((s, r, c))) for s, r, c in list(cells)[:12]]
        return ', '.join(some) + (f' and {len(cells) - 12} more' if len(cells) > 12 else '')

    @staticmethod
    def ready(text):
        """Has Google worked everything out?"""
        first = next(csv.reader(io.StringIO(text or ''), delimiter='\t'), [''])
        return bool(first) and 'Loading' not in text and first[0] not in ('', '=')

    def answers(self, text):
        """{(sheet, row, column): result}, only the certain ones."""
        lines = [row[0] if row else '' for row in csv.reader(io.StringIO(text or ''), delimiter='\t')]
        found = {}
        for at, said in zip(self.formulas, lines[1:] if lines[:1] == ['Finch'] else ()):
            kind, value = said[:1], said[1:]
            if kind == 'n':
                found[at] = int(float(value)) if float(value).is_integer() and abs(float(value)) < 1e15 else float(value)
            elif kind in ('b', 't'):
                found[at] = value == '1' if kind == 'b' else value.replace('\r\n', '\n')
            # else an error: Google has other ones than Excel, or it does not know the function
        return found

    def ask(self, desktop):
        """(the new file, what to say). The desktop puts the table into an empty Google sheet and brings back what it shows."""
        browser = next((a for a in desktop.apps() if any(b in a.casefold() for b in BROWSERS)), None)
        if browser is None:
            raise Refused('No browser is open. Open Edge or Chrome, where the person is signed in to Google, and try again.')
        try:
            found = self.answers(desktop.table(browser, ADDRESS, self.text, self.ready))
        except LookupError as e:
            raise Refused(f'Google Sheets could not be used: {e}. Nothing was changed.') from e
        if not found:
            raise Refused('Google Sheets gave no certain result. Nothing was changed.')
        before = {at for at, v in self.known.items() if v is not None}
        self.file.fill({at: v for at, v in self.known.items() if v is not None}, found, found)
        now = self.file.results()
        lines = [f'{self.names([at])} = {office._shown(office._as_seen(v, self.file.book[at[0]]._cells[at[1:]]))}' for at, v in sorted(now.items()) if v is not None and at not in before]
        left = [at for at, v in now.items() if v is None]
        return self.file.raw(), 'From Google Sheets, and what follows from it: ' + ', '.join(lines[:20]) + (f'. Still missing: {self.names(left)}' if left else '')
