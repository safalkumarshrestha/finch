"""The person's files for assistant.Session: list, find, read, write, edit, make folders, move, copy, delete, restore, zip and unzip.

Only in the person's own folders and on other drives. Never in system, hidden or program folders, never key or password files, and
nothing here can make a program. Moving and copying never overwrite. Deleting means the Recycle Bin. Session does the asking.
Text in photos and scans is read by Windows itself, on this PC.

Word and Excel files are made and changed in office.py. A changed one goes to the Recycle Bin first, so the old one can come back.
"""
import difflib
import fnmatch
import hashlib
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

from finch.files import office
from finch.assistant import Refused

MAX_TEXT, MAX_LISTED, MAX_FOUND, MAX_WALK = 20000, 200, 40, 20000
PRIVATE = re.compile(r'^[.$~]|\.(kdbx?|pem|key|pfx|p12|ppk|ovpn|rdp|gpg|asc)$|^id_(rsa|dsa|ecdsa|ed25519)|passwor[dt]|credential|^ntuser\.', re.I)
SYSTEM = {'appdata', 'application data', 'windows', 'program files', 'program files (x86)', 'programdata', 'system volume information', 'recovery'}
TEXT = {'.txt', '.md', '.csv', '.tsv', '.log', '.ics', '.vcf', '.srt', '.json', '.xml'}
PROGRAM = re.compile(r'\.(exe|msi|msix|appx|bat|cmd|com|ps1|psm1|vbs|vbe|js|jse|wsf|wsh|hta|scr|pif|cpl|reg|lnk|url|website|dll|sys|jar|msc|scf|inf|'
                     r'application|appref-ms|gadget|py|pyw|sh|chm|library-ms|search-ms|settingcontent-ms)$', re.I)
PICTURE = re.compile(r'\.(jpe?g|png|webp|bmp|tiff?)$', re.I)
MAX_UNZIPPED = 4 << 30
NOT_TEXT = re.compile(r'\.(gif|heic|ico|mp[34]|m4a|wav|mov|avi|mkv|rar|7z|pptx?|doc|xls|exe|dll|msi)$', re.I)


SHOWN = re.compile(r'\.(jpe?g|png|gif|webp|heic|bmp|tiff?|mp[34]|m4a|wav|flac|mov|avi|mkv|webm|pdf|txt|md|csv|log|docx?|xlsx?|pptx?|od[tsp]|rtf|epub|zip)$', re.I)


def recycle(path):
    from win32com.shell import shell, shellcon
    flags = shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI | 0x4000    # 0x4000: warn if there is no bin
    failed, stopped = shell.SHFileOperation((0, shellcon.FO_DELETE, str(path), None, flags, None, None))
    if failed or stopped:
        raise OSError(f'Windows did not delete {path.name}')


OCR = r"""$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime], [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime], [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$wait = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Result($work, $type) { $task = $wait.MakeGenericMethod($type).Invoke($null, @($work)); $task.Wait(); $task.Result }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
Get-ChildItem -LiteralPath $env:FINCH_PICTURES | Sort-Object Name | ForEach-Object {
    $file = Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($_.FullName)) ([Windows.Storage.StorageFile])
    $stream = Result ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    (Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])).Lines | ForEach-Object Text }"""


def seen_text(pictures):
    """The text in pictures, read by Windows on this PC. Columns of a bill may come one after the other."""
    from PIL import ImageOps
    with tempfile.TemporaryDirectory(prefix='finch-read-') as folder:
        for n, picture in enumerate(pictures):
            picture = ImageOps.exif_transpose(picture).convert('RGB')
            picture.thumbnail((2500, 2500))         # Windows takes no larger ones
            picture.save(Path(folder) / f'{n:03}.png')
        done = subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile', '-NonInteractive', '-Command', OCR],
                              capture_output=True, encoding='utf-8', timeout=90, creationflags=0x08000000, env=dict(os.environ, FINCH_PICTURES=folder))
    if done.returncode:
        raise OSError('Windows could not read the picture')
    return done.stdout.strip()


def recycle_bins():
    """The person's own Recycle Bin on every drive."""
    import win32api
    found = []
    for drive in win32api.GetLogicalDriveStrings().split('\0')[:-1]:
        for folder in Path(drive, '$Recycle.Bin').glob('S-*'):
            try:
                next(folder.iterdir(), None)
                found.append(folder)
            except OSError:
                continue        # somebody else's
    return found


def _size(n):
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return f'{n:.0f} {unit}' if unit == 'bytes' or n >= 10 else f'{n:.1f} {unit}'
        n /= 1024


def _changes(old, new):
    changes = [f'{x[0]} {x[1:]}' for x in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm='', n=0) if not x.startswith(('---', '+++', '@@'))]
    return '\n'.join(changes[:30]) + (f'\n[{len(changes) - 30} more lines]' if len(changes) > 30 else '')


def _mark(path):
    """What Windows remembers about a file from the internet, so it still warns about it."""
    try:
        return Path(f'{path}:Zone.Identifier').read_bytes()
    except OSError:
        return b''


def _app_for(ending):
    """The app that Windows opens such files with, or '' if there is none."""
    import ctypes
    said = []
    for what in (2, 4):                 # its program, its name
        text, size = ctypes.create_unicode_buffer(500), ctypes.c_ulong(500)
        said.append('' if ctypes.windll.shlwapi.AssocQueryStringW(0x40, what, ending, None, text, ctypes.byref(size)) else text.value)
    return '' if said[0].casefold().endswith('openwith.exe') else said[1]


class Files:
    def __init__(self, home=None, recycle=recycle):
        self.home, self.recycle, self.bins, self.nick = Path(home or Path.home()).resolve(), recycle, recycle_bins, {}

    # Where

    def place(self, text):
        """The real place a path means, with links followed. Refused outside the person's own folders."""
        text = text.strip().strip('"').replace('/', '\\')
        if not text or text.startswith('\\') or ':' in text[2:] or re.search(r'[<>"|?*\x00-\x1f]', text):
            raise Refused(f'"{text}" is not a path Finch can use. Write it like Documents\\Trip\\list.txt')
        path = Path(text)
        if not path.is_absolute():
            first = path.parts[0] if path.parts else ''
            base = next((b for b in (self.home, self.home / 'OneDrive') if (b / first).exists()), None)
            path = self.nick[first.casefold()].joinpath(*path.parts[1:]) if base is None and first.casefold() in self.nick else (base or self.home) / path
        path = path.resolve()
        if path.is_relative_to(self.home):
            parts = path.relative_to(self.home).parts
        else:
            parts = path.parts[1:] if path.drive.upper() != os.environ.get('SystemDrive', 'C:').upper() and re.fullmatch('[A-Za-z]:', path.drive) else ()
        if not parts or parts[0].casefold() in SYSTEM or any(self.private(p) for p in parts):
            raise Refused(f'Finch does not use {text}. It works in your own folders, such as Documents, and never in system, hidden or password files.')
        return path

    def known(self, text):
        """A folder for the plan. "Trip" or "Trip\\Bills" is looked for in the person's folders, and Trip means that one from then on.
        A new folder must say where it goes."""
        path = self.place(text)
        top = next((b / path.relative_to(b).parts[0] for b in (self.home / 'OneDrive', self.home) if path != b and path.is_relative_to(b)), None)
        if path.exists() or top is None or top.exists():
            return path
        found, near = [], [d for b in (self.home, self.home / 'OneDrive') if b.is_dir() for d in b.iterdir()]
        for _ in range(3):
            near = [d for d in near if d.is_dir() and not self.private(d.name) and d.name.casefold() not in SYSTEM and d.resolve() == d]
            found += [d for d in near if d.name.casefold() == top.name.casefold()]
            inside = []
            for d in near[:2000]:
                try:
                    inside += d.iterdir()
                except OSError:
                    continue
            near = inside
        if len(found) != 1:
            raise Refused(f'There is no folder {text} there. ' + (f'It could be: {", ".join(self.short(f) for f in found[:10])}. Ask the person if unsure.' if found else
                          'Say where it is, like Documents\\Trip, or ask the person.'))
        path = found[0] / path.relative_to(top)
        if not path.exists():
            raise Refused(f'There is no {self.short(path)}. ' + self.there(path.parent))
        self.nick[top.name.casefold()] = found[0]
        return path

    @staticmethod
    def private(name):
        return bool(PRIVATE.search(name))

    def short(self, path):
        return str(path.relative_to(self.home) if path.is_relative_to(self.home) else path)

    def many(self, text):
        """Every existing file or folder a path means. The last part may hold * and there may be several, with | between them."""
        found, folder = [], None
        for piece in (p.strip().strip('"').replace('/', '\\') for p in text.split('|')):
            head, _, last = piece.rpartition('\\')
            folder = self.place(head) if head else folder
            if not folder:
                self.place(piece)           # a whole top folder, such as Documents
                raise Refused(f'Finch does not move, copy or delete {piece} as a whole.')
            if '*' in last or '?' in last:
                hits = sorted(p for p in folder.iterdir() if p.is_file() and fnmatch.fnmatch(p.name.casefold(), last.casefold()) and not self.private(p.name)) if folder.is_dir() else []
            else:
                hits = [self.place(str(folder / last))]
                if not hits[0].exists():
                    hits = []
            if not hits:
                raise Refused(f'There is no {last} in {self.short(folder)}. ' + self.there(folder))
            found += [h for h in hits if h not in found]
        return found

    def there(self, folder):
        while not folder.is_dir() and folder != folder.parent:
            folder = folder.parent
        try:
            return self.list(folder) if self.place(str(folder)) else ''
        except (Refused, OSError):
            return ''

    # Looking

    def list(self, folder):
        try:
            entries = sorted((p for p in folder.iterdir() if not self.private(p.name)), key=lambda p: (p.is_file(), p.name.casefold()))
        except FileNotFoundError:
            raise Refused(f'There is no {self.short(folder)}. ' + self.there(folder.parent)) from None
        except NotADirectoryError:
            raise Refused(f'{self.short(folder)} is a file. Use read.') from None
        files = [p for p in entries if p.is_file()]
        lines = [f'{self.short(folder)}: {len(files)} file{"s" * (len(files) != 1)}, {len(entries) - len(files)} folder{"s" * (len(entries) - len(files) != 1)}']
        for p in entries[:MAX_LISTED]:
            about = p.stat()
            lines.append(f'{p.name}\\' if p.is_dir() else f'{p.name} ({_size(about.st_size)}, {datetime.fromtimestamp(about.st_mtime):%Y-%m-%d %H:%M})')
        if len(entries) > MAX_LISTED:
            lines.append(f'[{len(entries) - MAX_LISTED} more not shown. Use find]')
        return '\n'.join(lines)

    def text(self, path, pictures=True):
        """(what a file says, how it was written), or Refused. pictures=False: without the slow reading of photos and scans."""
        if path.is_dir():
            raise Refused(f'{self.short(path)} is a folder. Use list.')
        if not path.exists():
            raise Refused(f'There is no {self.short(path)}. ' + self.there(path.parent))
        try:
            if path.suffix.lower() == '.docx':
                return office.word_text(path), None
            if path.suffix.lower() == '.xlsx':
                return office.excel_text(path), None
            if path.suffix.lower() == '.zip':
                with zipfile.ZipFile(path) as z:
                    return 'A zip file with:\n' + '\n'.join(z.namelist()[:500]), None
            if path.suffix.lower() == '.pdf':
                import pypdf
                book = pypdf.PdfReader(path)
                if book.is_encrypted and not book.decrypt(''):
                    raise Refused(f'{path.name} needs a password. Only the person can open it.')
                text = '\n\n'.join(p.extract_text() for p in book.pages[:200]).strip()
                if len(text) < 20 and pictures:             # a scan
                    text = seen_text([i.image for p in book.pages[:12] for i in p.images][:12])
                return text or 'There is no text in it.', None
            if PICTURE.search(path.name) and pictures:
                from PIL import Image
                with Image.open(path) as picture:
                    return 'Text in the picture: ' + (seen_text([picture]) or 'there is no text in it.'), None
        except Refused:
            raise
        except Exception as e:              # damaged files fail in many ways
            if isinstance(e, PermissionError):
                raise
            raise Refused(f'{path.name} cannot be read as text.') from e
        if NOT_TEXT.search(path.name) or PICTURE.search(path.name):
            raise Refused(f'{path.name} cannot be read as text. Open it in an app instead.')
        raw = path.read_bytes()
        for start, code in ((b'\xff\xfe', 'utf-16'), (b'\xfe\xff', 'utf-16'), (b'\xef\xbb\xbf', 'utf-8-sig'), (b'', 'utf-8'), (b'', 'cp1252')):
            if raw.startswith(start) and (start or b'\0' not in raw):
                try:
                    return raw.decode(code).replace('\r\n', '\n'), code
                except UnicodeDecodeError:
                    continue
        raise Refused(f'{path.name} cannot be read as text.')

    def read(self, path):
        text, _ = self.text(path)
        return f'{self.short(path)} says:\n{text[:MAX_TEXT]}' + (f'\n[{len(text) - MAX_TEXT} more characters not shown. Use find]' if len(text) > MAX_TEXT else '')

    def find(self, folder, words):
        """Files with every word in their name, or in one line of their text."""
        wanted, found, seen, start = words.casefold().split(), [], 0, time.monotonic()
        if not wanted:
            raise Refused('Put the words to look for in text.')
        fits = lambda some: all(w in some.casefold() for w in wanted)
        for where, folders, names in os.walk(folder):
            folders[:] = [f for f in folders if not self.private(f) and Path(where, f).resolve() == Path(where, f)]     # links are not followed
            for name in sorted(names):
                path, seen = Path(where, name), seen + 1
                if self.private(name) or seen > MAX_WALK or len(found) >= MAX_FOUND or time.monotonic() - start > 25:
                    continue
                lines = []
                if path.suffix.lower() in TEXT | {'.docx', '.xlsx', '.pdf'}:
                    try:
                        lines = [x.strip()[:300] for x in self.text(path, pictures=False)[0].splitlines() if fits(x)][:3] if path.stat().st_size < 3e6 else []
                    except (Refused, OSError):
                        pass
                if fits(name) or lines:
                    found.append(self.short(path) + ''.join('\n   ' + x for x in lines))
            if seen > MAX_WALK or len(found) >= MAX_FOUND or time.monotonic() - start > 25:
                found.append('[Stopped here. There may be more, so use a smaller folder or more words]')
                break
        return '\n'.join(found) or f'Nothing in {self.short(folder)} has "{words}" in its name or text. Try one shorter word, or list.'

    def duplicates(self, folder):
        """Files with exactly the same contents."""
        sizes, start = {}, time.monotonic()
        for where, folders, names in os.walk(folder):
            folders[:] = [f for f in folders if not self.private(f) and Path(where, f).resolve() == Path(where, f)]
            for name in sorted(names):
                if not self.private(name) and (size := Path(where, name).stat().st_size):
                    sizes.setdefault(size, []).append(Path(where, name))
        same = {}
        for size, some in sizes.items():
            for path in some if len(some) > 1 else ():
                if time.monotonic() - start > 60:
                    raise Refused('That folder is too large to compare. Take a smaller one.')
                with open(path, 'rb') as f:
                    same.setdefault((size, hashlib.file_digest(f, 'sha256').digest()), []).append(self.short(path))
        lines = [' = '.join(some) for some in same.values() if len(some) > 1]
        return '\n'.join(['The same:', *lines[:100]]) if lines else f'Nothing in {self.short(folder)} is there twice.'

    def open(self, path):
        if not path.exists():
            raise Refused(f'There is no {self.short(path)}. ' + self.there(path.parent))
        if path.is_file() and not SHOWN.search(path.name):
            raise Refused(f'Finch only shows pictures, documents, music and videos, and {path.name} is something else.')
        app = _app_for(path.suffix) if path.is_file() else 'File Explorer'
        if not app or (re.search(r'\.(docx?|xlsx?|pptx?|od[tsp])$', path.name, re.I) and re.search('visual studio|notepad|code', app, re.I)):
            if path.suffix.lower() in ('.docx', '.xlsx'):
                from finch.files import show
                self.text(path)                 # a damaged file is refused in plain words
                return f'Show {self.short(path)}', '', lambda: show.show(path) or ('This PC has no app for it, so Finch shows it as a page in the browser. It is open on the screen now. '
                                                                                   'The page is only for looking and does not follow later changes: open it again after a change.')
            raise Refused(f'There is no app on this PC that can show {path.suffix} files. Finch can read it and tell the person what it says.')
        return f'Show {self.short(path)}', '', lambda: os.startfile(path) or f'It is open on the screen now, in {app}.'

    # Changing. Each gives (what will happen, why it must be asked or '', how to do it).

    def write(self, path, text):
        if path.is_dir():
            raise Refused(f'{self.short(path)} is a folder.')
        if path.suffix.lower() in ('.docx', '.xlsx'):
            if path.exists():
                raise Refused(f'{path.name} is already there. Use edit to change parts of it, or give the new one a new name.')
            if not text.strip():
                raise Refused('There is no text to write.')

            def make():
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.suffix.lower() == '.xlsx':
                    office.excel_file(text, path)
                else:
                    with path.open('xb') as f:
                        f.write(office.word_new(text))
                return f'Saved. {self.short(path)} says:\n{self.text(path)[0][:1500]}'
            return f'Write {self.short(path)}', '', make
        if path.suffix.lower() not in TEXT:
            raise Refused(f'Finch writes text, Word and Excel files, such as {path.stem or "list"}.txt, .docx or .xlsx')
        old, code = self.text(path) if path.exists() else ('', 'utf-8')
        returns = b'\r\n' in path.read_bytes() if path.exists() and code != 'utf-16' else code == 'utf-16'
        risk = ''
        if old.strip() and old.strip() not in text.replace('\r\n', '\n'):
            risk = 'This changes a file that is already there:\n' + _changes(old, text)

        def do():
            if (self.text(path)[0] if path.exists() else '') != old:
                raise Refused('The file changed in the meantime. Read it again.')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text.replace('\r\n', '\n'), encoding=code, newline='\r\n' if returns else '\n')
            return f'Saved. {self.short(path)} now has {len(text.splitlines())} lines.'
        return f'{"Change" if path.exists() else "Write"} {self.short(path)}', risk, do

    def _replace(self, path, raw, new):
        """Put a new file in the place of the old one, which goes to the Recycle Bin."""
        if path.read_bytes() != raw:
            raise Refused('The file changed in the meantime. Read it again.')
        mark, near = _mark(path), path.with_name('~' + path.name)
        near.write_bytes(new)
        try:
            self.recycle(path)
        except OSError:
            near.unlink()
            raise
        os.replace(near, path)
        if mark:
            Path(f'{path}:Zone.Identifier').write_bytes(mark)

    def google_sheets(self, path, desktop):
        """Let Google Sheets work out what Finch cannot. It is always asked, because numbers of the person leave this PC."""
        self.text(path)
        if path.suffix.lower() != '.xlsx':
            raise Refused(f'{path.name} is not an Excel file.')
        from finch.files import sheets
        raw = path.read_bytes()
        job = sheets.Question(raw)

        def do():
            new, said = job.ask(desktop)
            self._replace(path, raw, new)
            return f'Saved. The old one is in the Recycle Bin. {said}'
        count = f'{job.sent} cell{"s" * (job.sent != 1)}'
        return (f'Let Google Sheets work out {job.names(list(job.formulas))} in {self.short(path)}',
                f'For this, {count} of this file and the formulas go to Google, in your browser, where you are signed in: {job.example()}\n'
                'Finch opens a new Google sheet, takes the results and empties it. The empty sheet stays in your Google Drive, and Google may keep its history.', do)

    def edit(self, path, text):
        """Change parts of a file. The rest of it, and its look, stays."""
        kind, old = path.suffix.lower(), self.text(path)[0]
        if kind in TEXT:
            return self.write(path, office.text_change(old, text))
        if kind not in ('.docx', '.xlsx'):
            raise Refused(f'Finch changes text, Word and Excel files, and {path.name} is something else.')
        raw = path.read_bytes()
        if len(raw) > 2e7:
            raise Refused(f'{path.name} is too large to change here.')
        if kind == '.xlsx':
            new, notes, replaced, later = office.excel_change(raw, text)
        else:
            new, notes, replaced, later = office.word_change(raw, text), '', any('=>+' not in line for line in text.splitlines() if line.strip()), ''

        def seen(data):
            with tempfile.TemporaryDirectory(prefix='finch-edit-') as folder:       # read it as a file, to be sure that it opens
                (Path(folder) / f'new{kind}').write_bytes(data)
                return self.text(Path(folder) / f'new{kind}')[0]
        changed = _changes(old, seen(new))

        def do():
            self._replace(path, raw, new)
            return f'Saved. The old one is in the Recycle Bin. Now different in {self.short(path)}:\n{changed}{later or ""}'
        return f'Change {self.short(path)}', f'This changes a file that is already there:\n{notes or changed}\nThe old one goes to the Recycle Bin.' if replaced else '', do

    def folder(self, path):
        if path.exists():
            raise Refused(f'{self.short(path)} already exists.')
        return f'Make the folder {self.short(path)}', '', lambda: path.mkdir(parents=True) or 'Made.'

    def _top(self, paths):
        for p in paths:
            if p.parent in (self.home, self.home / 'OneDrive') and p.is_dir():
                raise Refused(f'Finch does not move or delete the whole folder {self.short(p)}.')

    def put(self, sources, to, copy=False):
        if not copy:
            self._top(sources)
        into = to.is_dir() or len(sources) > 1
        if not into and sources[0].is_file() and sources[0].suffix and not to.suffix:
            raise Refused(f'Give the new name with its ending, such as {to.name}{sources[0].suffix}, or make the folder {to.name} first.')
        pairs = [(s, to / s.name if into else to) for s in sources]
        for s, t in pairs:
            if PROGRAM.search(t.name) and t.suffix.lower() != s.suffix.lower():
                raise Refused('Finch does not turn files into programs.')
            if t.is_relative_to(s) and t != s:
                raise Refused(f'{s.name} cannot go into itself.')
        there = [t for s, t in pairs if t.exists() and (copy or not t.samefile(s) or t.name == s.name)]
        if there or len({t for _, t in pairs}) < len(pairs):
            raise Refused('Nothing was done, because this is already there: ' + (', '.join(self.short(t) for t in there[:10]) or 'two of them have the same name'))

        def do():
            (to if into else to.parent).mkdir(parents=True, exist_ok=True)
            for n, (s, t) in enumerate(pairs):
                try:
                    (shutil.copytree if s.is_dir() else shutil.copy2)(s, t) if copy else shutil.move(s, t)
                except (OSError, shutil.Error) as e:
                    raise OSError(f'{n} of {len(pairs)} were done, then {s.name} did not work: {e}') from e
            return ('Copied: ' if copy else 'Moved: ') + ', '.join(f'{s.name} to {self.short(t)}' for s, t in pairs[:50]) + (f' and {len(pairs) - 50} more' if len(pairs) > 50 else '')
        what = self.short(sources[0]) if len(sources) == 1 else f'{len(sources)} files ({", ".join(s.name for s in sources[:8])}{", ..." if len(sources) > 8 else ""})'
        return f'{"Copy" if copy else "Move"} {what} to {self.short(to)}', '', do

    def zip(self, sources, to):
        to = to or sources[0].parent / (sources[0].stem + '.zip')
        if to.suffix.lower() != '.zip':
            raise Refused(f'Give a name that ends with .zip, such as {to.stem}.zip')
        if to.exists():
            raise Refused(f'{self.short(to)} is already there.')

        def do():
            count = left = 0
            to.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(to, 'x', zipfile.ZIP_DEFLATED) as z:
                for s in sources:
                    for f in sorted(s.rglob('*')) if s.is_dir() else [s]:
                        if f.is_file() and f != to and f.resolve() == f:
                            if any(self.private(p) for p in f.relative_to(s.parent).parts):
                                left += 1
                                continue
                            z.write(f, f.relative_to(s.parent))
                            count += 1
            return f'{self.short(to)} has {count} files ({_size(to.stat().st_size)}).' + (f' {left} hidden or password files were left out.' if left else '')
        return f'Zip {", ".join(self.short(s) for s in sources[:8])} into {self.short(to)}', '', do

    def unzip(self, path, to):
        try:
            with zipfile.ZipFile(path) as z:
                inside = [i for i in z.infolist() if not i.is_dir()]
        except (OSError, zipfile.BadZipFile) as e:
            raise Refused(f'{path.name} is not a zip file that can be opened.') from e
        if any(i.flag_bits & 1 for i in inside):
            raise Refused(f'{path.name} needs a password. Only the person can open it.')
        if sum(i.file_size for i in inside) > MAX_UNZIPPED or len(inside) > 20000:
            raise Refused(f'{path.name} is too large to unzip here.')
        tops = {i.filename.split('/')[0] for i in inside}
        if not to:              # one folder inside comes out as that folder, anything else goes into a new one
            to = path.parent if len(tops) == 1 and all('/' in i.filename for i in inside) else path.with_suffix('')
        targets = []
        for i in inside:
            name = i.filename.replace('\\', '/')
            if name.startswith('/') or ':' in name or '..' in name.split('/'):
                raise Refused(f'Nothing was unzipped, because {path.name} tries to put a file somewhere else: {name}')
            targets.append(self.place(str(to / name)))
        there = [t for t in targets if t.exists()]
        if there or not targets:
            raise Refused(f'Nothing was unzipped: {self.short(there[0])} is already there.' if there else f'{path.name} is empty.')

        def do():
            mark = _mark(path)
            with zipfile.ZipFile(path) as z:
                for i, t in zip(inside, targets):
                    t.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(i) as source, open(t, 'xb') as target:
                        shutil.copyfileobj(source, target)
                    if mark:
                        Path(f'{t}:Zone.Identifier').write_bytes(mark)
            return f'{len(targets)} files are now in {self.short(to)}: ' + ', '.join(str(t.relative_to(to)) for t in targets[:30])
        return f'Unzip {self.short(path)} into {self.short(to)}', '', do

    def restore(self, path):
        """Windows keeps two files for each deleted one: $I… says where it was and when it went, $R… is the thing itself."""
        near = []
        for folder in self.bins():
            for about in folder.glob('$I*'):
                try:
                    raw = about.read_bytes()
                    kind, _, when = struct.unpack_from('<qqq', raw)
                    was = Path(raw[28 if kind == 2 else 24:].decode('utf-16-le').split('\0')[0])
                except (OSError, struct.error, UnicodeDecodeError):
                    continue
                thing = about.with_name('$R' + about.name[2:])
                if was.parent == path.parent and thing.exists():
                    near.append((when, was, thing, about))
        fits = sorted((n for n in near if n[1].name.casefold() == path.name.casefold()), key=lambda n: n[0])
        if not fits:
            names = sorted({n[1].name for n in near if not self.private(n[1].name)})
            raise Refused(f'{path.name} is not in the Recycle Bin. ' + (f'Deleted from {self.short(path.parent)}: {", ".join(names[:30])}' if names else f'Nothing there came from {self.short(path.parent)}.'))
        if path.exists():
            raise Refused(f'{self.short(path)} is already there. Give that one another name first.')
        _, was, thing, about = fits[-1]

        def do():
            was.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(thing, was)
            about.unlink()
            return f'{self.short(was)} is back.'
        return f'Bring back {self.short(path)} from the Recycle Bin', '', do

    def delete(self, sources):
        self._top(sources)
        lines = [self.short(s) + (f' (a folder with {sum(len(f) for *_, f in os.walk(s))} files)' if s.is_dir() else '') for s in sources]

        def do():
            for s in sources:
                self.recycle(s)
                if s.exists():
                    raise OSError(f'{s.name} is still there')
            return 'Now in the Recycle Bin: ' + ', '.join(s.name for s in sources[:50])
        return 'Delete ' + ', '.join(lines[:30]) + (f' and {len(lines) - 30} more' if len(lines) > 30 else ''), 'It goes to the Recycle Bin.', do
