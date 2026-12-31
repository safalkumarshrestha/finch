"""Asks an AI on its own web page, without the person: Finch opens the page in a private Edge window, types the question, presses Send and reads the answer.

Only for pages that allow programs. This one is on Hugging Face: its robots.txt allows everything, and the page has an official interface for programs.
ChatGPT's terms forbid taking answers by program, and Google's robots.txt closes Gemini's chat pages, so there the person presses the copy button.

The window has an empty profile of its own, so it holds no sign-ins and nothing of the person's browsing. Edge listens for Finch on this PC only,
on a port it picks itself, and the profile is deleted when the window closes.
"""
import json
import socket
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from time import sleep, time

from finch.websites import builder
from finch.assistant import Stop

PAGE = 'https://stepfun-ai-step-3-7-flash-dev.hf.space/'
LONGEST = 180               # seconds to wait for one answer
AGAIN = 'You ran out of room while thinking. Decide at once and reply with only the three most important CSS rules, in one code block.'


class Tab:
    """One page in Edge, operated through Edge's own DevTools connection (a web socket)."""

    def __init__(self, address):
        host, path = address.removeprefix('ws://').split('/', 1)
        name, port = host.split(':')
        self.socket, self.number = socket.create_connection((name, int(port)), 60), 0
        self.file = self.socket.makefile('rb')
        self.socket.sendall((f'GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                             'Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        if b' 101 ' not in self.file.readline():
            raise OSError('Edge did not accept the connection')
        while self.file.readline().strip():
            pass

    def _bytes(self, count):
        data = self.file.read(count)
        if len(data) < count:
            raise OSError('the window was closed')
        return data

    def _message(self):
        text = b''
        while True:
            first, size = self._bytes(2)
            if size > 125:
                size = int.from_bytes(self._bytes(2 if size == 126 else 8), 'big')
            piece = self._bytes(size)
            if first & 15 < 3:              # text, or more of it. The rest are signs of life
                text += piece
                if first & 128:
                    return json.loads(text)

    def call(self, method, **what):
        self.number += 1
        data = json.dumps(dict(id=self.number, method=method, params=what)).encode()
        size = bytes([128 | len(data)]) if len(data) < 126 else b'\xfe' + len(data).to_bytes(2, 'big') if len(data) < 65536 else b'\xff' + len(data).to_bytes(8, 'big')
        self.socket.sendall(b'\x81' + size + bytes(4) + data)
        while (answer := self._message()).get('id') != self.number:
            pass
        if 'error' in answer:
            raise OSError(answer['error'].get('message'))
        return answer['result']

    def run(self, script):
        answer = self.call('Runtime.evaluate', expression=script, returnByValue=True, awaitPromise=True, userGesture=True)
        if 'exceptionDetails' in answer:
            raise OSError('the page is not as expected')
        return answer['result'].get('value')


class HuggingFace(builder.Website):
    """Step 3.7 Flash by StepFun, on Hugging Face. All questions until close() are one chat."""
    short = True            # it has little room for an answer, thinking included, so it needs small questions

    def __init__(self, report=print, stopped=lambda: False):
        super().__init__('huggingface', report, stopped)
        self.tab = self.edge = self.keep = self.folder = None

    def _until(self, ready, longest):
        end = time() + longest
        while not (found := ready()):
            if self.stopped():
                raise Stop('You pressed Stop.')
            if time() > end:
                raise Stop('The AI page on Hugging Face did not answer in time. Try again later.')
            sleep(.3)
        return found

    def _open(self):
        self.report('Opening the AI page on Hugging Face in a private window. I type and read there by myself, you do not need to do anything.')
        self.keep = tempfile.TemporaryDirectory(prefix='finch-ai-', ignore_cleanup_errors=True)
        self.folder = Path(self.keep.name)
        self.edge = subprocess.Popen([str(builder.EDGE), '--inprivate', f'--user-data-dir={self.folder}', '--remote-debugging-port=0', '--no-first-run',
                                      '--no-default-browser-check', '--disable-sync', '--disable-renderer-backgrounding', '--window-size=1200,900', PAGE])

        def page():
            try:
                port = (self.folder / 'DevToolsActivePort').read_text().split()[0]
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5) as reply:
                    return next((p['webSocketDebuggerUrl'] for p in json.load(reply) if p['type'] == 'page' and p['url'].startswith(PAGE)), None)
            except (OSError, IndexError):
                return None
        self.tab = Tab(self._until(page, 40))
        self._until(lambda: self.tab.run("document.readyState == 'complete' && !!document.querySelector('#studio-prompt-input')"), 60)
        sleep(2)                    # the page connects to its AI after it has loaded
        self.tab.run("document.querySelector('input[name=reasoning-effort][value=low]')?.click()")

    def _ask(self, prompt):
        kind = 'mini' if self.turn else 'studio'            # the page has another box once the chat has begun
        self.turn += 1
        blocks = "document.querySelectorAll('pre code')"
        before = self.tab.run(f'{blocks}.length')
        self.tab.run(f"document.querySelector('#{kind}-prompt-input').focus()")
        self.tab.call('Input.insertText', text=prompt)
        self.tab.run(f"document.querySelector('#{kind}-send-button').click()")
        sleep(.2)
        self._until(lambda: not self.tab.run(f"document.querySelector('#{kind}-send-button').disabled"), LONGEST)
        answer = self.tab.run(f"[...{blocks}].slice({before}).map(e => e.textContent).sort((a, b) => b.length - a.length)[0] || ''")
        if not answer and (trouble := self.tab.run(r"document.body.innerText.match(/(?:API Error|Connection exception).*/g)?.pop() || ''")):
            raise Stop(f'The AI page on Hugging Face says: {trouble[:200]}')
        return answer

    def __call__(self, prompt):
        if self.stopped():
            raise Stop('You pressed Stop.')
        try:
            if not self.tab:
                self._open()
            answer = self._ask(prompt)
            if '}' not in answer:           # nothing, or cut off before the first rule was complete
                answer = self._ask(AGAIN)
        except OSError as e:
            raise Stop(f'The AI page on Hugging Face could not be used: {e}.') from None
        return f'```css\n{answer}\n```', len(answer) // 4

    def close(self):
        """Close the window and delete its profile. The next question starts a new chat."""
        if self.tab:
            try:
                self.tab.call('Browser.close')
            except OSError:
                pass
            self.tab.socket.close()
        if self.edge:
            try:
                self.edge.wait(10)
            except subprocess.TimeoutExpired:
                self.edge.kill()
            sleep(.5)               # Edge's helpers let go of the files
            self.keep.cleanup()
        self.tab = self.edge = self.keep = None
        self.turn = 0
