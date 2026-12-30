"""The assistant's window: type or say a task, approve the plan, watch it work."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import assistant
import brain
import builder
import voice

RECORDINGS = Path.home() / '.finch' / 'recordings'
HEADINGS = {'plan': 'Is this plan right?', 'risky': 'Careful: check this step', 'app': 'Use another app?',
            'action': 'Do this step?', 'page': 'Open this web page?', 'paste': 'Your turn'}
BUTTONS = {'plan': ('Start', 'Cancel'), 'paste': ('I copied the answer', 'Stop here')}


def connect(task):
    """Real windows, and what does the thinking: the builder for a website, nothing for simple tasks, else Claude if signed in, else the free model on this PC.
    Runs on the worker thread, which UI Automation needs."""
    from windows_apps import Windows
    desktop = Windows()
    return desktop, builder.wanted(task) or assistant.simple(task, desktop.can_open) or (
        assistant.claude() if assistant.signed_in() else brain.Brain())


def record(desktop):
    from windows_apps import recorder
    return recorder(RECORDINGS, desktop)


class App:
    def __init__(self, root, connect=connect, listen=voice.listen, record=record):
        self.root, self.connect, self.listen, self.record = root, connect, listen, record
        self.inbox, self.answer, self.stop = queue.Queue(), None, threading.Event()
        self.busy = False
        root.title('Finch assistant')
        root.minsize(460, 420)
        root.protocol('WM_DELETE_WINDOW', self.close)
        box = ttk.Frame(root, padding=16)
        box.pack(fill='both', expand=True)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(5, weight=1)
        font = ('Segoe UI', 11)

        ttk.Label(box, text='What should I do?', font=('Segoe UI Semibold', 14)).grid(sticky='w')
        self.task = tk.Text(box, height=3, wrap='word', font=font, relief='solid', borderwidth=1, padx=8, pady=6)
        self.task.grid(row=1, sticky='ew', pady=(8, 8))
        self.task.bind('<Return>', lambda e: self.start() or 'break')
        self.task.bind('<Shift-Return>', lambda e: None)

        row = ttk.Frame(box)
        row.grid(row=2, sticky='ew')
        self.speak_button = ttk.Button(row, text='Speak', command=self.speak)
        self.start_button = ttk.Button(row, text='Start', command=self.start)
        self.stop_button = ttk.Button(row, text='Stop', command=self.halt, state='disabled')
        for b in (self.speak_button, self.start_button, self.stop_button):
            b.pack(side='left', padx=(0, 8))
        self.status = ttk.Label(row, text='Type a task, or press Speak.')
        self.status.pack(side='left', padx=8)

        self.careful, self.save = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        checks = ttk.Frame(box)
        checks.grid(row=3, sticky='w', pady=8)
        ttk.Checkbutton(checks, text='Ask before every step', variable=self.careful).pack(anchor='w')
        ttk.Checkbutton(checks, text='Save steps and pictures on this PC, for training', variable=self.save).pack(anchor='w')

        self.panel = ttk.LabelFrame(box, padding=10)
        self.panel.columnconfigure(0, weight=1)
        self.question = tk.Text(self.panel, wrap='word', font=font, relief='flat', state='disabled', takefocus=0)
        self.question.grid(columnspan=2, sticky='ew')
        # Neither button takes the keyboard, so a key pressed in another app can never approve something.
        self.yes = ttk.Button(self.panel, text='Allow', command=lambda: self.reply(True), takefocus=0)
        self.no = ttk.Button(self.panel, text="Don't allow", command=lambda: self.reply(False), takefocus=0)
        self.yes.grid(row=1, column=0, sticky='e', padx=8, pady=(8, 0))
        self.no.grid(row=1, column=1, pady=(8, 0))

        self.history = tk.Text(box, height=8, wrap='word', font=font, relief='flat', state='disabled', padx=8, pady=6)
        self.history.grid(row=5, sticky='nsew', pady=(8, 0))
        self.task.focus_set()
        self.poll()

    # Buttons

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
        self.status['text'] = 'Stopping...'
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
            self.inbox.put(('done', 'Finished.' if finished else 'Not finished.', f'{text}\n\nCost: ${session.spent:.3f}'))
        except Exception as e:
            self.inbox.put(('done', 'Something went wrong.', f'{type(e).__name__}: {e}'))

    # Window thread

    def poll(self):
        while not self.inbox.empty():
            kind, *rest = self.inbox.get()
            getattr(self, 'on_' + kind)(*rest)
        self.timer = self.root.after(80, self.poll)

    def on_status(self, text):
        if not self.stop.is_set():
            self.status['text'] = text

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
        self.yes['text'], self.no['text'] = BUTTONS.get(kind, ('Allow', "Don't allow"))
        self.write(self.question, text)
        self.panel.grid(row=4, sticky='ew')
        self.root.update_idletasks()
        lines = self.question.count('1.0', 'end', 'displaylines')
        self.question['height'] = min(12, max(2, lines[0] if isinstance(lines, tuple) else lines or 2))
        self.status['text'] = 'Waiting for you.'
        self.root.attributes('-topmost', True)

    def on_done(self, heading, text):
        self.add(f'\n{heading} {text}')
        self.working(False, heading)

    def working(self, busy, status):
        self.busy = busy
        for b, on in ((self.start_button, not busy), (self.speak_button, not busy), (self.stop_button, busy)):
            b['state'] = 'normal' if on else 'disabled'
        self.status['text'] = status

    def write(self, box, text):
        state = box['state']
        box['state'] = 'normal'
        box.delete('1.0', 'end')
        box.insert('1.0', text)
        box['state'] = state

    def add(self, text):
        self.history['state'] = 'normal'
        self.history.insert('end', text + '\n')
        self.root.update_idletasks()        # the box may be changing size
        self.history.see('end')
        self.history['state'] = 'disabled'


def main():
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # sharp text, and the same coordinates as windows_apps
    threading.Thread(target=lambda: __import__('anthropic'), daemon=True).start()      # slow to load, so begin now
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
