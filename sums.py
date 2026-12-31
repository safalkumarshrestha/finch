"""Works out Excel formulas the way Excel does, for office.py. This PC may have no Excel, and a phone or a mail preview shows only saved results.

Whatever it is not sure of is left out, never guessed: Excel then works it out when it opens the file.

months_later, month_end, date_parts, work_days, work_day, proper, substitute, wildcard, pmt, fv, pv and nper were written by a free AI in the browser
(Step 3.7 Flash on Hugging Face) and tested here.
"""
import calendar
import functools
import math
import re
import statistics
import time
from collections import Counter
from datetime import date, datetime, time as clock, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal
from typing import NamedTuple

from openpyxl.formula.tokenizer import Tokenizer, TokenizerError
from openpyxl.styles.numbers import is_date_format
from openpyxl.utils import FORMULAE
from openpyxl.utils.cell import column_index_from_string, get_column_letter
from openpyxl.utils.datetime import from_excel, to_excel


class Unsure(Exception):
    """This is not worked out here."""


class Bad(Exception):
    """An error of Excel's own, such as #DIV/0!, on its way through a formula."""


class Wrong(str):
    """The same error as the value of a cell."""


class Formula(str):
    wide = many = False     # an array formula, and one that fills several cells


class Area(NamedTuple):
    sheet: str
    r1: int
    c1: int
    r2: int
    c2: int


ROWS, COLUMNS = 1048576, 16384
REF = re.compile(r'\$?([A-Z]{1,3})\$?([1-9]\d{0,6})(?::\$?([A-Z]{1,3})\$?([1-9]\d{0,6}))?', re.I)
NAME = re.compile(r'[^\W\d][\w.\\?]*')
ERRORS = {'#NULL!', '#DIV/0!', '#VALUE!', '#REF!', '#NAME?', '#NUM!', '#N/A'}


# Small helpers, each written by the AI in the browser

def months_later(day, n):
    """The date n months after day. If that month is shorter, its last day."""
    total = day.month - 1 + n
    year, month = day.year + total // 12, total % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def month_end(day, n):
    """The last day of the month that is n months after the month of day."""
    y, m = day.year + (day.month - 1 + n) // 12, (day.month - 1 + n) % 12 + 1
    return date(y, m, calendar.monthrange(y, m)[1])


def date_parts(start, end, unit):
    """Whole time between two dates. Y: complete years, M: complete months, D: days, YM: months without the years."""
    if unit == 'D':
        return (end - start).days
    years, months = end.year - start.year, end.month - start.month
    if end.day < start.day:
        months -= 1
    if months < 0:
        years -= 1
        months += 12
    return {'Y': years, 'M': years * 12 + months, 'YM': months}[unit]


def work_days(start, end, holidays=()):
    """How many days from start to end, both included, are Monday to Friday and not holidays."""
    if start > end:
        return -work_days(end, start, holidays)
    weekdays = sum(1 for i in range((end - start).days + 1) if (start + timedelta(days=i)).weekday() < 5)
    return weekdays - sum(1 for h in holidays if start <= h <= end and h.weekday() < 5)


def work_day(start, days, holidays=()):
    """The date that is this many working days after start."""
    current, step, count = start, 1 if days > 0 else -1, 0
    while count != days:
        current += timedelta(days=step)
        if current.weekday() < 5 and current not in holidays:
            count += step
    return current


def proper(text):
    """Every Word With A Capital."""
    result, letter = [], False
    for ch in text:
        result.append(ch if not ch.isalpha() else ch.lower() if letter else ch.upper())
        letter = ch.isalpha()
    return ''.join(result)


def substitute(text, old, new, which=None):
    """Replace old by new: every one, or only number which."""
    if not old:
        return text
    if which is None:
        return text.replace(old, new)
    pos = 0
    for _ in range(which):
        idx = text.find(old, pos)
        if idx == -1:
            return text
        pos = idx + len(old)
    return text[:idx] + new + text[idx + len(old):]


def wildcard(pattern):
    """An Excel pattern with * and ? as a regular expression."""
    result, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == '~' and pattern[i + 1:i + 2] in ('*', '?', '~'):
            result.append(re.escape(pattern[i + 1]))
            i += 1
        else:
            result.append('.*' if c == '*' else '.' if c == '?' else re.escape(c))
        i += 1
    return ''.join(result)


def pmt(rate, periods, now, later=0, begin=0):
    """The payment per period of a loan."""
    if rate == 0:
        return -(now + later) / periods
    factor = (1 + rate) ** periods
    return -(now + later / factor) / ((1 - 1 / factor) / rate * (1 + rate) ** begin)


def fv(rate, periods, payment, now=0, begin=0):
    """What savings or a loan are worth at the end."""
    if rate == 0:
        return -(now + payment * periods)
    return -(now * (1 + rate) ** periods + payment * (1 + rate * begin) * (((1 + rate) ** periods) - 1) / rate)


def pv(rate, periods, payment, later=0, begin=0):
    """What a row of equal payments is worth now."""
    if rate == 0:
        return -(payment * periods + later)
    factor = (1 + rate) ** -periods
    return -(payment * (1 - factor) / rate * (1 + rate * begin) + later * factor)


def nper(rate, payment, now, later=0, begin=0):
    """How many periods until a loan is paid."""
    if rate == 0:
        return -(now + later) / payment
    a = payment * (1 + rate * begin) / rate
    return math.log((a - later) / (a + now)) / math.log(1 + rate)


# What a value is

def _clean(x):
    """15 digits, as Excel keeps them, so .1+.2 is .3"""
    return float(f'{x:.15g}') if isinstance(x, float) else x


def general(x):
    if isinstance(x, bool):
        return str(x).upper()
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    text = f'{x:.15g}'
    if 'e' in text:
        text = f'{Decimal(text):f}'
        if len(text) > 20:
            raise Unsure('a very large or small number as text')
    return text


def num(v):
    if isinstance(v, Wrong):
        raise Bad(v)
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return v + 0
    text = v.strip()
    if m := re.fullmatch(r'([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d*)?(?:e[+-]?\d+)?)(%?)', text, re.I):
        try:
            n = float(m[1].replace(',', ''))
            return n / 100 if m[2] else int(n) if n == int(n) else n
        except ValueError:
            raise Bad('#VALUE!') from None
    if re.fullmatch(r'\d{4}-\d\d-\d\d', text):
        return to_excel(datetime.fromisoformat(text))
    if re.fullmatch(r"\d{1,4}[-/.]\d{1,2}([-/.]\d{1,4})?( \d.*)?|\d{1,2}:\d\d.*|([$€£₹]|rs) ?[-\d.,]+|(?=.*\d)(\d{1,2}[- ]?)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-, ]*[\d, ]*", text, re.I):
        raise Unsure('a date or money as text')         # depends on the country set in Windows
    raise Bad('#VALUE!')


def txt(v):
    if isinstance(v, Wrong):
        raise Bad(v)
    return '' if v is None else v if isinstance(v, str) else general(v)


def yes(v):
    if isinstance(v, str) and not isinstance(v, Wrong):
        if v.upper() in ('TRUE', 'FALSE'):
            return v.upper() == 'TRUE'
        raise Bad('#VALUE!')
    return bool(num(v))


def _date(v):
    n = num(v)
    if n < 0:
        raise Bad('#NUM!')
    if n < 61:
        raise Unsure('Excel counts the days before March 1900 in a way of its own')
    return from_excel(int(n)).date()


def compare(a, b):
    """-1, 0 or 1. Numbers come before texts, texts before TRUE and FALSE."""
    for v in (a, b):
        if isinstance(v, Wrong):
            raise Bad(v)
    empty = lambda v, other: v if v is not None else '' if isinstance(other, str) else False if isinstance(other, bool) else 0
    a, b = empty(a, b), empty(b, a)
    kind = lambda v: 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0
    if kind(a) != kind(b):
        return -1 if kind(a) < kind(b) else 1
    if isinstance(a, str):
        a, b = a.casefold(), b.casefold()
        if a != b and not (a + b).replace(' ', '').isalnum():
            return 2                    # different, but Excel has its own order for signs
    else:
        a, b = _clean(a), _clean(b)
    return (a > b) - (a < b)


def _ordered(a, b):
    c = compare(a, b)
    if c == 2:
        raise Unsure('the order of signs')
    return c


def criterion(want):
    """The rule of COUNTIF and SUMIF as a function of a value."""
    if isinstance(want, Wrong):
        return lambda v: v == want
    want = 0 if want is None else want
    sign, rest = ('=', want) if not isinstance(want, str) else re.fullmatch(r'(>=|<=|<>|>|<|=)?(.*)', want, re.S).groups()
    if rest == '':
        return {None: lambda v: v in (None, ''), '=': lambda v: v is None, '<>': lambda v: v is not None}.get(sign) or (lambda v: False)
    if isinstance(rest, str) and rest.upper() in ('TRUE', 'FALSE'):
        rest = rest.upper() == 'TRUE'
    elif isinstance(rest, str):
        try:
            rest = num(rest)
        except Bad:
            pass
    if isinstance(rest, str):
        if sign in (None, '=', '<>'):
            pattern = re.compile(wildcard(rest.casefold()), re.S)
            return lambda v: (isinstance(v, str) and not isinstance(v, Wrong) and bool(pattern.fullmatch(v.casefold()))) == (sign != '<>')
        same = lambda v: isinstance(v, str) and not isinstance(v, Wrong)
    elif isinstance(rest, bool):
        same = lambda v: isinstance(v, bool)
    else:
        same = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
        if sign in (None, '=', '<>'):
            def equal(v):
                try:
                    return not isinstance(v, bool) and v is not None and compare(num(v), rest) == 0
                except (Bad, Unsure):
                    return False
            return equal if sign != '<>' else lambda v: not equal(v)
    test = {'>': lambda c: c > 0, '<': lambda c: c < 0, '>=': lambda c: c >= 0, '<=': lambda c: c <= 0, '<>': lambda c: c != 0}.get(sign, lambda c: c == 0)
    return (lambda v: not (same(v) and compare(v, rest) == 0)) if sign == '<>' else lambda v: same(v) and test(_ordered(v, rest))


# The look of a number

def _brief(x):
    """A number in a cell without a format of its own: at most 11 signs."""
    a = abs(x)
    if a and (a >= 1e11 or a < 1e-9):
        n, power = f'{a:.5E}'.split('E')
        text = f"{n.rstrip('0').rstrip('.')}E{power}"
    else:
        text = f'{Decimal(repr(_clean(float(a)))).quantize(Decimal(1).scaleb(len(str(int(a))) - 10), ROUND_HALF_UP):f}'
        text = text.rstrip('0').rstrip('.') if '.' in text else text
        if len(general(x)) > 11 and 0 < a < 1e-4:
            raise Unsure('a very small number')
    return '-' * (x < 0) + text


def _sections(code):
    return re.findall(r'(?:"[^"]*"|\\.|\[[^\]]*\]|[^;"\\\[])+|(?<=;)(?=;|$)|^(?=;)', code)


def shown(value, code):
    """A value as Excel shows it with this number format."""
    if value is None:
        return ''
    if isinstance(value, (datetime, date, clock, timedelta)):
        value = to_excel(value)
    if isinstance(value, bool) and code.count(';') > 2:
        raise Unsure('a format for text')
    if isinstance(value, bool) or code in ('General', ''):
        return value if isinstance(value, str) else general(value) if isinstance(value, bool) else _brief(value)
    parts = _sections(code)
    if isinstance(value, str):
        if len(parts) > 3 or (len(parts) == 1 and '@' in code and code != '@'):
            raise Unsure('a format for text')
        return value
    if re.search(r'\[[<>=]', code) or not parts:
        raise Unsure('a format with conditions')
    if value < 0 and len(parts) > 1:
        part, value, minus = parts[1], -value, ''
    else:
        part, minus = parts[2] if value == 0 and len(parts) > 2 else parts[0], '-' if value < 0 else ''
        value = abs(value)
    if re.fullmatch(r'(\[[^\]]*\])*General', part):
        return minus + _brief(value)
    tokens = [m for m in re.findall(r'"[^"]*"|\\.|_.|\*.|\[[^\]]*\]|AM/PM|A/P|y+|m+|d+|h+|s+|[#0?][#0?,.]*|\.[#0?]+|.', part, re.I)]
    if is_date_format(part):
        return _shown_date(value, tokens)
    out, digits = [], 0
    percent = sum(t == '%' for t in tokens)
    for t in tokens:
        if t[0] == '"':
            out.append(t[1:-1])
        elif t[0] == '\\':
            out.append(t[1])
        elif t[0] in '_*':
            out.append(' ' if t[0] == '_' else '')
        elif t[0] == '[':
            out.append(t[2:-1].split('-')[0] if t[1] == '$' else '')
        elif t[0] in '#0?' or (t[0] == '.' and len(t) > 1):
            digits += 1
            if '?' in t or digits > 1:
                raise Unsure('a special number format')
            whole, dot, rest = t.partition('.')
            thousands = ',' in whole.rstrip(',')
            scale = len(t) - len(t.rstrip(',')) + (len(whole) - len(whole.rstrip(',')) if dot else 0)
            whole, rest = whole.replace(',', ''), rest.rstrip(',')
            n = Decimal(repr(_clean(float(value)))) * 100 ** percent / 1000 ** scale
            if n > 1e20:
                raise Unsure('a very large number')
            n = n.quantize(Decimal(1).scaleb(-len(rest)), ROUND_HALF_UP)
            left, _, right = f'{n:f}'.partition('.')
            right = right.rstrip('0').ljust(rest.count('0'), '0') if rest else ''
            left = left.lstrip('0').rjust(whole.count('0'), '0')
            if thousands:
                left = re.sub(r'(?<=\d)(?=(\d{3})+$)', ',', left)
            out.append(left + dot + right)
        elif t.isalpha() or t == '/':
            raise Unsure('a special number format')
        else:
            out.append(t)
    return minus + ''.join(out).strip()


def _shown_date(value, tokens):
    if value < 61 and not all(t[0] in 'hHsSmM:[] AaPp/.' for t in tokens):
        raise Unsure('an early date')
    seconds = round((value % 1) * 86400)
    when = from_excel(int(value)) if value >= 61 else datetime(1900, 1, 1)
    when = datetime(when.year, when.month, when.day) + timedelta(seconds=seconds)
    half = any(t.upper() in ('AM/PM', 'A/P') for t in tokens)
    out, time_parts = [], [n for n, t in enumerate(tokens) if t[0] in 'hHsS' or re.fullmatch(r'\[h+\]', t, re.I)]
    for n, t in enumerate(tokens):
        low = t.lower()
        near = [k for k in time_parts if k < n][-1:] and tokens[[k for k in time_parts if k < n][-1]].strip('[]').lower()[0] == 'h' or \
            [k for k in time_parts if k > n][:1] and tokens[[k for k in time_parts if k > n][0]].lower()[0] == 's'
        date_between = any(tokens[k][0] in 'dDyY' for k in range((max([k for k in time_parts if k < n] or [n])), n))
        if low in ('am/pm', 'a/p'):
            out.append(('AM' if when.hour < 12 else 'PM') if len(t) > 3 else t[0] if when.hour < 12 else t[2])
        elif t[0] == '"':
            out.append(t[1:-1])
        elif t[0] == '\\':
            out.append(t[1])
        elif re.fullmatch(r'\[h+\]', low):
            out.append(str(int(value * 24 + 1e-9)).rjust(len(t) - 2, '0'))
        elif t[0] == '[':
            if low[1:2] in ('m', 's'):
                raise Unsure('a special time format')
        elif low[0] == 'y':
            out.append(f'{when.year % 100:02}' if len(t) < 3 else str(when.year))
        elif low[0] == 'd':
            out.append(['', str(when.day), f'{when.day:02}', calendar.day_abbr[when.weekday()], calendar.day_name[when.weekday()]][min(len(t), 4)])
        elif low[0] == 'm' and near and len(t) < 3 and not date_between:
            out.append(f'{when.minute:0{len(t)}}')
        elif low[0] == 'm':
            out.append(['', str(when.month), f'{when.month:02}', calendar.month_abbr[when.month], calendar.month_name[when.month], calendar.month_name[when.month][0]][min(len(t), 5)])
        elif low[0] == 'h':
            hour = (when.hour % 12 or 12) if half else when.hour
            out.append(f'{hour:0{min(len(t), 2)}}')
        elif low[0] == 's':
            out.append(f'{when.second:0{min(len(t), 2)}}')
        elif t[0] in '_*#?0' or t == '@' or (t[0] == '.' and len(t) > 1) or value < 0:
            raise Unsure('a special date format')
        else:
            out.append(t)
    return ''.join(out).strip()


# Reading a formula

POWER = {'=': 1, '<>': 1, '<': 1, '>': 1, '<=': 1, '>=': 1, '&': 2, '+': 3, '-': 3, '*': 4, '/': 4, '^': 5, ' ': 8}


@functools.lru_cache(20000)
def parsed(text):
    """A formula as nested tuples. Unsure if it is not a whole formula."""
    try:
        items = Tokenizer(text).items
    except (TokenizerError, IndexError):
        raise Unsure(text) from None
    tokens = []
    for n, t in enumerate(items):
        if t.type != 'WHITE-SPACE':
            tokens.append((t.type, t.subtype, t.value))
        elif tokens and n + 1 < len(items) and (tokens[-1][0] == 'OPERAND' or tokens[-1][1] == 'CLOSE') and (items[n + 1].type == 'OPERAND' or items[n + 1].subtype == 'OPEN'):
            tokens.append(('OPERATOR-INFIX', '', ' '))
    at = 0

    def peek():
        return tokens[at] if at < len(tokens) else ('END', '', '')

    def take():
        nonlocal at
        at += 1
        return tokens[at - 1] if at <= len(tokens) else ('END', '', '')

    def expression(power=1):
        left = unary()
        while peek()[0] == 'OPERATOR-INFIX' and POWER.get(peek()[2], 0) >= power:
            sign = take()[2]
            left = ('op', sign, left, expression(POWER[sign] + 1))
        return left

    def unary():
        if peek()[0] == 'OPERATOR-PREFIX':
            sign, inside = take()[2], unary()
            return ('neg', inside) if sign == '-' else ('plus', inside)
        left = primary()
        while peek()[0] == 'OPERATOR-POSTFIX':
            take()
            left = ('percent', left)
        return left

    def primary():
        kind, more, value = take()
        if kind == 'OPERAND':
            if more == 'NUMBER':
                n = float(value)
                return 'value', int(n) if n == int(n) else n
            if more == 'TEXT':
                return 'value', value[1:-1].replace('""', '"')
            if more == 'LOGICAL':
                return 'value', value.upper() == 'TRUE'
            if more == 'ERROR':
                return 'error', value.upper()
            return 'ref', value
        if kind == 'PAREN' and more == 'OPEN':
            inside = expression()
            if take()[:2] != ('PAREN', 'CLOSE'):
                raise Unsure(text)
            return inside
        if kind == 'FUNC' and more == 'OPEN':
            args = []
            while True:
                args.append(None if peek()[0] == 'SEP' or peek()[1] == 'CLOSE' else expression())
                kind, more, sign = take()
                if (kind, more) == ('FUNC', 'CLOSE'):
                    break
                if (kind, more) != ('SEP', 'ARG'):
                    raise Unsure(text)
            return 'call', plain(value[:-1].upper()), tuple(args) if args != [None] else ()
        if kind == 'ARRAY' and more == 'OPEN':
            rows = [[]]
            while True:
                part = unary()
                rows[-1].append(-part[1][1] if part[0] == 'neg' else part[1])
                kind, more, sign = take()
                if (kind, more) == ('ARRAY', 'CLOSE'):
                    return 'array', tuple(map(tuple, rows))
                if kind != 'SEP':
                    raise Unsure(text)
                if more == 'ROW':
                    rows.append([])
        raise Unsure(text)

    try:
        whole = expression()
    except (ValueError, TypeError, RecursionError):
        raise Unsure(text) from None
    if at != len(tokens):
        raise Unsure(text)
    return whole


def plain(text):
    """A formula without the marks that Excel puts before the names of newer functions."""
    return re.sub(r'_xlfn\.(_xlws\.)?', '', text, flags=re.I)


NEWER = {'IFS', 'SWITCH', 'IFNA', 'XOR', 'CONCAT', 'TEXTJOIN', 'MAXIFS', 'MINIFS', 'XLOOKUP', 'DAYS', 'CEILING.MATH', 'FLOOR.MATH', 'STDEV.S', 'STDEV.P', 'VAR.S', 'VAR.P', 'MODE.SNGL', 'RANK.EQ'}

# What Finch may write into a file, also when only Excel or Google Sheets can work it out. HYPERLINK, CALL and the like reach out of the file.
SAFE = frozenset(FORMULAE) - {'HYPERLINK', 'CALL', 'REGISTER.ID', 'SQL.REQUEST', 'RTD', 'INFO', 'CELL', 'GETPIVOTDATA', 'EUROCONVERT'} - {f for f in FORMULAE if f.startswith('CUBE')} | NEWER


def stored(text):
    """The formula as it must be in the file: without its mark Excel would not know a newer function."""
    try:
        tokens = Tokenizer(text)
    except (TokenizerError, IndexError):
        return text
    for t in tokens.items:
        if t.type == 'FUNC' and t.subtype == 'OPEN' and t.value[:-1].upper() in NEWER:
            t.value = '_xlfn.' + t.value.upper()
    return tokens.render()


def harmless(text):
    """May this be written as a formula? Only known functions, on cells of this file: nothing that reaches other files, programs or the internet."""
    def fine(node):
        kind = node[0]
        if kind == 'ref':
            sheet, _, ref = node[1].rpartition('!')
            return not re.search(r'[\[\]|\\/:*?]', sheet) and bool(REF.fullmatch(ref) or re.fullmatch(r'\$?[A-Z]{1,3}:\$?[A-Z]{1,3}|\$?\d+:\$?\d+', ref, re.I) or NAME.fullmatch(re.sub(r'\[[^|]*\]$', '', ref)))
        if kind == 'call':
            return (node[1] in KNOWN or node[1] in SAFE) and all(a is None or fine(a) for a in node[2])
        if kind == 'op':
            return node[1] != ' ' and fine(node[2]) and fine(node[3])
        return kind in ('value', 'array') or (kind in ('neg', 'plus', 'percent') and fine(node[1]))
    try:
        return text.startswith('=') and fine(parsed(text))
    except Unsure:
        return False


# Working it out

class Book:
    """The cells of a workbook, and the results of its formulas as they are found. known: results that are right already."""

    def __init__(self, book, known={}, today=None, seconds=5):
        self.now, self.until, self.epoch = today or datetime.now(), time.monotonic() + seconds, book.epoch
        self.titles = {s.title.casefold(): s.title for s in book.worksheets}
        self.cells, self.hidden, self.last, self.tables, self.names = {}, set(), {}, {}, {}
        for s in book.worksheets:
            r = c = 1
            for at, cell in s._cells.items():
                if (value := self._value(cell)) is not None:
                    self.cells[(s.title, *at)] = value
                    r, c = max(r, at[0]), max(c, at[1])
            self.last[s.title] = r, c
            self.hidden |= {(s.title, n) for n, d in s.row_dimensions.items() if d.hidden}
            for t in s.tables.values():
                self.tables[t.displayName.casefold()] = s.title, t
            self.names.update({(s.title, n.casefold()): d.attr_text for n, d in s.defined_names.items()})
        self.names.update({('', n.casefold()): d.attr_text for n, d in book.defined_names.items()})
        self.seen = {}
        self.formulas = {at: v for at, v in self.cells.items() if isinstance(v, Formula)}
        self.done, self.busy, self.unsure = {}, set(), {}
        self.done = {at: self._plain(v) for at, v in known.items() if v is not None}

    def _plain(self, v):
        if isinstance(v, (datetime, date, clock, timedelta)):
            return to_excel(v, self.epoch)
        if isinstance(v, str):
            return Wrong(v) if v in ERRORS else str(v)
        return v

    def _value(self, cell):
        v = cell.value
        if cell.data_type == 'f':
            text = v if isinstance(v, str) else getattr(v, 'text', None)
            f = Formula(text if isinstance(text, str) and text.startswith('=') else f'={text}' if text else '=?')
            f.wide = not isinstance(v, str)
            f.many = f.wide and re.fullmatch(r'(\w+)(:\1)?', getattr(v, 'ref', None) or '') is None
            return f
        return self._plain(str(v) if isinstance(v, list) else v)

    def read(self, at):
        if at in self.done:
            return self.done[at]
        v = self.cells.get(at)
        if not isinstance(v, Formula):
            return v
        if v.many or at in self.busy or at in self.unsure or time.monotonic() > self.until:
            raise Unsure('a circle, many cells at once, or no time left')
        self.busy.add(at)
        try:
            v = self.single(self.run(parsed(v), at, v.wide), at)
            v = 0 if v is None else _clean(v)
            if isinstance(v, float):
                if math.isinf(v) or math.isnan(v):
                    raise Bad('#NUM!')
                v = int(v) if v == int(v) and abs(v) < 1e15 else v
        except Bad as e:
            v = Wrong(e.args[0])
        except RecursionError:
            raise
        except Exception as e:          # wrong numbers of inputs, dates that do not exist
            self.unsure[at] = str(e)
            raise Unsure(str(e)) from None
        finally:
            self.busy.discard(at)
        self.done[at] = v
        return v

    # Places

    def place(self, text, at):
        """What A1:B2, a name or a part of a table stands for: an Area, or the value of a name."""
        sheet, mark, ref = text.rpartition('!')
        home = at[0]
        if mark:
            home = self.titles.get(sheet.strip("'").replace("''", "'").casefold())
            if home is None:
                raise Unsure('another file or several sheets')
        if ref == '#REF!':
            raise Bad('#REF!')
        if m := REF.fullmatch(ref):
            c1, r1 = column_index_from_string(m[1]), int(m[2])
            c2, r2 = (column_index_from_string(m[3]), int(m[4])) if m[3] else (c1, r1)
            return Area(home, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))
        if m := re.fullmatch(r'\$?([A-Z]{1,3}):\$?([A-Z]{1,3})', ref, re.I):
            return Area(home, 1, column_index_from_string(m[1]), ROWS, column_index_from_string(m[2]))
        if m := re.fullmatch(r'\$?(\d+):\$?(\d+)', ref):
            return Area(home, int(m[1]), 1, int(m[2]), COLUMNS)
        if ref.endswith(']'):
            return self._part(ref, at)
        meaning = self.names.get((home, ref.casefold()), self.names.get(('', ref.casefold())))
        if meaning is None:
            if ref.casefold() in self.tables:
                return self._part(ref + '[]', at)
            raise Unsure(f'no name {ref}')
        node = parsed('=' + meaning.lstrip('='))
        for r in _refs(node):
            if (m := REF.fullmatch(r.rpartition('!')[2])) and '$' not in m[0]:
                raise Unsure('a name that depends on the place')
        return self.run(node, at, False)

    def _part(self, ref, at):
        name, _, inside = ref[:-1].partition('[')
        if not name:                    # "[Income]" in the table itself, as in its total row
            name = next((n for n, (s, t) in self.tables.items() if s == at[0] and len(at) > 2 and (a := self.place(t.ref, (s,))).r1 <= at[1] <= a.r2 and a.c1 <= at[2] <= a.c2), '')
        if name.casefold() not in self.tables or "'" in inside:
            raise Unsure('an unknown table')
        sheet, table = self.tables[name.casefold()]
        area = self.place(table.ref, (sheet,))
        parts = re.findall(r'\[([^\[\]]*)\]', inside) or [inside]
        columns = {c.name.casefold(): n for n, c in enumerate(table.tableColumns)}
        if not columns:                 # a table that openpyxl has just made
            columns = {str(self.cells.get((sheet, area.r1, c), '')).casefold(): c - area.c1 for c in range(area.c1, area.c2 + 1)}
        top, bottom = area.r1 + (table.headerRowCount != 0), area.r2 - (table.totalsRowCount or 0)
        kinds, some = [p.casefold() for p in parts if p.startswith('#')], [p.casefold() for p in parts if p and not p.startswith('#')]
        if any(p not in columns for p in some) or len(kinds) > 1:
            raise Unsure('an unknown column')
        where = {'#all': (area.r1, area.r2), '#headers': (area.r1, area.r1), '#totals': (area.r2, area.r2), '#this row': (at[1], at[1])}.get(kinds[0] if kinds else '', (top, bottom))
        if kinds == ['#this row'] and not (sheet == at[0] and top <= at[1] <= bottom):
            raise Bad('#VALUE!')
        c1, c2 = (area.c1 + min(columns[p] for p in some), area.c1 + max(columns[p] for p in some)) if some else (area.c1, area.c2)
        return Area(sheet, where[0], c1, where[1], c2)

    def needs(self, at):
        """The areas that a formula looks at, or None if that is not certain."""
        found = []

        def walk(node):
            if node[0] == 'call' and node[1] in ('OFFSET', 'INDIRECT'):
                raise Unsure('it depends')
            if node[0] == 'ref':
                name = node[1].rpartition('!')[2].casefold()
                meaning = self.names.get((at[0], name), self.names.get(('', name)))
                if meaning is not None:
                    walk(parsed('=' + meaning.lstrip('=')))
                else:
                    try:
                        found.append(self.place(node[1], at))
                    except Bad:
                        pass
            for part in node[2] if node[0] == 'call' else node[1:] if node[0] in ('op', 'neg', 'plus', 'percent') else ():
                if isinstance(part, tuple):
                    walk(part)
        try:
            walk(parsed(self.formulas[at]))
        except (Unsure, RecursionError):
            return None
        return found

    def values(self, x):
        """All that is in an area or a list, without empty cells."""
        if not isinstance(x, Area):
            yield from (v for row in x for v in row if v is not None)
        elif (x.r2 - x.r1 + 1) * (x.c2 - x.c1 + 1) <= len(self.cells):
            for r in range(x.r1, x.r2 + 1):
                for c in range(x.c1, x.c2 + 1):
                    if (x.sheet, r, c) in self.cells:
                        yield self.read((x.sheet, r, c))
        else:
            for at in [k for k in self.cells if k[0] == x.sheet and x.r1 <= k[1] <= x.r2 and x.c1 <= k[2] <= x.c2]:
                yield self.read(at)

    def rows(self, x):
        """An area as lists. Whole columns end at the last used row."""
        if not isinstance(x, Area):
            return x if isinstance(x, list) else [[x]]
        last = max(self.last[x.sheet][0], x.r1)
        wide = max(self.last[x.sheet][1], x.c1) if x.c2 == COLUMNS else x.c2
        r2 = min(x.r2, last)
        if (r2 - x.r1 + 1) * (wide - x.c1 + 1) > 5e5:
            raise Unsure('too large')
        if x not in self.seen:
            self.seen[x] = [[self.read((x.sheet, r, c)) for c in range(x.c1, wide + 1)] for r in range(x.r1, r2 + 1)]
        return self.seen[x]

    def single(self, x, at):
        """One value. Of a column, the one in the same row as the formula."""
        if isinstance(x, list):
            return x[0][0]
        if not isinstance(x, Area):
            return x
        if x.r1 == x.r2 and x.c1 == x.c2:
            return self.read((x.sheet, x.r1, x.c1))
        if x.c1 == x.c2 and x.r1 <= at[1] <= x.r2:
            return self.read((x.sheet, at[1], x.c1))
        if x.r1 == x.r2 and x.c1 <= at[2] <= x.c2:
            return self.read((x.sheet, x.r1, at[2]))
        raise Bad('#VALUE!')

    def apply(self, work, args, at, wide):
        """Work on single values, or on each one of a list where a formula works on lists."""
        many = [isinstance(a, list) or (wide and isinstance(a, Area) and (a.r1, a.c1) != (a.r2, a.c2)) for a in args]
        if not any(many):
            return work(*(self.single(a, at) for a in args))
        tables = [self.rows(a) if m else [[self.single(a, at)]] for a, m in zip(args, many)]
        height, width = max(map(len, tables)), max(len(t[0]) for t in tables)

        def one(r, c):
            try:
                picked = []
                for t in tables:
                    row = t[0] if len(t) == 1 else t[r] if r < len(t) else None
                    if row is None or (len(row) > 1 and c >= len(row)):
                        raise Bad('#N/A')
                    picked.append(row[0] if len(row) == 1 else row[c])
                return work(*picked)
            except Bad as e:
                return Wrong(e.args[0])
        return [[one(r, c) for c in range(width)] for r in range(height)]

    def run(self, node, at, wide):
        if time.monotonic() > self.until:
            raise Unsure('no time left')
        kind = node[0]
        if kind == 'value':
            return node[1]
        if kind == 'ref':
            return self.place(node[1], at)
        if kind == 'error':
            return Wrong(node[1])
        if kind == 'array':
            return [list(row) for row in node[1]]
        if kind == 'plus':
            return self.run(node[1], at, wide)
        if kind == 'neg':
            return self.apply(lambda v: -num(v), [self.run(node[1], at, wide)], at, wide)
        if kind == 'percent':
            return self.apply(lambda v: num(v) / 100, [self.run(node[1], at, wide)], at, wide)
        if kind == 'op':
            a, b = self.run(node[2], at, wide), self.run(node[3], at, wide)
            if node[1] == ' ':
                if not (isinstance(a, Area) and isinstance(b, Area) and a.sheet == b.sheet):
                    raise Unsure('what two areas share')
                both = Area(a.sheet, max(a.r1, b.r1), max(a.c1, b.c1), min(a.r2, b.r2), min(a.c2, b.c2))
                if both.r1 > both.r2 or both.c1 > both.c2:
                    raise Bad('#NULL!')
                return both
            return self.apply(SIGNS[node[1]], [a, b], at, wide)
        name, nodes = node[1:]
        if self.epoch.year != 1899 and name in DATED:
            raise Unsure('days that are counted from 1904')         # ponytail: dates in files from old Macs are left to Excel
        if name in LAZY:
            return LAZY[name](self, nodes, at, wide)
        if name in EACH:
            kinds, work = EACH[name]
            if len(nodes) > len(kinds):
                raise Unsure('too many inputs')
            args = [None if n is None else self.run(n, at, wide) for n in nodes]
            return self.apply(lambda *some: _out(work(*(TAKE[k](v) for k, v in zip(kinds, some)))), args, at, wide)
        if name in ALL:
            wide = wide or name in ('SUMPRODUCT', 'LOOKUP')
            args = [None if n is None else self.run(n, at, wide) for n in nodes]
            alone = [n for n in range(len(args)) if n in ALONE.get(name, ())]
            return self.apply(lambda *some: _out(ALL[name](self, *(some[alone.index(n)] if n in alone else a for n, a in enumerate(args)))), [args[n] for n in alone], at, wide)
        raise Unsure(f'{name} is not known here')

    # For the functions below

    def numbers(self, args, texts=False):
        """The numbers in these inputs. In cells, texts and TRUE do not count."""
        for a in args:
            if isinstance(a, (Area, list)):
                for v in self.values(a):
                    if isinstance(v, Wrong):
                        raise Bad(v)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        yield v
            else:
                yield num(a)

    def where(self, pairs):
        """The places in the first area for which every (area, wanted) fits, counted from 0, and how many empty places beyond the used rows fit too."""
        areas = [a for a, _ in pairs]
        if not all(isinstance(a, Area) for a in areas):
            raise Unsure('a list instead of cells')
        size = {(a.r2 - a.r1, a.c2 - a.c1) for a in areas}
        if len(size) > 1:
            raise Bad('#VALUE!')
        height, width = size.pop()
        used = min(height + 1, max(max(self.last[a.sheet][0] - a.r1 + 1, 1) for a in areas))
        broad = min(width + 1, max(max(self.last[a.sheet][1] - a.c1 + 1, 1) for a in areas))
        if used * broad > 5e5:
            raise Unsure('too large')
        tests = [(a, criterion(w)) for a, w in pairs]
        hits = [(r, c) for r in range(used) for c in range(broad) if all(t(self.read((a.sheet, a.r1 + r, a.c1 + c))) for a, t in tests)]
        rest = (height + 1) * (width + 1) - used * broad
        return hits, rest if rest and all(t(None) for _, t in tests) else 0

    def picked(self, area, pairs):
        """The numbers of an area for which every pair fits."""
        found = []
        for r, c in self.where(pairs)[0]:
            v = self.read((area.sheet, area.r1 + r, area.c1 + c))
            if isinstance(v, Wrong):
                raise Bad(v)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                found.append(v)
        return found


def _refs(node):
    if node[0] == 'ref':
        yield node[1]
    for part in node[1:]:
        if isinstance(part, tuple):
            for p in (part if node[0] == 'call' else (part,)):
                if isinstance(p, tuple) and p and isinstance(p[0], str):
                    yield from _refs(p)


def _out(v):
    return to_excel(v) if isinstance(v, (datetime, date)) else v


def _divide(a, b):
    if b == 0:
        raise Bad('#DIV/0!')
    return a / b


def _add(a, b):
    total = a + b
    return 0 if total and abs(total) < 1e-15 * max(abs(a), abs(b)) else total       # Excel does the same with what is left of .5-.4-.1


def _power(a, b):
    if a == 0 and b == 0:
        raise Bad('#NUM!')
    if a == 0 and b < 0:
        raise Bad('#DIV/0!')
    v = a ** b
    if isinstance(v, complex):
        raise Bad('#NUM!')
    return v


def _numbers(work):
    return lambda a, b: work(num(a), num(b))


SIGNS = {'+': _numbers(_add), '-': _numbers(lambda a, b: _add(a, -b)), '*': _numbers(lambda a, b: a * b), '/': _numbers(_divide), '^': _numbers(_power), '&': lambda a, b: txt(a) + txt(b),
         '=': lambda a, b: compare(a, b) == 0, '<>': lambda a, b: compare(a, b) != 0, '<': lambda a, b: _ordered(a, b) < 0, '>': lambda a, b: _ordered(a, b) > 0,
         '<=': lambda a, b: _ordered(a, b) <= 0, '>=': lambda a, b: _ordered(a, b) >= 0}


def _round(x, places, way):
    if abs(places) > 20:
        raise Unsure('so many places')
    return float(Decimal(repr(_clean(float(x)))).quantize(Decimal(1).scaleb(-places), way))


def _step(x, step, way):
    """The multiple of step next to x."""
    if step == 0:
        return 0
    if x > 0 > step:
        raise Bad('#NUM!')
    return float(way(Decimal(repr(_clean(float(x / step))))) * Decimal(repr(step)))


def _must(fine, code='#NUM!'):
    if not fine:
        raise Bad(code)


def _found(place):
    _must(place >= 0, '#VALUE!')
    return place + 1


def _search(want, text, start=1):
    m = re.compile(wildcard(want.casefold()), re.S).search(text.casefold(), start - 1)
    return _found(m.start() if m else -1)


def _log(x, base=10):
    _must(x > 0 and base > 0)
    return _divide(math.log(x), math.log(base)) if base != 10 else math.log10(x)


def _interest(rate, period, periods, now, later=0, begin=0):
    _must(1 <= period <= periods)
    if begin:
        raise Unsure('payments at the start')
    return fv(rate, period - 1, pmt(rate, periods, now, later), now) * rate


def _date_of(y, m, d):
    y += 1900 if y < 1900 else 0
    return months_later(date(y, 1, 1), m - 1) + timedelta(days=d - 1)


def _weekday(day, kind=1):
    n = day.weekday()                   # Monday is 0
    if kind not in (1, 2, 3):
        raise Unsure('another first day of the week')
    return {1: (n + 1) % 7 + 1, 2: n + 1, 3: n}[kind]


def _between(a, b, unit):
    _must(a <= b)
    if unit.upper() not in ('Y', 'M', 'D', 'YM'):
        raise Unsure('another unit')
    return date_parts(a, b, unit.upper())


def _clock(v):
    return round((num(v) % 1) * 86400) % 86400


def _whole(v):
    return math.floor(num(v))


# How an input is taken: a number, a whole number, a text, yes or no, a date, a time in seconds, anything
TAKE = dict(n=num, i=lambda v: int(num(v)), t=txt, b=yes, d=_date, s=_clock, v=lambda v: v)
EACH = {
    'ABS': ('n', abs), 'INT': ('n', lambda x: math.floor(_clean(x))), 'SIGN': ('n', lambda x: (x > 0) - (x < 0)), 'SQRT': ('n', lambda x: _must(x >= 0) or math.sqrt(x)), 'EXP': ('n', math.exp),
    'LN': ('n', lambda x: _must(x > 0) or math.log(x)), 'LOG': ('nn', _log), 'LOG10': ('n', _log), 'PI': ('', lambda: math.pi), 'POWER': ('nn', _power), 'MOD': ('nn', lambda a, b: _must(b, '#DIV/0!') or _add(a, -b * math.floor(_clean(a / b)))),
    'QUOTIENT': ('nn', lambda a, b: math.trunc(_divide(a, b))), 'RADIANS': ('n', math.radians), 'DEGREES': ('n', math.degrees), 'SIN': ('n', math.sin), 'COS': ('n', math.cos), 'TAN': ('n', math.tan),
    'ASIN': ('n', lambda x: _must(abs(x) <= 1) or math.asin(x)), 'ACOS': ('n', lambda x: _must(abs(x) <= 1) or math.acos(x)), 'ATAN': ('n', math.atan), 'ATAN2': ('nn', lambda x, y: _must(x or y, '#DIV/0!') or math.atan2(y, x)),
    'SINH': ('n', math.sinh), 'COSH': ('n', math.cosh), 'TANH': ('n', math.tanh), 'FACT': ('i', lambda n: _must(0 <= n <= 170) or math.factorial(n)), 'COMBIN': ('ii', lambda n, k: _must(0 <= k <= n) or math.comb(n, k)),
    'ROUND': ('ni', lambda x, n=0: _round(x, n, ROUND_HALF_UP)), 'ROUNDUP': ('ni', lambda x, n=0: _round(x, n, ROUND_UP)), 'ROUNDDOWN': ('ni', lambda x, n=0: _round(x, n, ROUND_DOWN)), 'TRUNC': ('ni', lambda x, n=0: _round(x, n, ROUND_DOWN)),
    'CEILING': ('nn', lambda x, s: _step(x, s, math.ceil)), 'FLOOR': ('nn', lambda x, s: _must(s or not x, '#DIV/0!') or _step(x, s, math.floor)),
    'CEILING.MATH': ('nn', lambda x, s=1: _step(x, abs(s), math.ceil)), 'FLOOR.MATH': ('nn', lambda x, s=1: _step(x, abs(s), math.floor)),
    'MROUND': ('nn', lambda x, s: _must(x * s >= 0) or _step(x, s, lambda q: (abs(q) + Decimal('.5')) // 1)),
    'EVEN': ('n', lambda x: math.copysign(2 * math.ceil(abs(x) / 2), x)), 'ODD': ('n', lambda x: math.copysign(2 * math.ceil((max(abs(x), 1) - 1) / 2) + 1, x or 1)),
    'TRUE': ('', lambda: True), 'FALSE': ('', lambda: False), 'NA': ('', lambda: _must(False, '#N/A')), 'NOT': ('b', lambda x: not x),
    'ISEVEN': ('i', lambda n: n % 2 == 0), 'ISODD': ('i', lambda n: n % 2 == 1), 'N': ('v', lambda v: num(v) if not isinstance(v, str) or isinstance(v, Wrong) else 0), 'T': ('v', lambda v: txt(v) if isinstance(v, str) else ''),
    'LEFT': ('ti', lambda t, n=1: _must(n >= 0, '#VALUE!') or t[:n]), 'RIGHT': ('ti', lambda t, n=1: _must(n >= 0, '#VALUE!') or t[len(t) - min(n, len(t)):]), 'MID': ('tii', lambda t, a, n: _must(a > 0 and n >= 0, '#VALUE!') or t[a - 1:a - 1 + n]),
    'LEN': ('t', len), 'UPPER': ('t', str.upper), 'LOWER': ('t', str.lower), 'PROPER': ('t', proper), 'TRIM': ('t', lambda t: re.sub(' +', ' ', t).strip(' ')), 'EXACT': ('tt', lambda a, b: a == b),
    'REPT': ('ti', lambda t, n: _must(n >= 0 and n * len(t) < 32768, '#VALUE!') or t * n), 'SUBSTITUTE': ('ttti', lambda t, a, b, n=None: _must(n is None or n > 0, '#VALUE!') or substitute(t, a, b, n)),
    'REPLACE': ('tiit', lambda t, a, n, new: _must(a > 0 and n >= 0, '#VALUE!') or t[:a - 1] + new + t[a - 1 + n:]), 'FIND': ('tti', lambda a, t, n=1: _must(n > 0, '#VALUE!') or _found(t.find(a, n - 1))), 'SEARCH': ('tti', _search),
    'VALUE': ('v', num), 'TEXT': ('vt', lambda v, code: (_must(not isinstance(v, Wrong), v), shown(v if v is not None else 0, code))[1]), 'CHAR': ('i', lambda n: _must(0 < n < 256, '#VALUE!') or bytes([n]).decode('cp1252')), 'CODE': ('t', lambda t: _must(t, '#VALUE!') or t[0].encode('cp1252')[0]),
    'DATE': ('iii', _date_of), 'YEAR': ('d', lambda d: d.year), 'MONTH': ('d', lambda d: d.month), 'DAY': ('d', lambda d: d.day), 'WEEKDAY': ('di', _weekday), 'EDATE': ('di', months_later), 'EOMONTH': ('di', month_end),
    'DAYS': ('nn', lambda a, b: math.floor(a) - math.floor(b)), 'DATEDIF': ('ddt', _between), 'DATEVALUE': ('t', lambda t: math.floor(num(t)) if re.fullmatch(r'\d{4}-\d\d-\d\d', t) else _unsure()), 'HOUR': ('s', lambda s: s // 3600),
    'MINUTE': ('s', lambda s: s // 60 % 60), 'SECOND': ('s', lambda s: s % 60), 'TIME': ('iii', lambda h, m, s: (h * 3600 + m * 60 + s) / 86400 % 1),
    'PMT': ('nnnnn', lambda r, n, *more: _must(n) or pmt(r, n, *more)), 'FV': ('nnnnn', fv), 'PV': ('nnnnn', pv), 'NPER': ('nnnnn', lambda r, p, *more: _must(p) or nper(r, p, *more)),
    'IPMT': ('nnnnnn', _interest), 'PPMT': ('nnnnnn', lambda r, k, n, now, later=0, begin=0: pmt(r, n, now, later, begin) - _interest(r, k, n, now, later, begin)),
}


def _unsure(*_):
    raise Unsure('not worked out here')


# Functions that look at whole lists

def _nth(book, x, n, back):
    some, n = sorted(book.numbers([x]), reverse=back), math.ceil(num(n))
    _must(1 <= n <= len(some))
    return some[n - 1]


def _rank(book, x, some, up=0):
    x, some = num(x), [_clean(v) for v in book.numbers([some])]
    _must(_clean(x) in some, '#N/A')
    return 1 + sum(v < _clean(x) if num(up) else v > _clean(x) for v in some)


def _spread(work, least):
    def of(book, *args):
        some = [float(v) for v in book.numbers(args)]
        _must(len(some) >= least, '#DIV/0!')
        return work(some)
    return of


def _mode(book, *args):
    counted = Counter(book.numbers(args)).most_common(1)
    _must(counted and counted[0][1] > 1, '#N/A')
    return counted[0][0]


def _average(some):
    _must(some, '#DIV/0!')
    return math.fsum(some) / len(some)


def _total(some):
    return math.fsum(some) if any(isinstance(v, float) for v in some) else sum(some)


def _product(book, *args):
    tables = [book.rows(a) for a in args]
    if len({(len(t), len(t[0])) for t in tables}) > 1:
        if all(isinstance(a, Area) for a in args) and len({(a.r2 - a.r1, a.c2 - a.c1) for a in args}) == 1:
            raise Unsure('whole columns on two sheets')
        raise Bad('#VALUE!')
    total = []
    for rows in zip(*tables):
        for some in zip(*rows):
            for v in some:
                if isinstance(v, Wrong):
                    raise Bad(v)
            total.append(math.prod(v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0 for v in some))
    return _total(total)


def _all(book, args):
    found = []
    for a in args:
        if isinstance(a, (Area, list)):
            found += [yes(v) for v in book.values(a) if not isinstance(v, str) or isinstance(v, Wrong)]
        else:
            found.append(yes(a))
    _must(found, '#VALUE!')
    return found


def _empty(book, x):
    if not isinstance(x, Area):
        raise Unsure('not cells')
    return (x.r2 - x.r1 + 1) * (x.c2 - x.c1 + 1) - sum(v != '' for v in book.values(x))


def _pairs(args):
    if len(args) % 2 or not args:
        raise Unsure('a rule without its area')
    return list(zip(args[::2], args[1::2]))


def _if(work):
    def of(book, area, want, other=None):
        if other is not None:           # as large as the first area, whatever it says
            other = other._replace(r2=other.r1 + area.r2 - area.r1, c2=other.c1 + area.c2 - area.c1)
        return work(book.picked(other or area, [(area, want)]))
    return of


def _ifs(work):
    def of(book, area, *args):
        pairs = _pairs(args)
        if (area.r2 - area.r1, area.c2 - area.c1) != (pairs[0][0].r2 - pairs[0][0].r1, pairs[0][0].c2 - pairs[0][0].c1):
            raise Bad('#VALUE!')
        return work(book.picked(area, pairs))
    return of


def _count(book, *args):
    hits, more = book.where(_pairs(args))
    return len(hits) + more


def _match(book, want, line, kind=1):
    """The place of a value in a line of cells, from 0."""
    want = 0 if want is None else want
    if isinstance(want, Wrong):
        raise Bad(want)
    if kind == 0:
        if isinstance(want, str) and re.search('[*?~]', want):
            pattern = re.compile(wildcard(want.casefold()), re.S)
            fits = lambda v: isinstance(v, str) and not isinstance(v, Wrong) and pattern.fullmatch(v.casefold())
        else:
            fits = lambda v: v is not None and not isinstance(v, Wrong) and compare(v, want) == 0
        found = next((n for n, v in enumerate(line) if fits(v)), None)
        _must(found is not None, '#N/A')
        return found
    group = lambda v: 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0
    same = [(n, v) for n, v in enumerate(line) if v is not None and not isinstance(v, Wrong) and group(v) == group(want)]
    if any(_ordered(a[1], b[1]) * kind > 0 for a, b in zip(same, same[1:])):
        raise Unsure('a list that is not in order')
    found = [n for n, v in same if _ordered(v, want) * kind <= 0]
    _must(found, '#N/A')
    return found[-1]


def _index(book, x, r=0, c=None):
    r, c = _whole(r), None if c is None else _whole(c)
    if isinstance(x, list):
        x_rows, x_columns = len(x), len(x[0])
    else:
        x_rows, x_columns = x.r2 - x.r1 + 1, x.c2 - x.c1 + 1
    if c is None:
        r, c = (1, r) if x_rows == 1 else (r, 1 if x_columns == 1 else 0)
    _must(0 <= r <= x_rows and 0 <= c <= x_columns, '#REF!')
    if isinstance(x, list):
        if not r or not c:
            raise Unsure('a part of a list')
        return x[r - 1][c - 1]
    return Area(x.sheet, x.r1 + r - 1 if r else x.r1, x.c1 + c - 1 if c else x.c1, x.r1 + r - 1 if r else x.r2, x.c1 + c - 1 if c else x.c2)


def _vlookup(across):
    def of(book, nodes, at, wide):
        if not 3 <= len(nodes) <= 4:
            raise Unsure('wrong inputs')
        want, table, n = (book.run(node, at, wide) for node in nodes[:3])
        near = len(nodes) < 4 or (nodes[3] is not None and yes(book.single(book.run(nodes[3], at, wide), at)))
        if isinstance(table, Area):
            first = [v for row in book.rows(table._replace(r2=table.r1) if across else table._replace(c2=table.c1)) for v in row]
            size = 1 + (table.r2 - table.r1 if across else table.c2 - table.c1)
        else:
            lines = [list(line) for line in zip(*table)] if across else table
            first, size = [line[0] for line in lines], len(lines[0])

        def one(want, n):
            n = _whole(n)
            found = _match(book, want, first, 1 if near else 0)
            _must(n >= 1, '#VALUE!')
            _must(n <= size, '#REF!')
            if not isinstance(table, Area):
                return lines[found][n - 1]
            return book.read((table.sheet, table.r1 + n - 1, table.c1 + found) if across else (table.sheet, table.r1 + found, table.c1 + n - 1))
        return book.apply(one, [want, n], at, wide)
    return of


def _xlookup(book, nodes, at, wide):
    if not 3 <= len(nodes) <= 4:
        raise Unsure('a search of another kind')
    want, line, back = (book.run(node, at, wide) for node in nodes[:3])
    rows, answers = book.rows(line), book.rows(back)
    if len(rows[0]) > 1:
        rows, answers = [list(r) for r in zip(*rows)], [list(r) for r in zip(*answers)]
    if len(answers[0]) > 1 or len(rows[0]) > 1:
        raise Unsure('several answers')

    def one(want):
        want = 0 if want is None else want
        found = next((n for n, (v,) in enumerate(rows) if v is not None and not isinstance(v, Wrong) and compare(v, want) == 0), None)
        if found is None:
            _must(len(nodes) > 3 and nodes[3] is not None, '#N/A')
            return book.single(book.run(nodes[3], at, wide), at)
        return answers[found][0] if found < len(answers) else None
    return book.apply(one, [want], at, wide)


def _lookup(book, want, line, back=None):
    flat = lambda x: [v for row in book.rows(x) for v in row]
    if back is None:
        raise Unsure('a table in LOOKUP')
    want, line = want, flat(line)
    rest = [v for v in line if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if isinstance(want, (int, float)) and rest and want > max(rest):            # LOOKUP(2,1/(...),...): the last one that fits
        n = max(n for n, v in enumerate(line) if isinstance(v, (int, float)) and not isinstance(v, bool))
    else:
        n = _match(book, want, line)
    return flat(back)[n]


ALL = {
    'SUM': lambda b, *a: _total(list(b.numbers(a))) if a else _unsure(), 'AVERAGE': lambda b, *a: _average(list(b.numbers(a))), 'MIN': lambda b, *a: min(b.numbers(a), default=0), 'MAX': lambda b, *a: max(b.numbers(a), default=0),
    'COUNT': lambda b, *a: sum(sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in b.values(x)) if isinstance(x, (Area, list)) else not isinstance(x, str) or bool(re.fullmatch(r'[\d.]+', x)) for x in a),
    'COUNTA': lambda b, *a: sum(sum(1 for _ in b.values(x)) if isinstance(x, (Area, list)) else 1 for x in a), 'COUNTBLANK': _empty, 'PRODUCT': lambda b, *a: math.prod(b.numbers(a)), 'SUMSQ': lambda b, *a: _total([v * v for v in b.numbers(a)]),
    'MEDIAN': lambda b, *a: statistics.median(list(b.numbers(a)) or [_must(False)]), 'MODE': _mode, 'MODE.SNGL': _mode, 'LARGE': lambda b, x, n: _nth(b, x, n, True), 'SMALL': lambda b, x, n: _nth(b, x, n, False), 'RANK': _rank, 'RANK.EQ': _rank,
    'STDEV': _spread(statistics.stdev, 2), 'STDEV.S': _spread(statistics.stdev, 2), 'STDEVP': _spread(statistics.pstdev, 1), 'STDEV.P': _spread(statistics.pstdev, 1),
    'VAR': _spread(statistics.variance, 2), 'VAR.S': _spread(statistics.variance, 2), 'VARP': _spread(statistics.pvariance, 1), 'VAR.P': _spread(statistics.pvariance, 1), 'SUMPRODUCT': _product,
    'AND': lambda b, *a: all(_all(b, a)), 'OR': lambda b, *a: any(_all(b, a)), 'XOR': lambda b, *a: sum(_all(b, a)) % 2 == 1,
    'SUMIF': _if(_total), 'AVERAGEIF': _if(_average), 'COUNTIF': lambda b, area, want: _count(b, area, want), 'COUNTIFS': _count, 'SUMIFS': _ifs(_total), 'AVERAGEIFS': _ifs(_average),
    'MAXIFS': _ifs(lambda s: max(s, default=0)), 'MINIFS': _ifs(lambda s: min(s, default=0)), 'INDEX': _index, 'LOOKUP': _lookup,
    'ROWS': lambda b, x: x.r2 - x.r1 + 1 if isinstance(x, Area) else len(x), 'COLUMNS': lambda b, x: x.c2 - x.c1 + 1 if isinstance(x, Area) else len(x[0]),
    'CONCATENATE': lambda b, *a: ''.join(txt(x) for x in a), 'CONCAT': lambda b, *a: ''.join(txt(v) for x in a for v in (b.values(x) if isinstance(x, (Area, list)) else [x])),
    'TEXTJOIN': lambda b, mark, skip, *a: txt(mark).join(t for x in a for row in b.rows(x) for t in map(txt, row) if t or not yes(skip)),
    'NPV': lambda b, rate, *a: _total([v / (1 + num(rate)) ** n for n, v in enumerate(b.numbers(a), 1)]),
    'NETWORKDAYS': lambda b, x, y, free=None: work_days(_date(x), _date(y), {_date(v) for v in (b.numbers([free]) if free is not None else ())}),
    'WORKDAY': lambda b, x, n, free=None: work_day(_date(x), int(num(n)), {_date(v) for v in (b.numbers([free]) if free is not None else ())}),
}


# Functions that work out only what they need, or that ask where they are

def _choice(book, nodes, at, wide):
    if not 1 < len(nodes) < 4:
        raise Unsure('wrong inputs')
    test = book.run(nodes[0], at, wide)
    part = lambda n: False if n >= len(nodes) else None if nodes[n] is None else book.run(nodes[n], at, wide)
    if isinstance(test, list) or (wide and isinstance(test, Area) and (test.r1, test.c1) != (test.r2, test.c2)):
        return book.apply(lambda t, a, b: a if yes(t) else b, [test, part(1), part(2)], at, wide)
    chosen = part(1 if yes(book.single(test, at)) else 2)
    return 0 if chosen is None else chosen


def _unless(which):
    def of(book, nodes, at, wide):
        first, other = nodes

        def rescue(v):
            return isinstance(v, Wrong) and (which is None or v == which)
        try:
            v = book.run(first, at, wide)
            if isinstance(v, list):
                return book.apply(lambda a, b: b if rescue(a) else a, [v, None if other is None else book.run(other, at, wide)], at, wide)
            v = book.single(v, at)
        except Bad as e:
            v = Wrong(e.args[0])
        return v if not rescue(v) else '' if other is None else book.run(other, at, wide)
    return of


def _is(test):
    def of(book, nodes, at, wide):
        try:
            v = book.run(nodes[0], at, wide)
        except Bad as e:
            v = Wrong(e.args[0])
        if isinstance(v, Area) and not wide:
            try:
                v = book.single(v, at)
            except Bad as e:
                v = Wrong(e.args[0])
        return book.apply(test, [v], at, wide)
    return of


def _ifs_true(book, nodes, at, wide):
    for test, then in zip(nodes[::2], nodes[1::2]):
        if yes(book.single(book.run(test, at, wide), at)):
            return book.run(then, at, wide)
    raise Bad('#N/A')


def _switch(book, nodes, at, wide):
    v = book.single(book.run(nodes[0], at, wide), at)
    for n in range(1, len(nodes) - 1, 2):
        if compare(v, book.single(book.run(nodes[n], at, wide), at)) == 0:
            return book.run(nodes[n + 1], at, wide)
    _must(len(nodes) % 2 == 0, '#N/A')
    return book.run(nodes[-1], at, wide)


def _choose(book, nodes, at, wide):
    n = _whole(book.single(book.run(nodes[0], at, wide), at))
    _must(1 <= n < len(nodes), '#VALUE!')
    return book.run(nodes[n], at, wide)


def _own(which):
    def of(book, nodes, at, wide):
        if not nodes:
            return at[which]
        x = book.run(nodes[0], at, wide)
        a, b = (x.r1, x.r2) if which == 1 else (x.c1, x.c2)
        if wide and a != b:
            if b - a > 1e5:
                raise Unsure('too large')
            return [[n] for n in range(a, b + 1)] if which == 1 else [list(range(a, b + 1))]
        return a
    return of


def _offset(book, nodes, at, wide):
    x, *more = (None if n is None else book.run(n, at, wide) for n in nodes)
    r, c, high, broad = ([None if m is None else _whole(book.single(m, at)) for m in more] + [None] * 4)[:4]
    high, broad = x.r2 - x.r1 + 1 if high is None else high, x.c2 - x.c1 + 1 if broad is None else broad
    if high < 1 or broad < 1:
        raise Unsure('an area backwards')
    r, c = x.r1 + (r or 0), x.c1 + (c or 0)
    _must(r >= 1 and c >= 1 and r + high - 1 <= ROWS and c + broad - 1 <= COLUMNS, '#REF!')
    return Area(x.sheet, r, c, r + high - 1, c + broad - 1)


def _indirect(book, nodes, at, wide):
    if len(nodes) != 1:
        raise Unsure('another way to name cells')
    text = txt(book.single(book.run(nodes[0], at, wide), at))
    if not REF.fullmatch(text.rpartition('!')[2]):
        raise Unsure('a name in INDIRECT')
    return book.place(text, at)


def _matched(book, nodes, at, wide):
    want, line, *kind = (book.run(n, at, wide) if n is not None else 0 for n in nodes)
    rows = book.rows(line)
    _must(len(rows) == 1 or len(rows[0]) == 1, '#N/A')
    kind = num(book.single(kind[0], at)) if kind else 1
    flat = [v for row in rows for v in row]
    return book.apply(lambda w: _match(book, w, flat, (kind > 0) - (kind < 0)) + 1, [want], at, wide)


def _subtotal(book, nodes, at, wide):
    kind, areas = num(book.single(book.run(nodes[0], at, wide), at)), [book.run(n, at, wide) for n in nodes[1:]]
    names = ['', 'AVERAGE', 'COUNT', 'COUNTA', 'MAX', 'MIN', 'PRODUCT', 'STDEV', 'STDEVP', 'SUM', 'VAR', 'VARP']
    _must(kind % 100 in range(1, 12) and kind < 112, '#VALUE!')
    found = []
    for a in areas:
        if any(sheet == a.sheet and a.r1 <= r <= a.r2 for sheet, r in book.hidden):
            raise Unsure('hidden rows')
        found += [book.read(k) for k, v in book.cells.items() if k[0] == a.sheet and a.r1 <= k[1] <= a.r2 and a.c1 <= k[2] <= a.c2 and not (isinstance(v, Formula) and 'SUBTOTAL(' in v.upper())]
    return ALL[names[int(kind % 100)]](book, [found or [None]])


LAZY = {
    'IF': _choice, 'IFERROR': _unless(None), 'IFNA': _unless('#N/A'), 'IFS': _ifs_true, 'SWITCH': _switch, 'CHOOSE': _choose, 'VLOOKUP': _vlookup(False), 'HLOOKUP': _vlookup(True), 'XLOOKUP': _xlookup, 'MATCH': _matched,
    'ISBLANK': _is(lambda v: v is None), 'ISNUMBER': _is(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)), 'ISTEXT': _is(lambda v: isinstance(v, str) and not isinstance(v, Wrong)),
    'ISNONTEXT': _is(lambda v: not isinstance(v, str) or isinstance(v, Wrong)), 'ISLOGICAL': _is(lambda v: isinstance(v, bool)), 'ISERROR': _is(lambda v: isinstance(v, Wrong)), 'ISNA': _is(lambda v: isinstance(v, Wrong) and v == '#N/A'),
    'ISERR': _is(lambda v: isinstance(v, Wrong) and v != '#N/A'), 'ROW': _own(1), 'COLUMN': _own(2), 'OFFSET': _offset, 'INDIRECT': _indirect, 'SUBTOTAL': _subtotal,
    'TODAY': lambda book, *_: math.floor(to_excel(book.now, book.epoch)), 'NOW': lambda book, *_: to_excel(book.now, book.epoch),
}
KNOWN = {*EACH, *ALL, *LAZY}
DATED = {name for name, (kinds, _) in EACH.items() if 'd' in kinds} | {'DATE', 'DATEVALUE', 'TODAY', 'NOW', 'NETWORKDAYS', 'WORKDAY', 'TEXT'}
# Which inputs of the functions in ALL are single values
ALONE = {'LARGE': (1,), 'SMALL': (1,), 'RANK': (0, 2), 'RANK.EQ': (0, 2), 'INDEX': (1, 2), 'LOOKUP': (0,), 'CONCATENATE': range(99), 'TEXTJOIN': (0, 1), 'NPV': (0,), 'NETWORKDAYS': (0, 1), 'WORKDAY': (0, 1),
         'COUNTIF': (1,), 'SUMIF': (1,), 'AVERAGEIF': (1,), 'COUNTIFS': range(1, 99, 2), **dict.fromkeys(('SUMIFS', 'AVERAGEIFS', 'MAXIFS', 'MINIFS'), range(2, 99, 2))}


def worked_out(book, known={}, today=None, seconds=5):
    """{(sheet, row, column): result} of the formulas in an openpyxl workbook. The ones in known are right already. What is not certain is left out."""
    work = Book(book, known, today, seconds)
    left, idle = sorted(at for at in work.formulas if at not in work.done), 0
    while left and idle < 2 and time.monotonic() < work.until:          # from the top, then from the bottom, so long chains are short work
        deep, before = 0, len(work.done)
        for at in left:
            try:
                work.read(at)
            except Unsure:
                pass
            except RecursionError:
                deep += 1
                if deep > 3:
                    break
        idle = idle + 1 if len(work.done) == before else 0
        left = [at for at in reversed(left) if at not in work.done and at not in work.unsure]
    return {at: v for at, v in work.done.items() if at in work.formulas and at not in known}
