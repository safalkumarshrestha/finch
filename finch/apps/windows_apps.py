"""Real Windows apps for assistant.py, through UI Automation (what screen readers use).

It works on named controls. It never moves the mouse or clicks a position. The only keys it presses are Enter, the digits of a date and
the last letter of a field on a web page, and only in a field that it has just checked. In a Google sheet that Finch opened itself (table) it
also pastes, copies and deletes.

ponytail: only what is visible now is listed, so long pages need scrolling, and apps that do not offer
their text box to UI Automation (Word, some games) can be read but not typed in. Add a scroll tool and
keyboard typing when a real task needs them.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

sys.coinit_flags = 0        # UI Automation clients belong in a multithreaded apartment
import comtypes
import comtypes.client
import psutil
import win32api
import win32clipboard
import win32con
import win32gui
import win32process
import win32ui
from PIL import Image, ImageDraw

from finch.assistant import BLOCKED, _name

comtypes.client.GetModule('UIAutomationCore.dll')
from comtypes.gen import UIAutomationClient as uia

# UI Automation property numbers
BOX, KIND, NAME, ENABLED, SECRET, OFFSCREEN = 30001, 30003, 30005, 30010, 30019, 30022
HAS_TEXT, SELECTION = 30040, 30037
HAS_PRESS, HAS_RANGE, HAS_SELECT, HAS_TOGGLE, HAS_VALUE, SCROLLS = 30031, 30033, 30036, 30041, 30043, 30058
VALUE, READ_ONLY, RANGE, SELECTED, TOGGLE, ARIA = 30045, 30046, 30047, 30079, 30086, 30102
PROPERTIES = (HAS_TEXT, SELECTION, BOX, KIND, NAME, ENABLED, SECRET, OFFSCREEN, HAS_PRESS, HAS_RANGE, HAS_SELECT, HAS_TOGGLE, HAS_VALUE,
              VALUE, READ_ONLY, RANGE, SELECTED, TOGGLE, ARIA)
ROLES = {50000: 'button', 50031: 'button', 50005: 'link', 50011: 'menu', 50019: 'tab', 50007: 'item', 50024: 'item',
         50029: 'item', 50004: 'text_field', 50030: 'document', 50003: 'dropdown', 50002: 'toggle', 50013: 'radio',
         50015: 'slider', 50016: 'slider', 50020: 'text'}
SPINNER = 50016         # a number field, or one part of a date or time
CUSTOM = 50025          # anything else: used only if it takes a value, like the time wheels in Clock
LIST_ITEM, DATA_ITEM, EDIT, DOCUMENT = 50007, 50029, 50004, 50030
BROWSERS = ('msedge', 'chrome', 'firefox', 'brave', 'opera', 'vivaldi')
MAX_VALUE = 20000
LABELS = ('Xaml_WindowedPopupClass', 'tooltips_class32')        # they lie over an app and may have a title, but are not its window
DESKTOP = ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd')


def _hidden(h):
    """Windows keeps some suspended apps 'visible' but cloaked."""
    cloaked = ctypes.c_int()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
    left, top, right, bottom = win32gui.GetWindowRect(h)
    return bool(cloaked.value) or right <= left or bottom <= top


def _owner(h):
    """Process id behind a window. Store apps sit inside a shared frame."""
    if win32gui.GetClassName(h) == 'ApplicationFrameWindow':
        inner = win32gui.FindWindowEx(h, 0, 'Windows.UI.Core.CoreWindow', None)
        h = inner or h
    return win32process.GetWindowThreadProcessId(h)[1]


class _Key(ctypes.Structure):
    _fields_ = [('kind', ctypes.c_ulong), ('pad', ctypes.c_ulong), ('key', ctypes.c_ushort), ('scan', ctypes.c_ushort), ('flags', ctypes.c_ulong),
                ('time', ctypes.c_ulong), ('extra', ctypes.c_void_p), ('rest', ctypes.c_ubyte * 8)]


def _clipboard(new=None):
    """What is on the clipboard, as [(kind, data)], or put this there."""
    for _ in range(40):
        try:
            win32clipboard.OpenClipboard()
            break
        except win32clipboard.error:            # another app has it for a moment
            time.sleep(.05)
    else:
        raise LookupError('another app holds the clipboard')
    try:
        if new is None:
            found, kind = [], win32clipboard.EnumClipboardFormats(0)
            while kind:
                try:
                    found.append((kind, win32clipboard.GetClipboardData(kind)))
                except (win32clipboard.error, TypeError, MemoryError):
                    pass                        # a kind that only its own app understands
                kind = win32clipboard.EnumClipboardFormats(kind)
            return found
        win32clipboard.EmptyClipboard()
        for kind, data in new:
            try:
                win32clipboard.SetClipboardData(kind, data)
            except (win32clipboard.error, TypeError):
                pass
    finally:
        win32clipboard.CloseClipboard()


def _tap(key, down=True, up=True):
    """Press and let go, or only one of both: a key by its number, or any character by itself."""
    for code in [key] if isinstance(key, int) else [int.from_bytes(key.encode('utf-16-le')[i:i + 2], 'little') for i in range(0, len(key.encode('utf-16-le')), 2)]:
        for way in [0] * down + [win32con.KEYEVENTF_KEYUP] * up:
            press = _Key(1, 0, code, 0, way) if isinstance(key, int) else _Key(1, 0, 0, code, way | 4)       # 4: a character, not a key
            if ctypes.windll.user32.SendInput(1, ctypes.byref(press), ctypes.sizeof(_Key)) != 1:
                raise RuntimeError('Windows did not take the key')


def _app_id(pid):
    """The id a Store app has in the Start menu, or ''. Its program often has another name: Clock is Time.exe."""
    kernel = ctypes.windll.kernel32
    handle, size, text = kernel.OpenProcess(0x1000, False, pid), ctypes.c_uint(200), ctypes.create_unicode_buffer(200)     # 0x1000: ask about it, no more
    found = handle and kernel.GetApplicationUserModelId(handle, ctypes.byref(size), text) == 0
    kernel.CloseHandle(handle)
    return text.value if found else ''


class Windows:
    connecting = threading.Lock()       # two connections to UI Automation at the same moment can both fail

    def __init__(self):
        with self.connecting:
            self._connect()

    def _connect(self):
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass                # this thread already chose another mode, which also works
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass                # already set
        self.ui = comtypes.client.CreateObject(uia.CUIAutomation8, interface=uia.IUIAutomation2)
        self.ui.ConnectionTimeout = self.ui.TransactionTimeout = 4000      # milliseconds to wait for a stuck app
        self.cache = self.ui.CreateCacheRequest()
        for number in PROPERTIES:
            self.cache.AddProperty(number)
        self.visible = self.ui.CreateAndCondition(self.ui.ControlViewCondition,
                                                  self.ui.CreatePropertyCondition(OFFSCREEN, False))
        self.elements, self.descriptions, self.installed = {}, {}, None
        self.awake = set()      # browser windows whose page has been listed once

    # Finding windows

    def _names(self, pid):
        """Plain names for a process: 'winword' and 'microsoft word'."""
        try:
            process = psutil.Process(pid)
            short = _name(process.name())
            path = process.exe()
        except psutil.AccessDenied:
            return [short]
        except psutil.NoSuchProcess:
            return ['']
        if path not in self.descriptions:
            try:
                language = '%04X%04X' % win32api.GetFileVersionInfo(path, '\\VarFileInfo\\Translation')[0]
                text = win32api.GetFileVersionInfo(path, f'\\StringFileInfo\\{language}\\FileDescription')
            except Exception:   # pywin32 raises its own error type, or None when there is no description
                text = ''
            self.descriptions[path] = _name(text or '')
        names = [short, self.descriptions[path]]
        return [n for n in names + (['file explorer'] if short == 'explorer' else []) if n]

    def _windows(self):
        """Usable windows from front to back: (handle, title, names, class). One waiting on its own pop-up is not usable."""
        handles, found = [], []
        win32gui.EnumWindows(lambda h, _: handles.append(h) or True, None)
        for h in handles:
            try:
                if (not win32gui.IsWindowVisible(h) or not win32gui.IsWindowEnabled(h) or _hidden(h)
                        or win32gui.GetClassName(h) in DESKTOP):
                    continue
                pid = _owner(h)
                if pid != os.getpid():
                    found.append((h, win32gui.GetWindowText(h), self._names(pid), win32gui.GetClassName(h)))
            except win32gui.error:
                continue        # it closed while being listed
        return found

    def apps(self):
        return sorted({names[-1] for _, title, names, kind in self._windows()
                       if title and not BLOCKED.search(' '.join(names + [kind]))})

    def _find(self, app):
        """The app's front window and any menus open over it. LookupError if there is none, or more than one app fits."""
        want, windows = _name(app), self._windows()
        hits = [w for w in windows if want in w[2]] or [
            w for w in windows if any(set(want.split()) <= set(n.split()) for n in w[2])]
        if not hits and want:
            try:
                wanted = self._installed(app)[1]
                hits = [w for w in windows if _app_id(_owner(w[0])) == wanted]
            except (LookupError, OSError, subprocess.SubprocessError):
                pass
        titled = [w for w in hits if w[1] and w[3] not in LABELS]
        if not titled or len({w[2][0] for w in titled}) > 1:
            raise LookupError(app)
        front = titled[0]
        return front, [w for w in hits[:hits.index(front)] if w[2] == front[2]]

    # The methods Session uses

    def open(self, app):
        try:
            front, _ = self._find(app)
        except LookupError:
            self._start(app)
            return
        if win32gui.IsIconic(front[0]):
            win32gui.ShowWindow(front[0], win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(front[0])
        except win32gui.error:
            pass                # Windows may refuse to change the front window. The app is open either way.

    def can_open(self, app):
        for find in (self._find, self._installed):
            try:
                return bool(find(app))
            except LookupError:
                pass
        return False

    def _installed(self, app):
        """The one app in the Start menu with this name, as (name, id)."""
        want = _name(app)
        if self.installed is None:
            listing = subprocess.run(
                [str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile',
                 '-NonInteractive', '-Command', '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);'
                 'ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)'],
                capture_output=True, encoding='utf-8', timeout=30, creationflags=0x08000000, check=True).stdout
            self.installed = [(_name(a['Name']), a['AppID']) for a in json.loads(listing)]
        hits = [a for a in self.installed if a[0] == want] or [
            a for a in self.installed if set(want.split()) <= set(a[0].split())]
        if len(hits) != 1:
            raise LookupError(f'{len(hits)} installed apps match "{app}"'
                              + (': ' + ', '.join(a[0] for a in hits[:8]) if hits else ''))
        if BLOCKED.search(hits[0][0]) or BLOCKED.search(_name(hits[0][1])):
            raise LookupError('Finch never opens that app')
        return hits[0]

    def _start(self, app):
        _, app_id = self._installed(app)
        before = {w[0] for w in self._windows()}
        os.startfile('shell:AppsFolder\\' + app_id)
        for _ in range(50):
            time.sleep(.3)
            if any(w[1] and w[0] not in before for w in self._windows()):
                return
        raise RuntimeError('no window appeared within 15 seconds')

    def open_page(self, app, address):
        """Hand the address to the browser, then look for the site in its address bar. The page itself is not read."""
        front, _ = self._find(app)
        if front[2][0] not in BROWSERS:
            raise LookupError(f'{app} is not a web browser')
        self._browse(front, address)
        site = '.'.join(urlsplit(address).hostname.split('.')[-2:])
        boxes = self.ui.CreatePropertyCondition(KIND, EDIT)
        for _ in range(40):
            time.sleep(.3)
            try:
                found = self.ui.ElementFromHandle(self._find(app)[0][0]).FindAllBuildCache(
                    uia.TreeScope_Descendants, boxes, self.cache)
                if any(site in (found.GetElement(i).GetCachedPropertyValue(VALUE) or '') for i in range(found.Length)):
                    self._loaded(app, site)
                    return True
            except (LookupError, comtypes.COMError, win32gui.error):
                continue        # still loading
        return None

    def look(self, app):
        """Raises LookupError if the window is gone, TimeoutError if it is there but does not answer."""
        for attempt in (1, 2):
            front, menus = self._find(app)
            try:
                return self._look(front, menus)
            except (comtypes.COMError, win32gui.error):
                time.sleep(.2)      # it may have been closing or changing at that moment
        if win32gui.IsWindow(front[0]):
            raise TimeoutError(app)
        raise LookupError(app)

    def _look(self, front, menus):
        if win32gui.IsIconic(front[0]):
            win32gui.ShowWindow(front[0], win32con.SW_SHOWNOACTIVATE)
        if front[3].startswith('Chrome_WidgetWin') and front[0] not in self.awake:
            self._wake(front[0])
        self.elements, controls, self.front, self.browser = {}, [], front[0], front[2][0] in BROWSERS
        for h, *_ in menus + [front]:
            found = self.ui.ElementFromHandle(h).FindAllBuildCache(uia.TreeScope_Descendants, self.visible, self.cache)
            for i in range(found.Length):
                element = found.GetElement(i)
                control = self._read(element)
                if control and control['uid'] not in self.elements:
                    self.elements[control['uid']] = element
                    controls.append(control)
        parts = {c['name'].split(' ', 1)[-1] for c in controls if c['role'] == 'slider' and self.elements[c['uid']].GetCachedPropertyValue(KIND) == SPINNER}
        for c in controls:
            if c['role'] == 'text_field' and c['name'] in parts and not c['value']:
                c['role'] = 'text'          # a date field on a web page: only its parts, such as "Month Arrival", take anything
        return dict(app=' '.join(front[2] + [front[3]]), title=front[1], controls=controls)

    def _browse(self, front, address):
        subprocess.Popen([psutil.Process(_owner(front[0])).exe(), address])

    def _loaded(self, app, site):
        """Wait up to eight seconds for the page itself, and until it has held still for about a second."""
        size = still = 0
        for _ in range(26):
            try:
                controls = self.look(app)['controls']
            except TimeoutError:        # busy, as heavy pages are while they load
                controls = []
            page = [n for n, c in enumerate(controls) if c['role'] == 'text' and '://' in str(c['value']) and site in c['value']]
            now = len(controls) - page[0] if page else 0
            still = still + 1 if now > 1 and now == size else 0
            if still == 3:
                return
            size = now
            time.sleep(.3)

    def find(self, app, words):
        """Bring the best match for a name into view, wherever it is in the window. Returns every match as (role, name), best first."""
        front, _ = self._find(app)
        named = self.ui.CreatePropertyConditionEx(NAME, words, 1 | 2)       # ignore capitals, match part of the name
        found = self.ui.ElementFromHandle(front[0]).FindAllBuildCache(uia.TreeScope_Descendants, named, self.cache)
        hits = [(self._read(found.GetElement(i)), found.GetElement(i)) for i in range(found.Length)]
        hits = sorted((h for h in hits if h[0] and not h[0].get('secret')),
                      key=lambda h: (h[0]['name'].casefold() != words.casefold(), h[0]['role'] == 'text', len(h[0]['name'])))
        if hits and hits[0][1].GetCachedPropertyValue(OFFSCREEN):
            into_view = self._pattern(hits[0][1], 'ScrollItem')
            if into_view:
                into_view.ScrollIntoView()
                time.sleep(.3)
        return [(c['role'], c['name']) for c, _ in hits]

    def read(self, app):
        """The longest text in the window, which is the page or document. Password fields give no text."""
        front, _ = self._find(app)
        found = self.ui.ElementFromHandle(front[0]).FindAllBuildCache(uia.TreeScope_Descendants, self.ui.CreatePropertyCondition(KIND, DOCUMENT), self.cache)
        return max((self._document(found.GetElement(i)) for i in range(found.Length)), key=len, default='')

    def scroll(self, app, direction):
        """Move the largest scrolling area by about a screen. False if it is already at that end."""
        front, _ = self._find(app)
        found = self.ui.ElementFromHandle(front[0]).FindAllBuildCache(
            uia.TreeScope_Subtree, self.ui.CreateAndCondition(self.visible, self.ui.CreatePropertyCondition(SCROLLS, True)), self.cache)
        size = lambda e: (e.GetCachedPropertyValue(BOX) or (0, 0, 0, 0))[2] * (e.GetCachedPropertyValue(BOX) or (0, 0, 0, 0))[3]
        area = max((found.GetElement(i) for i in range(found.Length)), key=size, default=None)
        if area is None:
            return False
        area = self._pattern(area, 'Scroll')
        start = area.CurrentVerticalScrollPercent
        area.Scroll(2, 3 if direction == 'down' else 0)     # sideways: not at all. Up or down: a large step
        time.sleep(.3)
        return area.CurrentVerticalScrollPercent != start

    def _wake(self, handle):
        """Browsers, and apps built on them, list a page's controls only after something has asked. So ask, and wait."""
        page, anything = self.ui.CreatePropertyCondition(KIND, DOCUMENT), self.ui.CreateTrueCondition()
        for _ in range(20):
            found = self.ui.ElementFromHandle(handle).FindFirst(uia.TreeScope_Descendants, page)
            if found and found.FindFirst(uia.TreeScope_Children, anything):
                break
            time.sleep(.1)
        self.awake.add(handle)

    def act(self, app, control, action, value):
        element = self.elements.get(control['uid'])
        try:
            now = element and self._read(element.BuildUpdatedCache(self.cache))
        except comtypes.COMError:
            now = None
        if (not now or now.get('secret') or not now['enabled']
                or (now['role'], now['name']) != (control['role'], control['name'])):
            raise LookupError('the control has changed or gone')
        self._run(lambda: getattr(self, '_' + action)(element, now, value))

    # Controls

    def _read(self, element):
        """One control as a plain dict, or None for something Finch does not use."""
        get = element.GetCachedPropertyValue
        kind = get(KIND)
        role, uid = ROLES.get(kind), tuple(element.GetRuntimeId() or ())
        if kind == CUSTOM and get(HAS_VALUE) and not get(READ_ONLY) and get(NAME):
            role = 'text_field'
        if not role or not uid:
            return None         # the parts inside an older dropdown or slider have no id
        control = dict(uid=uid, role=role, name=(get(NAME) or '').strip(), value=None, enabled=bool(get(ENABLED)))
        if get(SECRET):
            return dict(control, secret=True)
        writable = get(HAS_VALUE) and not get(READ_ONLY)
        if get(HAS_TOGGLE) and (role in ('button', 'toggle') or role == 'item' and not get(HAS_SELECT) and not get(HAS_PRESS)):
            control.update(role='toggle', value={0: 'off', 1: 'on'}.get(get(TOGGLE), 'mixed'))
        elif role == 'radio':
            control['value'] = 'on' if get(SELECTED) else 'off'
        elif role in ('text_field', 'document') or kind == DATA_ITEM and writable:
            text = get(VALUE) if get(HAS_VALUE) else self._document(element)
            # Text that cannot be changed is shown as text, so Claude does not try to type in it.
            control.update(role=('document' if role == 'document' else 'text_field') if writable else 'text',
                           value=(text or '')[:MAX_VALUE])
        elif role == 'slider':
            if kind == SPINNER and control['name'].startswith('AM/PM'):
                control['name'] += ' (1 is AM, 2 is PM)'
            control['value'] = f'{get(RANGE):g}' if get(HAS_RANGE) else get(VALUE)
            aria = get(ARIA) or ''
            if kind == SPINNER and aria and (not get(VALUE) if get(HAS_TEXT) else 'valuenow=0' in aria and 'valuetext' not in aria):
                control['value'] = ''           # on a web page an empty box, or part of a date or time, counts as 0
        elif role == 'dropdown':
            control.update(role='text_field' if writable and get(HAS_TEXT) else 'dropdown', value=get(VALUE))      # a search box with suggestions is no list
            if not get(HAS_VALUE):
                chosen = self._pattern(element, 'Selection')
                chosen = chosen and chosen.GetCurrentSelection()
                control['value'] = chosen.GetElement(0).CurrentName if chosen and chosen.Length else None
        elif kind in (LIST_ITEM, DATA_ITEM) and not get(HAS_SELECT) and not get(HAS_PRESS):
            control['role'] = 'text'        # a plain list or table on a web page
        elif role in ('item', 'tab') and get(HAS_SELECT) and get(SELECTED):
            control['value'] = 'selected'
        return control if control['name'] or control['value'] or control['role'] != 'text' else None

    @staticmethod
    def _pattern(element, name):
        """A way of using a control, such as Invoke or Toggle, or None if it does not offer it."""
        found = element.GetCurrentPattern(getattr(uia, f'UIA_{name}PatternId'))
        return found.QueryInterface(getattr(uia, f'IUIAutomation{name}Pattern')) if found else None

    def _document(self, element):
        text = self._pattern(element, 'Text')
        return text.DocumentRange.GetText(MAX_VALUE) if text else ''

    @staticmethod
    def _run(action):
        """Some presses do not return until the pop-up they open is closed, so do not wait for ever."""
        errors = []

        def work():
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            try:
                action()
            except Exception as e:
                errors.append(e)
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(1.5)
        if errors:
            raise errors[0]

    def _press(self, element, now, value):
        h = element.CurrentNativeWindowHandle
        if h and now['role'] == 'button' and 'button' in win32gui.GetClassName(h).lower():
            # A classic button. An Invoke that opens a pop-up would leave the app unreadable until it closes.
            win32gui.PostMessage(h, win32con.BM_CLICK, 0, 0)
            return
        invoke, select, expand = (self._pattern(element, n) for n in ('Invoke', 'SelectionItem', 'ExpandCollapse'))
        if now['role'] in ('item', 'tab') and select and now['value'] != 'selected':
            select.Select()
        elif now['role'] == 'menu' and expand and expand.CurrentExpandCollapseState != 3:   # 3: has nothing to open
            expand.Expand()
        elif invoke:
            invoke.Invoke()
        elif expand:
            expand.Collapse() if expand.CurrentExpandCollapseState == 1 else expand.Expand()
        else:
            raise LookupError('this control cannot be pressed')

    def _type(self, element, now, value):
        field = self._pattern(element, 'Value')
        if value and '\n' not in value and self.browser and element.CurrentClassName != 'OmniboxViewViews':
            field.SetValue(value[:-1])          # many pages ignore a field, or clear it later, if no key was pressed in it
            try:
                self._keys(element, [win32con.VK_END, value[-1]])
                return
            except LookupError:
                pass
        field.SetValue(value)
        h = element.CurrentNativeWindowHandle
        box = win32gui.GetParent(h) if h else 0
        if box and win32gui.GetClassName(box) == 'ComboBox':       # a save window keeps its own name for the file until it hears of the change
            win32gui.PostMessage(win32gui.GetParent(box), win32con.WM_COMMAND, win32api.MAKELONG(win32gui.GetDlgCtrlID(box), win32con.CBN_EDITCHANGE), box)

    def _enter(self, element, now, value):
        self._keys(element, [win32con.VK_RETURN])

    def _keys(self, element, keys):
        """Only if this very field has the keyboard, so that nothing can land in another window."""
        for _ in range(12):
            try:
                if win32gui.GetForegroundWindow() != self.front:
                    win32gui.SetForegroundWindow(self.front)
                element.SetFocus()
            except (win32gui.error, comtypes.COMError):
                pass
            time.sleep(.08)
            focused = self.ui.GetFocusedElement()
            if win32gui.GetForegroundWindow() == self.front and focused and self.ui.CompareElements(focused, element):
                for key in keys:
                    if win32gui.GetForegroundWindow() != self.front:
                        raise RuntimeError('another window came to the front while typing')
                    _tap(key)
                return
        raise LookupError('the field could not get the keyboard, because another window is in front')

    def table(self, app, address, text, ready):
        """Put a table into an empty Google sheet and give back what the sheet shows once ready(that) is true. The sheet is empty again afterwards
        and its tab closed, and the person has the old clipboard back. Every key goes to this one window with this one page, or nowhere."""
        self.open_page(app, address)
        for _ in range(20):
            page = next((str(c['value']) for c in self.look(app)['controls'] if c['role'] == 'text' and '://' in str(c['value'])), '')
            if '/spreadsheets/d/' in page:
                break
            time.sleep(.5)
        else:
            raise LookupError('Google asks to sign in' if 'accounts.google' in page else 'the empty sheet did not open')
        window, title = self.front, win32gui.GetWindowText(self.front)
        old = _clipboard()

        def press(*keys):
            for _ in range(15):
                if win32gui.GetForegroundWindow() == window:
                    break
                try:
                    win32gui.SetForegroundWindow(window)
                except win32gui.error:
                    pass
                time.sleep(.1)
            if win32gui.GetForegroundWindow() != window or win32gui.GetWindowText(window) != title:
                raise LookupError('another window or page came to the front')
            for key in keys:
                _tap(key, up=False)
            for key in reversed(keys):
                _tap(key, down=False)
        try:
            _clipboard([(win32con.CF_UNICODETEXT, text)])
            press(win32con.VK_CONTROL, ord('V'))
            shown = ''
            for wait in (2, 2, 3, 4, 6, 8):
                time.sleep(wait)
                _clipboard([(win32con.CF_UNICODETEXT, '')])
                press(win32con.VK_CONTROL, ord('C'))            # what was pasted is still selected
                time.sleep(.8)
                shown = dict(_clipboard()).get(win32con.CF_UNICODETEXT, '')
                if ready(shown):
                    break
            press(win32con.VK_DELETE)
            try:
                time.sleep(3)                               # Google saves it first
                press(win32con.VK_CONTROL, ord('W'))        # the tab that was opened for this
            except LookupError:
                pass                                        # the person is somewhere else by now: the tab stays
            return shown
        finally:
            _clipboard(old)

    def _switch(self, element, now, value):
        if now['role'] == 'radio':
            if value == 'off':
                raise LookupError('choose another option in the group instead')
            self._pattern(element, 'SelectionItem').Select()
            return
        toggle = self._pattern(element, 'Toggle')
        toggle.Toggle()
        if now['value'] == 'mixed' and toggle.CurrentToggleState != (value == 'on'):
            toggle.Toggle()

    def _slide(self, element, now, value):
        number, slider = float(value), self._pattern(element, 'RangeValue')
        if not slider:
            self._pattern(element, 'Value').SetValue(value)
        elif slider.CurrentMinimum <= number <= slider.CurrentMaximum:
            slider.SetValue(number)
            if element.CurrentControlType == SPINNER:
                time.sleep(.1)
                box, most = element.GetCurrentPropertyValue(HAS_TEXT), slider.CurrentMaximum
                empty = not element.GetCurrentPropertyValue(VALUE) if box else now['value'] == ''
                if slider.CurrentValue != number or empty:       # the parts of a date or time only listen to the keyboard
                    digits = f'{number:0{len(f"{most:.0f}") if most < 100 and not box else 1}.0f}'
                    self._keys(element, [ord('AP'[int(number) - 1])] if 'AM/PM' in now['name'] else [win32con.VK_NUMPAD0 + int(d) for d in digits])
        else:
            raise LookupError(f'use a number from {slider.CurrentMinimum:g} to {slider.CurrentMaximum:g}')

    def _choose(self, element, now, value):
        expand = self._pattern(element, 'ExpandCollapse')
        if not expand:          # older dropdowns take the option's name directly
            self._pattern(element, 'Value').SetValue(value)
            return
        with self._opened(element, expand) as options:
            hits = [o for o in options if o.CurrentName == value]
            if len(hits) != 1:
                raise LookupError('the options are: ' + ' | '.join(o.CurrentName for o in options[:40]))
            self._pattern(hits[0], 'SelectionItem').Select()

    @contextmanager
    def _opened(self, dropdown, expand):
        """The options of a dropdown, which most apps only offer while it is open."""
        try:
            for n in range(24):
                if n % 6 == 0 and expand.CurrentExpandCollapseState != 1:   # 1: open. It closes if another window comes forward
                    expand.Expand()
                time.sleep(.05)
                found = dropdown.FindAll(uia.TreeScope_Descendants, self.ui.CreatePropertyCondition(KIND, LIST_ITEM))
                if found.Length:
                    break
            yield [found.GetElement(i) for i in range(found.Length)]
        finally:
            try:
                expand.Collapse()
            except comtypes.COMError:
                pass            # choosing an option had already closed it

    # Pictures

    def picture(self, app):
        """The app's front window as an image, with password fields painted over."""
        h = self._find(app)[0][0]
        self.look(app)
        left, top, right, bottom = win32gui.GetWindowRect(h)
        size = right - left, bottom - top
        window = win32gui.GetWindowDC(h)
        screen = win32ui.CreateDCFromHandle(window)
        memory, bitmap = screen.CreateCompatibleDC(), win32ui.CreateBitmap()
        try:
            bitmap.CreateCompatibleBitmap(screen, *size)
            memory.SelectObject(bitmap)
            if not ctypes.windll.user32.PrintWindow(h, memory.GetSafeHdc(), 2):     # 2: include modern app content
                raise RuntimeError('Windows could not take the picture')
            image = Image.frombuffer('RGB', size, bitmap.GetBitmapBits(True), 'raw', 'BGRX', 0, 1).copy()
        finally:
            memory.DeleteDC()
            screen.DeleteDC()
            win32gui.ReleaseDC(h, window)
            win32gui.DeleteObject(bitmap.GetHandle())
        for element in self.elements.values():
            if element.GetCachedPropertyValue(SECRET):
                x, y, wide, high = element.GetCachedPropertyValue(BOX)
                ImageDraw.Draw(image).rectangle((x - left, y - top, x - left + wide, y - top + high), fill='black')
        return image


def recorder(folder, desktop):
    """Return a log function for Session that saves each task as training data: steps.jsonl and a picture per step."""
    folder = Path(folder) / time.strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    pictures = []

    def log(event):
        event = dict(event, time=round(time.time(), 2))
        if event['event'] == 'step':
            pictures.append(f'{len(pictures) + 1:03}.png')
            try:
                desktop.picture(event['app']).save(folder / pictures[-1])
                event['picture'] = pictures[-1]
            except Exception as e:      # a missing picture must not stop the task
                event['picture_error'] = str(e)
        with open(folder / 'steps.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(event, ensure_ascii=False) + '\n')
    log.folder = folder
    return log
