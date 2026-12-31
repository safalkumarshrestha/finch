"""Asking an AI's web page without the person. A copy of the page on this PC stands in for the real one, in a real private Edge."""
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from finch.websites import browser_ai
from finch.websites import builder
from finch.assistant import Stop

PAGE = r"""<!DOCTYPE html><meta charset="utf-8"><textarea id="studio-prompt-input"></textarea><button id="studio-send-button">Send</button>
<textarea id="mini-prompt-input"></textarea><button id="mini-send-button">Send</button><input type="radio" name="reasoning-effort" value="low"><div id="feed"></div>
<script>
const $ = q => document.querySelector(q), said = [];
for (const kind of ['studio', 'mini']) $(`#${kind}-send-button`).onclick = () => {
  const text = $(`#${kind}-prompt-input`).value, buttons = document.querySelectorAll('button');
  said.push(kind + ($('input').checked ? ' low ' : ' ') + text);
  $(`#${kind}-prompt-input`).value = '';
  buttons.forEach(b => b.disabled = true);
  setTimeout(() => {
    const box = document.createElement('div');
    if (text.includes('break')) box.textContent = 'API Error: too busy';
    else if (text.includes('think') && !said.at(-2)?.includes('think')) box.innerHTML = '<pre><code>a { b:</code></pre>';
    else { box.innerHTML = '<pre><code></code></pre>'; box.querySelector('code').textContent = 'a { b: c }\n/* ' + said.join(' + ') + ' */' }
    $('#feed').append(box); buttons.forEach(b => b.disabled = false);
  }, 300);
};
</script>"""


@unittest.skipUnless(builder.EDGE, 'needs Microsoft Edge')
class Asking(unittest.TestCase):
    def setUp(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.end_headers()
                self.wfile.write(PAGE.encode())

            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        change = patch.object(browser_ai, 'PAGE', f'http://127.0.0.1:{server.server_port}/')
        change.start()
        self.addCleanup(change.stop)

    def test_questions_are_typed_sent_and_read_in_one_chat(self):
        write = browser_ai.HuggingFace(lambda line: None)
        self.addCleanup(write.close)
        first = write('Write <b>"CSS"</b>\nनेपाल ' + 'long ' * 20000)[0]            # longer than one small message to Edge
        self.assertTrue(first.startswith('```css\na { b: c }\n/* studio low Write <b>"CSS"</b>\nनेपाल long'), first[:80])
        self.assertTrue(write('more')[0].endswith('+ mini low more */\n```'))
        folder = write.folder
        write.close()
        self.assertFalse(folder.exists())                                           # the private window and its data are gone

    def test_no_answer(self):
        write = browser_ai.HuggingFace(lambda line: None)
        self.addCleanup(write.close)
        self.assertIn('a { b: c }', write('think')[0])                              # it was cut off before one whole rule, so it is asked once more
        with self.assertRaisesRegex(Stop, 'too busy'):
            write('break')
        write.stopped = lambda: True
        with self.assertRaisesRegex(Stop, 'Stop'):
            write('x')


if __name__ == '__main__':
    unittest.main()
