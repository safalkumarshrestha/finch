"""The assistant's window: type or say a task, approve the plan, watch it work."""
import ctypes
import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

from finch import assistant
from finch.ai import brain
from finch.websites import builder
from finch.ai import providers
from finch.apps import voice

RECORDINGS = Path.home() / '.finch' / 'recordings'
HEADINGS = {'plan': 'Is this plan right?', 'risky': 'Careful: check this step', 'app': 'Use another app?',
            'action': 'Do this step?', 'page': 'Open this web page?'}
BUTTONS = {'plan': ('Start', 'Cancel')}
# Anthropic does not let an app use the Claude plans of its users: they need their own API key. The owner of a PC can switch on
# their own plan, for their own use, by making this file.
OWN_PLAN = Path.home() / '.finch' / 'use-my-claude-plan'
SHARED = getattr(sys, 'frozen', False) or os.environ.get('FINCH_SHARED', '').lower() in ('1', 'true', 'yes')

THEME = {
    'bg': '#0c0f14',
    'surface': '#151a22',
    'surface_alt': '#10141b',
    'border': '#252c38',
    'border_focus': '#10b981',
    'ink': '#f1f5f9',
    'sub': '#94a3b8',
    'muted': '#64748b',
    'accent': '#10b981',
    'accent_fill': '#059669',
    'accent_hover': '#10b981',
    'accent_press': '#047857',
    'accent_disabled': '#162520',
    'accent_disabled_fg': '#4a6b60',
    'soft': '#1c222d',
    'soft_hover': '#242c3a',
    'soft_border': '#2c3545',
    'soft_disabled': '#131720',
    'danger_bg': '#28151b',
    'danger_hover': '#361b23',
    'danger_border': '#6e2232',
    'danger_fg': '#fda4af',
    'warn': '#f59e0b',
    'warn_bg': '#1f1912',
    'warn_border': '#8a5a14',
    'info': '#38bdf8',
    'error': '#fb7185',
    'scroll': '#2e3848',
    'scroll_hover': '#475569',
}


def _dark_titlebar(root):
    if sys.platform != 'win32':
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        dark = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


class _BrowserDesktop:
    """Fallback desktop for macOS and Linux: opens websites in the default browser; native app control stays Windows-only."""

    def can_open(self, app):
        return app in assistant.BROWSERS

    def apps(self):
        return []

    def open(self, app):
        if app in assistant.BROWSERS:
            return
        raise assistant.Stop('App automation is currently available on Windows only. Website building and web pages work here.')

    def open_page(self, app, address):
        if not webbrowser.open(address):
            raise assistant.Stop(f'Could not open {address} in your browser.')
        return True

    def look(self, app):
        raise assistant.Stop('App automation is currently available on Windows only. Website building and web pages work here.')

    def act(self, app, control, action, value):
        self.look(app)

    def find(self, app, words):
        return []

    def scroll(self, app, direction):
        return False


def _rounded_img(w, h, radius, fill, border=None, border_width=1):
    w, h = max(2, int(w)), max(2, int(h))
    s = 2
    img = Image.new('RGBA', (w * s, h * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = border_width * s if border else 0
    box = (pad // 2, pad // 2, w * s - 1 - pad // 2, h * s - 1 - pad // 2)
    draw.rounded_rectangle(box, radius=max(2, int(radius * s)), fill=fill,
                           outline=border, width=max(1, int(border_width * s)) if border else 0)
    return ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))


class RoundCard(tk.Canvas):
    """Anti-aliased rounded container with an inner Frame."""

    def __init__(self, master, parent_bg, fill, border, radius=14, pad=12, auto_height=True, auto_width=False, border_width=1):
        super().__init__(master, bg=parent_bg, highlightthickness=0, bd=0)
        self._fill, self._border, self._radius, self._pad = fill, border, radius, pad
        self._auto_height, self._auto_width, self._border_width = auto_height, auto_width, border_width
        self._img = None
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, anchor='nw', window=self.body)
        self.bind('<Configure>', self._on_resize)
        if auto_height or auto_width:
            self.body.bind('<Configure>', self._on_body_resize)

    def _draw(self, w, h):
        if w < 4 or h < 4:
            return
        self._img = _rounded_img(w, h, self._radius, self._fill, self._border, self._border_width)
        self.delete('bg')
        self.create_image(0, 0, anchor='nw', image=self._img, tags='bg')
        self.tag_lower('bg')

    def _on_resize(self, e):
        self._draw(e.width, e.height)
        if self._auto_width:
            return
        iw = max(1, e.width - 2 * self._pad)
        if self._auto_height:
            self.itemconfigure(self._win, width=iw)
        else:
            self.itemconfigure(self._win, width=iw, height=max(1, e.height - 2 * self._pad))

    def _on_body_resize(self, e):
        cfg = {}
        if self._auto_height:
            req_h = e.height + 2 * self._pad
            if abs(self.winfo_height() - req_h) > 1 or int(float(self['height'])) != req_h:
                cfg['height'] = req_h
        if self._auto_width:
            req_w = e.width + 2 * self._pad
            if abs(self.winfo_width() - req_w) > 1 or int(float(self['width'])) != req_w:
                cfg['width'] = req_w
        if cfg:
            self.configure(**cfg)
            self._draw(cfg.get('width', max(self.winfo_width(), 20)), cfg.get('height', max(self.winfo_height(), 20)))

    def set_appearance(self, fill=None, border=None, border_width=None):
        if fill is not None:
            self._fill = fill
            self.body.configure(bg=fill)
        if border is not None:
            self._border = border
        if border_width is not None:
            self._border_width = border_width
        self._draw(self.winfo_width(), self.winfo_height())


class PillButton(tk.Canvas):
    """Smooth anti-aliased rounded button supporting text, state, takefocus, and .invoke()."""

    def __init__(self, master, parent_bg, text, command, variant='secondary', scale=1.0, takefocus=1):
        self._font = tkfont.Font(family='Segoe UI Semibold', size=10)
        self._px, self._py = int(18 * scale), int(8 * scale)
        self._radius = int(10 * scale)
        self._text, self._command, self._variant = text, command, variant
        self._state = 'normal'
        self._hover = self._pressed = False
        self._img = None
        w, h = self._measure()
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0,
                         takefocus=takefocus, cursor='hand2')
        self.bind('<Enter>', lambda e: self._set_hover(True))
        self.bind('<Leave>', lambda e: self._set_hover(False))
        self.bind('<ButtonPress-1>', lambda e: self._on_press(True))
        self.bind('<ButtonRelease-1>', self._on_release)
        if takefocus:
            self.bind('<Return>', lambda e: self.invoke())
            self.bind('<space>', lambda e: self.invoke())
        self._render()

    def _measure(self):
        return self._font.measure(self._text) + 2 * self._px, self._font.metrics('linespace') + 2 * self._py

    def _colors(self):
        t = THEME
        if self._state == 'disabled':
            if self._variant == 'primary':
                return t['accent_disabled'], t['accent_disabled_fg'], None
            return t['soft_disabled'], t['muted'], t['border']
        if self._variant == 'primary':
            fill = t['accent_press'] if self._pressed else t['accent_hover'] if self._hover else t['accent_fill']
            return fill, '#ffffff', None
        if self._variant == 'danger':
            fill = t['danger_hover'] if self._hover or self._pressed else t['danger_bg']
            return fill, t['danger_fg'], t['danger_border']
        fill = t['soft_hover'] if self._hover or self._pressed else t['soft']
        return fill, t['ink'], t['soft_border']

    def _render(self):
        w, h = self._measure()
        self.configure(width=w, height=h, cursor='hand2' if self._state == 'normal' else 'arrow')
        fill, fg, border = self._colors()
        self._img = _rounded_img(w, h, self._radius, fill, border, 1)
        self.delete('all')
        self.create_image(0, 0, anchor='nw', image=self._img)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=self._font)

    def _set_hover(self, on):
        self._hover = on
        if not on:
            self._pressed = False
        self._render()

    def _on_press(self, down):
        if self._state == 'normal':
            self._pressed = down
            self._render()

    def _on_release(self, e):
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        was_pressed = self._pressed
        self._pressed = False
        self._render()
        if was_pressed and inside and self._state == 'normal' and self._command:
            self._command()

    def invoke(self):
        if self._state == 'normal' and self._command:
            self._command()

    def __getitem__(self, key):
        if key == 'text':
            return self._text
        if key == 'state':
            return self._state
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if key == 'text':
            self._text = value
            self._render()
        elif key == 'state':
            self._state = value
            self._render()
        else:
            super().__setitem__(key, value)


class ToggleSwitch(tk.Canvas):
    """Modern pill toggle switch bound to a BooleanVar."""

    def __init__(self, master, parent_bg, text, variable, scale=1.0):
        self._var, self._text, self._scale = variable, text, scale
        self._font = tkfont.Font(family='Segoe UI', size=9)
        self._tw, self._th = int(32 * scale), int(18 * scale)
        self._gap = int(8 * scale)
        w = self._tw + self._gap + self._font.measure(text) + int(4 * scale)
        h = max(self._th, self._font.metrics('linespace')) + int(4 * scale)
        super().__init__(master, width=w, height=h, bg=parent_bg, highlightthickness=0, bd=0, cursor='hand2')
        self._img = None
        self.bind('<Button-1>', lambda e: self._var.set(not self._var.get()))
        self._trace = self._var.trace_add('write', lambda *_: self._render())
        self.bind('<Destroy>', self._cleanup)
        self._render()

    def _cleanup(self, e):
        if e.widget is self and self._trace:
            try:
                self._var.trace_remove('write', self._trace)
            except tk.TclError:
                pass
            self._trace = None

    def _render(self):
        t, on = THEME, bool(self._var.get())
        h = int(self['height'])
        ty = (h - self._th) // 2
        track_fill = t['accent_fill'] if on else t['soft']
        track_border = None if on else t['soft_border']
        self._img = _rounded_img(self._tw, self._th, self._th // 2, track_fill, track_border, 1)
        self.delete('all')
        self.create_image(0, ty, anchor='nw', image=self._img)
        pad = int(3 * self._scale)
        d = self._th - 2 * pad
        kx = self._tw - pad - d if on else pad
        self.create_oval(kx, ty + pad, kx + d, ty + pad + d, fill='#ffffff' if on else t['sub'], outline='')
        self.create_text(self._tw + self._gap, h // 2, anchor='w', text=self._text, fill=t['sub'], font=self._font)


class SlimScroll(tk.Canvas):
    """Minimal rounded scrollbar that hides its thumb when content fits."""

    def __init__(self, master, bg, command, scale=1.0):
        super().__init__(master, width=max(6, int(7 * scale)), height=1, bg=bg, highlightthickness=0, bd=0)
        self._command, self._first, self._last = command, 0.0, 1.0
        self._hover = False
        self._drag_y = None
        self.bind('<Configure>', lambda e: self._draw())
        self.bind('<Enter>', lambda e: self._set_hover(True))
        self.bind('<Leave>', lambda e: self._set_hover(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<B1-Motion>', self._drag)

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def set(self, first, last):
        self._first, self._last = float(first), float(last)
        self._draw()

    def _draw(self):
        self.delete('all')
        if self._first <= 0.0 and self._last >= 1.0:
            return
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or h < 8:
            return
        y1 = max(2, int(self._first * h))
        y2 = min(h - 2, max(y1 + 18, int(self._last * h)))
        color = THEME['scroll_hover'] if self._hover else THEME['scroll']
        self.create_rectangle(1, y1, w - 1, y2, fill=color, outline='')

    def _press(self, e):
        h = max(1, self.winfo_height())
        self._drag_y = e.y
        self._command('moveto', max(0.0, min(1.0, e.y / h - (self._last - self._first) / 2)))

    def _drag(self, e):
        if self._drag_y is None:
            return
        h = max(1, self.winfo_height())
        self._command('moveto', max(0.0, min(1.0, self._first + (e.y - self._drag_y) / h)))
        self._drag_y = e.y


class ApprovalPanel(RoundCard):
    """Styled confirmation card supporting panel['text'] and panel['style'] for tests."""

    def __init__(self, master, parent_bg, scale, on_yes, on_no):
        super().__init__(master, parent_bg, THEME['surface'], THEME['accent'], radius=int(14 * scale), pad=int(14 * scale), auto_height=True)
        self._title_text = ''
        self._style_name = 'Card.TLabelframe'
        self.body.columnconfigure(0, weight=1)

        head = tk.Frame(self.body, bg=THEME['surface'])
        head.grid(row=0, column=0, sticky='ew', pady=(0, int(10 * scale)))
        head.columnconfigure(1, weight=1)
        dot_s = int(8 * scale)
        self._badge = tk.Canvas(head, width=dot_s, height=dot_s, bg=THEME['surface'], highlightthickness=0)
        self._badge.grid(row=0, column=0, padx=(0, int(8 * scale)))
        self._badge_id = self._badge.create_oval(0, 0, dot_s, dot_s, fill=THEME['accent'], outline='')
        self._title = tk.Label(head, text='', bg=THEME['surface'], fg=THEME['ink'], font=('Segoe UI Semibold', 11), anchor='w')
        self._title.grid(row=0, column=1, sticky='w')
        self._tag = tk.Label(head, text='Review plan', bg=THEME['soft'], fg=THEME['accent'],
                             font=('Segoe UI Semibold', 8), padx=int(8 * scale), pady=int(2 * scale))
        self._tag.grid(row=0, column=2, sticky='e')

        q_wrap = tk.Frame(self.body, bg=THEME['surface_alt'], highlightthickness=1, highlightbackground=THEME['border'])
        q_wrap.grid(row=1, column=0, sticky='ew')
        q_wrap.columnconfigure(0, weight=1)
        self.question = tk.Text(q_wrap, height=3, wrap='word', font=('Segoe UI', 10), relief='flat', bd=0,
                                bg=THEME['surface_alt'], fg=THEME['ink'], state='disabled', takefocus=0,
                                padx=int(10 * scale), pady=int(8 * scale), spacing1=2, spacing3=2)
        self.question.grid(row=0, column=0, sticky='ew')
        q_scroll = SlimScroll(q_wrap, THEME['surface_alt'], self.question.yview, scale)
        q_scroll.grid(row=0, column=1, sticky='ns', padx=(0, 3), pady=4)
        self.question['yscrollcommand'] = q_scroll.set

        btns = tk.Frame(self.body, bg=THEME['surface'])
        btns.grid(row=2, column=0, sticky='e', pady=(int(12 * scale), 0))
        # Neither button takes the keyboard, so a key pressed in another app can never approve something.
        self.yes = PillButton(btns, THEME['surface'], 'Allow', on_yes, 'primary', scale, takefocus=0)
        self.no = PillButton(btns, THEME['surface'], "Don't allow", on_no, 'secondary', scale, takefocus=0)
        self.no.pack(side='left', padx=(0, int(8 * scale)))
        self.yes.pack(side='left')
        self._head, self._btns = head, btns

    def _apply_style(self, name):
        self._style_name = name
        warn = name == 'Warn.TLabelframe'
        t = THEME
        bg = t['warn_bg'] if warn else t['surface']
        border = t['warn_border'] if warn else t['accent']
        accent = t['warn'] if warn else t['accent']
        self.set_appearance(fill=bg, border=border)
        for w in (self._head, self._badge, self._title, self._btns):
            w.configure(bg=bg)
        self._badge.itemconfigure(self._badge_id, fill=accent)
        self._title.configure(fg=t['warn'] if warn else t['ink'])
        self._tag.configure(text='Check carefully' if warn else 'Review', fg=accent, bg=t['soft'])
        self.yes.configure(bg=bg)
        self.no.configure(bg=bg)

    def __getitem__(self, key):
        if key == 'text':
            return self._title_text
        if key == 'style':
            return self._style_name
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if key == 'text':
            self._title_text = value
            self._title.configure(text=value)
        elif key == 'style':
            self._apply_style(value)
        else:
            super().__setitem__(key, value)


class ConnectionsDialog(tk.Toplevel):
    """Modal window to configure and test Ollama, Claude, Gemini, ChatGPT, and custom OpenAI-compatible LLMs."""

    def __init__(self, master, on_saved, scale=1.0):
        super().__init__(master)
        self._on_saved, self._scale = on_saved, scale
        self._data = providers.load_config()
        self._selected = self._data.get('active', 'auto')
        self._show_key = False
        self._test_queue = queue.Queue()
        self._poll_id = None

        t = THEME
        _dark_titlebar(self)
        self.title('AI Connections')
        self.configure(bg=t['bg'])
        self.transient(master)
        self.grab_set()
        w, h = int(720 * scale), int(510 * scale)
        mx = master.winfo_rootx() + max(0, (master.winfo_width() - w) // 2)
        my = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 2)
        self.geometry(f'{w}x{h}+{mx}+{my}')
        self.minsize(int(640 * scale), int(460 * scale))
        self.protocol('WM_DELETE_WINDOW', self._close)
        self.bind('<Escape>', lambda e: self._close())

        outer = tk.Frame(self, bg=t['bg'], padx=int(18 * scale), pady=int(16 * scale))
        outer.pack(fill='both', expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)

        head = tk.Frame(outer, bg=t['bg'])
        head.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, int(12 * scale)))
        tk.Label(head, text='Connect AI Models', bg=t['bg'], fg=t['ink'], font=('Segoe UI Semibold', 14)).pack(anchor='w')
        tk.Label(head, text='Keys and URLs stay on this PC in ~/.finch/providers.json.',
                 bg=t['bg'], fg=t['sub'], font=('Segoe UI', 9)).pack(anchor='w', pady=(2, 0))

        # Left sidebar
        side = RoundCard(outer, t['bg'], t['surface_alt'], t['border'], radius=int(12 * scale), pad=int(8 * scale), auto_height=False)
        outer.columnconfigure(0, weight=0, minsize=int(170 * scale))
        side.configure(width=int(170 * scale))
        side.grid(row=1, column=0, sticky='ns', padx=(0, int(12 * scale)))
        self._nav_buttons = {}
        for pid in providers.PRESETS:
            row_btn = self._make_nav_item(side.body, pid)
            row_btn.pack(fill='x', pady=(0, int(4 * scale)))
            self._nav_buttons[pid] = row_btn

        # Right form card
        form_card = RoundCard(outer, t['bg'], t['surface'], t['border'], radius=int(12 * scale), pad=int(16 * scale), auto_height=False)
        form_card.grid(row=1, column=1, sticky='nsew')
        form_card.body.columnconfigure(0, weight=1)
        self._form = form_card.body

        self._p_title = tk.Label(self._form, text='', bg=t['surface'], fg=t['ink'], font=('Segoe UI Semibold', 13), anchor='w')
        self._p_title.grid(row=0, column=0, sticky='w')
        self._p_sub = tk.Label(self._form, text='', bg=t['surface'], fg=t['sub'], font=('Segoe UI', 9), anchor='w')
        self._p_sub.grid(row=1, column=0, sticky='w', pady=(2, int(12 * scale)))

        self._fields_wrap = tk.Frame(self._form, bg=t['surface'])
        self._fields_wrap.grid(row=2, column=0, sticky='nsew')
        self._fields_wrap.columnconfigure(0, weight=1)

        self._v_label = tk.StringVar()
        self._v_url = tk.StringVar()
        self._v_key = tk.StringVar()
        self._v_model = tk.StringVar()

        self._auto_note = tk.Label(
            self._fields_wrap,
            text='Automatically picks your saved Anthropic/OpenAI/Gemini key\n'
                 'if set, or falls back to Ollama running locally on this PC.\n\n'
                 'Choose a specific provider on the left to configure keys,\n'
                 'local Ollama models, or OpenAI-compatible endpoints.',
            bg=t['surface'], fg=t['sub'], font=('Segoe UI', 10), justify='left', anchor='w',
        )

        self._label_box, self._label_entry = self._field(self._fields_wrap, 'Provider Name (e.g. OpenRouter, Groq, LM Studio)', self._v_label)
        self._url_box, self._url_entry = self._field(self._fields_wrap, 'Base URL', self._v_url)
        self._key_box, self._key_entry, self._eye_btn = self._secret_field(self._fields_wrap, 'API Key', self._v_key)
        self._model_box, self._model_entry = self._field(self._fields_wrap, 'Model ID', self._v_model)

        self._chips_label = tk.Label(self._fields_wrap, text='Quick select model', bg=t['surface'], fg=t['muted'], font=('Segoe UI', 8))
        self._chips_frame = tk.Frame(self._fields_wrap, bg=t['surface'])

        self._test_status = tk.Label(self._form, text='', bg=t['surface'], fg=t['sub'], font=('Segoe UI', 9),
                                     anchor='w', justify='left', wraplength=int(420 * scale))
        self._test_status.grid(row=3, column=0, sticky='ew', pady=(int(10 * scale), 0))

        self._form.rowconfigure(2, weight=1)

        footer = tk.Frame(outer, bg=t['bg'])
        footer.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(int(12 * scale), 0))
        footer.columnconfigure(1, weight=1)
        self._test_btn = PillButton(footer, t['bg'], 'Test connection', self._run_test, 'secondary', scale)
        self._test_btn.grid(row=0, column=0, sticky='w')
        right = tk.Frame(footer, bg=t['bg'])
        right.grid(row=0, column=2, sticky='e')
        PillButton(right, t['bg'], 'Cancel', self._close, 'secondary', scale).pack(side='left', padx=(0, int(8 * scale)))
        self._save_btn = PillButton(right, t['bg'], 'Save & Use', self._save, 'primary', scale)
        self._save_btn.pack(side='left')

        self._select(self._selected)
        self._poll()

    def _make_nav_item(self, parent, pid):
        t, s = THEME, self._scale
        frame = tk.Frame(parent, bg=t['surface_alt'], padx=int(10 * s), pady=int(8 * s), cursor='hand2')
        dot = tk.Canvas(frame, width=int(8 * s), height=int(8 * s), bg=t['surface_alt'], highlightthickness=0)
        dot.pack(side='left', padx=(0, int(8 * s)))
        dot_id = dot.create_oval(0, 0, int(8 * s), int(8 * s), fill=t['muted'], outline='')
        lbl = tk.Label(frame, text=providers.PRESETS[pid]['label'].split(' (')[0], bg=t['surface_alt'], fg=t['sub'],
                       font=('Segoe UI Semibold', 9), anchor='w')
        lbl.pack(side='left', fill='x', expand=True)
        for w in (frame, dot, lbl):
            w.bind('<Button-1>', lambda e, p=pid: self._select(p))
        frame._dot, frame._dot_id, frame._lbl = dot, dot_id, lbl
        return frame

    def _field(self, parent, label, var):
        t, s = THEME, self._scale
        box = tk.Frame(parent, bg=t['surface'])
        tk.Label(box, text=label, bg=t['surface'], fg=t['sub'], font=('Segoe UI', 9)).pack(anchor='w', pady=(0, int(3 * s)))
        wrap = tk.Frame(box, bg=t['surface_alt'], highlightthickness=1, highlightbackground=t['border'])
        wrap.pack(fill='x')
        entry = tk.Entry(wrap, textvariable=var, relief='flat', bd=0, bg=t['surface_alt'], fg=t['ink'],
                         insertbackground=t['accent'], font=('Segoe UI', 10))
        entry.pack(fill='x', padx=int(8 * s), pady=int(6 * s))
        entry.bind('<FocusIn>', lambda e: wrap.configure(highlightbackground=t['border_focus']))
        entry.bind('<FocusOut>', lambda e: wrap.configure(highlightbackground=t['border']))
        return box, entry

    def _secret_field(self, parent, label, var):
        t, s = THEME, self._scale
        box = tk.Frame(parent, bg=t['surface'])
        tk.Label(box, text=label, bg=t['surface'], fg=t['sub'], font=('Segoe UI', 9)).pack(anchor='w', pady=(0, int(3 * s)))
        wrap = tk.Frame(box, bg=t['surface_alt'], highlightthickness=1, highlightbackground=t['border'])
        wrap.pack(fill='x')
        wrap.columnconfigure(0, weight=1)
        entry = tk.Entry(wrap, textvariable=var, show='•', relief='flat', bd=0, bg=t['surface_alt'], fg=t['ink'],
                         insertbackground=t['accent'], font=('Segoe UI', 10))
        entry.grid(row=0, column=0, sticky='ew', padx=(int(8 * s), int(4 * s)), pady=int(6 * s))
        entry.bind('<FocusIn>', lambda e: wrap.configure(highlightbackground=t['border_focus']))
        entry.bind('<FocusOut>', lambda e: wrap.configure(highlightbackground=t['border']))
        eye = PillButton(wrap, t['surface_alt'], 'Show', self._toggle_key, 'secondary', s * 0.85, takefocus=0)
        eye.grid(row=0, column=1, padx=int(4 * s), pady=int(2 * s))
        return box, entry, eye

    def _toggle_key(self):
        self._show_key = not self._show_key
        self._key_entry.configure(show='' if self._show_key else '•')
        self._eye_btn['text'] = 'Hide' if self._show_key else 'Show'

    def _stash_current(self):
        pid = self._selected
        if pid in self._data['providers']:
            self._data['providers'][pid] = {
                'label': self._v_label.get().strip() or providers.PRESETS[pid]['label'],
                'base_url': self._v_url.get().strip(),
                'api_key': self._v_key.get().strip(),
                'model': self._v_model.get().strip(),
            }

    def _refresh_nav(self):
        t = THEME
        for pid, btn in self._nav_buttons.items():
            sel = pid == self._selected
            bg = t['soft'] if sel else t['surface_alt']
            cfg = self._data['providers'].get(pid, {})
            ready = (pid in ('auto', 'ollama')) or bool(providers.effective_key(pid, cfg)) or (pid == 'other' and bool(cfg.get('base_url') and cfg.get('model')))
            dot_c = t['accent'] if sel else ('#34d399' if ready else t['muted'])
            btn.configure(bg=bg)
            btn._dot.configure(bg=bg)
            btn._dot.itemconfigure(btn._dot_id, fill=dot_c)
            btn._lbl.configure(bg=bg, fg=t['ink'] if sel else t['sub'])

    def _render_chips(self, models):
        t, s = THEME, self._scale
        for w in self._chips_frame.winfo_children():
            w.destroy()
        shown = models[:6]
        if not shown:
            self._chips_label.pack_forget()
            self._chips_frame.pack_forget()
            return
        self._chips_label.pack(anchor='w', pady=(int(10 * s), int(5 * s)))
        self._chips_frame.pack(fill='x')
        row_frame = tk.Frame(self._chips_frame, bg=t['surface'])
        row_frame.pack(fill='x', pady=(0, int(4 * s)))
        used, limit = 0, int(430 * s)
        for m in shown:
            chip = PillButton(row_frame, t['surface'], m, lambda name=m: self._v_model.set(name), 'secondary', s * 0.78, takefocus=0)
            cw = chip.winfo_reqwidth() + int(6 * s)
            if used and used + cw > limit:
                row_frame = tk.Frame(self._chips_frame, bg=t['surface'])
                row_frame.pack(fill='x', pady=(0, int(4 * s)))
                chip.destroy()
                chip = PillButton(row_frame, t['surface'], m, lambda name=m: self._v_model.set(name), 'secondary', s * 0.78, takefocus=0)
                used = 0
            chip.pack(side='left', padx=(0, int(6 * s)))
            used += cw

    def _select(self, pid):
        self._stash_current()
        self._selected = pid
        preset = providers.PRESETS[pid]
        self._p_title.configure(text=preset['label'])
        self._p_sub.configure(text=preset['subtitle'])
        self._test_status.configure(text='', fg=THEME['sub'])

        for w in (self._auto_note, self._label_box, self._url_box, self._key_box, self._model_box, self._chips_label, self._chips_frame):
            w.pack_forget()

        s = self._scale
        if pid == 'auto':
            self._auto_note.pack(fill='x', pady=(int(4 * s), 0))
        else:
            cfg = self._data['providers'][pid]
            self._v_label.set(cfg.get('label', preset['label']))
            self._v_url.set(cfg.get('base_url', preset['base_url']))
            self._v_key.set(cfg.get('api_key', ''))
            self._v_model.set(cfg.get('model', preset['model']))
            if pid == 'other':
                self._label_box.pack(fill='x', pady=(0, int(8 * s)))
            self._url_box.pack(fill='x', pady=(0, int(8 * s)))
            if pid != 'ollama':
                self._key_box.pack(fill='x', pady=(0, int(8 * s)))
            self._model_box.pack(fill='x')
            self._render_chips(preset['models'])
        self._refresh_nav()

    def _run_test(self):
        self._stash_current()
        pid = self._selected
        cfg = self._data['providers'] if pid == 'auto' else self._data['providers'][pid]
        self._test_btn['state'] = 'disabled'
        self._test_status.configure(text='Testing connection...', fg=THEME['info'])

        def check():
            ok, msg, models = providers.test_connection(pid, cfg)
            self._test_queue.put((pid, ok, msg, models))
        threading.Thread(target=check, daemon=True).start()

    def _poll(self):
        while not self._test_queue.empty():
            pid, ok, msg, models = self._test_queue.get()
            self._test_btn['state'] = 'normal'
            if pid == self._selected:
                self._test_status.configure(text=msg, fg=THEME['accent'] if ok else THEME['error'])
                if ok and models and pid != 'auto':
                    self._render_chips(models)
                    if not self._v_model.get().strip():
                        self._v_model.set(models[0])
        self._poll_id = self.after(80, self._poll)

    def _save(self):
        self._stash_current()
        self._data['active'] = self._selected
        providers.save_config(self._data)
        self._on_saved(self._data)
        self._close()

    def _close(self):
        if self._poll_id:
            self.after_cancel(self._poll_id)
            self._poll_id = None
        self.destroy()


def connect(task):
    """Real windows on Windows (browser-only fallback on macOS/Linux), and what does the thinking:
    the builder for a website, nothing for simple tasks, else the user-selected AI provider
    (Ollama, Claude, Gemini, ChatGPT, or custom OpenAI-compatible), or Auto fallback.
    Runs on the worker thread, which UI Automation needs."""
    if sys.platform == 'win32':
        from finch.apps.windows_apps import Windows
        desktop = Windows()
    else:
        desktop = _BrowserDesktop()

    data = providers.load_config()
    active = data.get('active', 'auto')
    cfg = data.get('providers', {}).get(active, {})

    wanted = builder.wanted(task)
    if wanted:
        if not wanted.site and active != 'auto':
            wanted.writer = providers.make_writer(active, cfg)
        return desktop, wanted

    simple = assistant.simple(task, desktop.can_open)
    if simple:
        return desktop, simple

    if active != 'auto':
        return desktop, providers.make_think(active, cfg, shared=SHARED)

    if assistant.signed_in():
        return desktop, assistant.claude()
    if not SHARED and OWN_PLAN.exists() and assistant.plan_signed_in():
        return desktop, assistant.claude_plan()
    for pid in ('claude', 'openai', 'gemini'):
        p_cfg = data.get('providers', {}).get(pid, {})
        if providers.effective_key(pid, p_cfg):
            return desktop, providers.make_think(pid, p_cfg, shared=SHARED)
    ollama_cfg = data.get('providers', {}).get('ollama', {})
    if ollama_cfg.get('base_url'):
        brain.SERVER = ollama_cfg['base_url'].rstrip('/') + '/api/'
    return desktop, brain.Brain(model=(ollama_cfg.get('model') or None))


def record(desktop):
    if sys.platform != 'win32':
        raise assistant.Stop('Saving steps and screen recordings is currently available on Windows only.')
    from finch.apps.windows_apps import recorder
    return recorder(RECORDINGS, desktop)


class App:
    def __init__(self, root, connect=connect, listen=voice.listen, record=record):
        self.root, self.connect, self.listen, self.record = root, connect, listen, record
        self.inbox, self.answer, self.stop = queue.Queue(), None, threading.Event()
        self.busy = False
        t = THEME
        scale = max(1.0, root.winfo_fpixels('1i') / 96)
        self._scale = scale
        _dark_titlebar(root)
        root.title(f'Finch assistant {assistant.VERSION}')
        root.configure(bg=t['bg'])
        root.geometry(f'{int(620 * scale)}x{int(700 * scale)}')
        root.minsize(int(520 * scale), int(540 * scale))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Escape>', lambda e: self.halt() if self.busy else None)

        box = tk.Frame(root, bg=t['bg'], padx=int(22 * scale), pady=int(18 * scale))
        box.pack(fill='both', expand=True)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(3, weight=1)

        # Header
        header = tk.Frame(box, bg=t['bg'])
        header.grid(row=0, sticky='ew', pady=(0, int(14 * scale)))
        header.columnconfigure(0, weight=1)
        tk.Label(header, text='Finch', bg=t['bg'], fg=t['ink'], font=('Segoe UI Semibold', 17)).grid(row=0, column=0, sticky='w')
        tk.Label(header, text='Describe any task — review before it runs.',
                 bg=t['bg'], fg=t['sub'], font=('Segoe UI', 9)).grid(row=1, column=0, sticky='w', pady=(2, 0))

        right_head = tk.Frame(header, bg=t['bg'])
        right_head.grid(row=0, column=1, rowspan=2, sticky='ne', padx=(int(12 * scale), 0))

        self.ai_button = PillButton(right_head, t['bg'], f'AI: {providers.active_summary()}', self.open_connections, 'secondary', scale * 0.9)
        self.ai_button.pack(side='left', padx=(0, int(8 * scale)))

        pill = RoundCard(right_head, t['bg'], t['surface'], t['border'], radius=int(14 * scale), pad=int(6 * scale), auto_height=True, auto_width=True)
        pill.pack(side='left')
        dot_s = int(8 * scale)
        self.dot = tk.Canvas(pill.body, width=dot_s, height=dot_s, bg=t['surface'], highlightthickness=0)
        self.dot.pack(side='left', padx=(int(4 * scale), int(7 * scale)))
        self._dot_id = self.dot.create_oval(0, 0, dot_s, dot_s, fill=t['muted'], outline='')
        self.status = tk.Label(pill.body, text='Ready', bg=t['surface'], fg=t['sub'], font=('Segoe UI Semibold', 9))
        self.status.pack(side='left', padx=(0, int(4 * scale)))

        # Task composer card
        composer = RoundCard(box, t['bg'], t['surface'], t['border'], radius=int(14 * scale), pad=int(14 * scale), auto_height=True)
        composer.grid(row=1, sticky='ew')
        composer.body.columnconfigure(0, weight=1)
        self.task = tk.Text(composer.body, height=3, wrap='word', font=('Segoe UI', 11), relief='flat', bd=0,
                            bg=t['surface'], fg=t['ink'], insertbackground=t['accent'],
                            selectbackground='#1e3a5f', selectforeground=t['ink'], padx=2, pady=2)
        self.task.grid(row=0, column=0, sticky='ew')
        self.task.bind('<Return>', lambda e: self.start() or 'break')
        self.task.bind('<Shift-Return>', lambda e: None)
        self.task.bind('<FocusIn>', lambda e: composer.set_appearance(border=t['border_focus']))
        self.task.bind('<FocusOut>', lambda e: composer.set_appearance(border=t['border']))

        tk.Frame(composer.body, bg=t['border'], height=1).grid(row=1, column=0, sticky='ew', pady=(int(10 * scale), int(10 * scale)))

        bar = tk.Frame(composer.body, bg=t['surface'])
        bar.grid(row=2, column=0, sticky='ew')
        bar.columnconfigure(0, weight=1)

        self.careful, self.save = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        toggles = tk.Frame(bar, bg=t['surface'])
        toggles.grid(row=0, column=0, sticky='w')
        ToggleSwitch(toggles, t['surface'], 'Ask before every step', self.careful, scale).pack(anchor='w', pady=(0, int(4 * scale)))
        ToggleSwitch(toggles, t['surface'], 'Save steps and pictures', self.save, scale).pack(anchor='w')

        actions = tk.Frame(bar, bg=t['surface'])
        actions.grid(row=0, column=1, sticky='e')
        self.speak_button = PillButton(actions, t['surface'], 'Speak', self.speak, 'secondary', scale)
        self.stop_button = PillButton(actions, t['surface'], 'Stop', self.halt, 'danger', scale)
        self.stop_button['state'] = 'disabled'
        self.start_button = PillButton(actions, t['surface'], 'Start', self.start, 'primary', scale)
        for b in (self.speak_button, self.stop_button):
            b.pack(side='left', padx=(0, int(8 * scale)))
        self.start_button.pack(side='left')

        # Approval panel (hidden until asked)
        self.panel = ApprovalPanel(box, t['bg'], scale, lambda: self.reply(True), lambda: self.reply(False))
        self.question, self.yes, self.no = self.panel.question, self.panel.yes, self.panel.no

        # Activity feed
        log_wrap = tk.Frame(box, bg=t['bg'])
        log_wrap.grid(row=3, sticky='nsew', pady=(int(14 * scale), 0))
        log_wrap.columnconfigure(0, weight=1)
        log_wrap.rowconfigure(1, weight=1)

        meta = tk.Frame(log_wrap, bg=t['bg'])
        meta.grid(row=0, sticky='ew', pady=(0, int(6 * scale)))
        tk.Label(meta, text='ACTIVITY', bg=t['bg'], fg=t['muted'], font=('Segoe UI Semibold', 8)).pack(side='left')
        tk.Label(meta, text='Enter to start · Shift+Enter newline · Esc stop', bg=t['bg'], fg=t['muted'],
                 font=('Segoe UI', 8)).pack(side='right')

        history_card = RoundCard(log_wrap, t['bg'], t['surface_alt'], t['border'], radius=int(14 * scale), pad=int(10 * scale), auto_height=False)
        history_card.grid(row=1, sticky='nsew')
        history_card.body.columnconfigure(0, weight=1)
        history_card.body.rowconfigure(0, weight=1)
        self.history = tk.Text(history_card.body, height=8, wrap='word', font=('Segoe UI', 10), relief='flat', bd=0,
                               state='disabled', bg=t['surface_alt'], fg='#cbd5e1',
                               selectbackground='#1e3a5f', selectforeground=t['ink'],
                               padx=4, pady=2, spacing1=3, spacing3=5)
        self.history.grid(row=0, column=0, sticky='nsew')
        h_scroll = SlimScroll(history_card.body, t['surface_alt'], self.history.yview, scale)
        h_scroll.grid(row=0, column=1, sticky='ns', padx=(int(4 * scale), 0))
        self.history['yscrollcommand'] = h_scroll.set
        self.history.tag_configure('you', foreground='#34d399', font=('Segoe UI Semibold', 10))
        self.history.tag_configure('done', foreground='#34d399', font=('Segoe UI Semibold', 10))
        self.history.tag_configure('error', foreground=t['error'], font=('Segoe UI Semibold', 10))
        self.history.tag_configure('meta', foreground=t['muted'], font=('Segoe UI', 9))

        self.task.focus_set()
        self.poll()

    # Buttons

    def open_connections(self):
        if not self.busy:
            ConnectionsDialog(self.root, self.on_provider_saved, self._scale)

    def on_provider_saved(self, data):
        self.ai_button['text'] = f'AI: {providers.active_summary(data)}'
        self._set_status(f'Using {providers.active_summary(data)}.')

    def start(self):
        task = self.task.get('1.0', 'end').strip()
        if self.busy or not task:
            return
        self.stop.clear()
        self.working(True, 'Starting...')
        self.write(self.history, '')
        self.add('You: ' + task)
        threading.Thread(target=self.work, args=(task, self.careful.get(), self.save.get()), daemon=True).start()

    def speak(self):
        if self.busy:
            return
        self.stop.clear()
        self.working(True, 'Getting ready to listen...')

        def hear():
            try:
                self.inbox.put(('heard', self.listen(lambda text: self.inbox.put(('status', text)), self.stop.is_set)))
            except Exception as e:
                self.inbox.put(('failed', str(e)))
        threading.Thread(target=hear, daemon=True).start()

    def halt(self):
        self.stop.set()
        self._set_status('Stopping...')
        self.reply(False)

    def reply(self, yes):
        answer, self.answer = self.answer, None
        if answer:
            self.panel.grid_remove()
            self.root.attributes('-topmost', False)
            answer.put(yes)

    def close(self):
        self.halt()
        self.root.after_cancel(self.timer)
        self.root.destroy()

    # Worker thread. It only talks to the window through the inbox.

    def work(self, task, careful, save):
        def ask(kind, text):
            answer = queue.Queue()
            self.inbox.put(('ask', kind, text, answer))
            return answer.get()

        def report(line):
            self.inbox.put(('line', line))
        try:
            desktop, think = self.connect(task)
            exact = getattr(think, 'exact', False)

            def thinking(messages):
                self.inbox.put(('status', 'Thinking...'))
                return think(messages)
            options = dict(log=self.record(desktop)) if save else {}
            kind = getattr(think, 'session', None)
            if kind:
                self.inbox.put(('status', 'Working...'))
            session = (kind or assistant.Session)(desktop, think if kind else thinking, ask, report, careful and not exact,
                                                  self.stop.is_set, **options)
            finished, text = session.run(task)
            self.inbox.put(('done', 'Finished.' if finished else 'Not finished.', text + '\n\n' + (
                'Used your Claude plan.' if getattr(think, 'plan', False) else f'Cost: ${session.spent:.3f}')))
        except Exception as e:
            self.inbox.put(('done', 'Something went wrong.', f'{type(e).__name__}: {e}'))

    # Window thread

    def poll(self):
        while not self.inbox.empty():
            kind, *rest = self.inbox.get()
            getattr(self, 'on_' + kind)(*rest)
        self.timer = self.root.after(80, self.poll)

    def _set_status(self, text):
        self.status['text'] = text
        t = THEME
        color = (t['warn'] if 'Waiting' in text or 'Listening' in text else
                 t['error'] if 'wrong' in text or 'Not finished' in text or 'could not' in text else
                 t['accent'] if 'Finished' in text else
                 t['info'] if self.busy else t['muted'])
        self.dot.itemconfigure(self._dot_id, fill=color)
        self.status.configure(fg=t['ink'] if self.busy or 'Waiting' in text else t['sub'])

    def on_status(self, text):
        if not self.stop.is_set():
            self._set_status(text)

    def on_line(self, text):
        self.add(text)

    def on_heard(self, text):
        self.write(self.task, text)
        self.working(False, 'Check the words, then press Start.')

    def on_failed(self, text):
        self.working(False, 'I could not hear that.')
        self.add(text)

    def on_ask(self, kind, text, answer):
        if self.stop.is_set():
            answer.put(False)
            return
        self.answer = answer
        self.panel['text'] = HEADINGS[kind]
        self.panel['style'] = 'Warn.TLabelframe' if kind in ('risky', 'app', 'page') else 'Card.TLabelframe'
        self.yes['text'], self.no['text'] = BUTTONS.get(kind, ('Allow', "Don't allow"))
        self.write(self.question, text)
        self.panel.grid(row=2, sticky='ew', pady=(int(12 * max(1.0, self.root.winfo_fpixels('1i') / 96)), 0))
        self.root.update_idletasks()
        lines = self.question.count('1.0', 'end', 'displaylines')
        self.question['height'] = min(6, max(2, lines[0] if isinstance(lines, tuple) else lines or 2))
        self.root.update_idletasks()
        self._set_status('Waiting for you.')
        self.root.attributes('-topmost', True)

    def on_done(self, heading, text):
        self.add(f'\n{heading} {text}')
        self.working(False, heading)

    def working(self, busy, status):
        self.busy = busy
        for b, on in ((self.start_button, not busy), (self.speak_button, not busy), (self.stop_button, busy)):
            b['state'] = 'normal' if on else 'disabled'
        self._set_status(status)

    def write(self, box, text):
        state = box['state']
        box['state'] = 'normal'
        box.delete('1.0', 'end')
        box.insert('1.0', text)
        box['state'] = state

    def add(self, text):
        self.history['state'] = 'normal'
        tag = None
        if text.startswith('You: '):
            tag = 'you'
        elif text.startswith('\nFinished.'):
            tag = 'done'
        elif text.startswith(('\nNot finished.', '\nSomething went wrong.')):
            tag = 'error'
        if tag in ('done', 'error') and '\n\n' in text:
            body, _, meta = text.rpartition('\n\n')
            self.history.insert('end', body + '\n\n', tag)
            self.history.insert('end', meta + '\n', 'meta')
        else:
            self.history.insert('end', text + '\n', tag)
        self.root.update_idletasks()        # the box may be changing size
        self.history.see('end')
        self.history['state'] = 'disabled'


def main():
    if sys.platform == 'win32':
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # sharp text, and the same coordinates as windows_apps
    threading.Thread(target=lambda: __import__('anthropic'), daemon=True).start()      # slow to load, so begin now
    root = tk.Tk()
    app = App(root)
    if sys.argv[1:]:            # Assistant.cmd make my portfolio
        app.write(app.task, ' '.join(sys.argv[1:]))
        app.start()
    root.mainloop()


if __name__ == '__main__':
    main()
