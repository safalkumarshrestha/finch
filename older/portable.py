"""Desktop bridge or separate static-only phone preview."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import vision
import json, os, secrets, shutil, socket, subprocess, sys, webbrowser
ROOT=Path(__file__).resolve().parent/'Portable'
FILES={'ledger.js':'text/javascript','graph.js':'text/javascript','experience.js':'text/javascript','intent.js':'text/javascript','agent.js':'text/javascript','semantic.js':'text/javascript','bridge.js':'text/javascript','practice.html':'text/html; charset=utf-8','practice.js':'text/javascript','runtime.js':'text/javascript','dashboard.js':'text/javascript','trainer.js':'text/javascript','discovery.js':'text/javascript','loop.js':'text/javascript','vision.js':'text/javascript','viewer.js':'text/javascript','index.html':'text/html; charset=utf-8','app.js':'text/javascript','engine.js':'text/javascript','policy.js':'text/javascript','perception.js':'text/javascript',
       'manifest.webmanifest':'application/manifest+json','finch.svg':'image/svg+xml','sw.js':'text/javascript'}
def launch(a,request=None):
    if request is not None and (a!='controls' or not isinstance(request,str) or not request.isprintable() or not 0<len(request)<=240):
        raise ValueError
    if a in ('controls','report'):
        program=ROOT.parent/'workbench.py' if a=='report' else ROOT.parent/'Native'/'controls.py'
        venv=ROOT.parents[1]/'.venv'/'Scripts'/'python.exe'
        exe=str(venv) if sys.platform=='win32' and venv.is_file() else sys.executable
        if request is None:subprocess.Popen([exe,str(program)],cwd=ROOT.parent)
        else:
            child=subprocess.Popen([exe,str(program),'--preview'],stdin=subprocess.PIPE,cwd=ROOT.parent)
            child.stdin.write(json.dumps(request).encode('ascii'))
            child.stdin.close()
        return
    if a not in ('editor','files','calc'): raise ValueError
    if sys.platform=='win32':
        exe={'editor':'System32/notepad.exe','calc':'System32/calc.exe','files':'explorer.exe'}[a]
        cmd=[str(Path(os.environ['SystemRoot'])/exe)]
    elif sys.platform=='darwin':
        cmd=['/usr/bin/open','-a',{'editor':'TextEdit','calc':'Calculator','files':'Finder'}[a]]
    else:
        options={'files':['xdg-open'],'editor':['gnome-text-editor','kate','gedit','mousepad','xed','pluma','leafpad'],
                 'calc':['gnome-calculator','kcalc','galculator','mate-calc','qalculate-gtk']}[a]
        exe=next((shutil.which(x) for x in options if shutil.which(x)),None)
        if not exe: raise OSError
        cmd=[exe]+([str(Path.home())] if a=='files' else [])
    subprocess.Popen(cmd)

class Handler(BaseHTTPRequestHandler):
    def reply(self,b,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; object-src 'none'; base-uri 'none'; script-src 'self'")
        self.end_headers()
        self.wfile.write(b)
    def local(self):
        return self.server.desktop and self.headers.get('Host')==self.server.host
    def do_GET(self):
        name=self.path[1:] or 'index.html'
        if name in FILES:return self.reply((ROOT/name).read_bytes(),FILES[name])
        if name=='session' and self.local():return self.reply(json.dumps(dict(token=self.server.token,ocr=bool(vision.engine()))).encode(),'application/json')
        self.send_error(404)
    def do_POST(self):
        allowed=(self.local() and self.path in ('/launch','/ocr') and self.headers.get('Origin')=='http://'+self.server.host
                and self.headers.get('X-Finch')==self.server.token)
        try:n=int(self.headers.get('Content-Length','0'))
        except ValueError:n=0
        # Read before replying: Windows resets the connection if a sent body is left unread.
        body=self.rfile.read(n) if 0<n<=(12000000 if allowed and self.path=='/ocr' else 4096) else b''
        if not allowed:return self.send_error(403)
        try:
            if not body:raise ValueError
            if self.path=='/ocr':
                w,h=int(self.headers['X-Width']),int(self.headers['X-Height'])
                if n!=3*w*h:raise ValueError
                result=vision.recognize(body,w,h)
                return self.reply(json.dumps(result).encode(),'application/json')
            item=json.loads(body)
            if 'request' in item:launch(item['action'],item['request'])
            else:launch(item['action'])
        except RuntimeError as e:return self.send_error(503,str(e))
        except (ValueError,KeyError,TypeError,OSError):return self.send_error(400)
        self.reply(b'{}','application/json')

def serve(phone=False,port=8765):
    host='0.0.0.0' if phone else '127.0.0.1'
    server=ThreadingHTTPServer((host,port),Handler)
    server.desktop=not phone
    server.host=host+':'+str(server.server_port)
    server.token=secrets.token_urlsafe(32)
    return server

if __name__=='__main__':
    phone='--phone' in sys.argv
    with serve(phone,8766 if phone else 8765) as server:
        if phone:
            print('Static preview on all network interfaces. Trusted Wi-Fi only. No personal data. Ctrl+C stops.')
            for addr in socket.gethostbyname_ex(socket.gethostname())[2]:
                if not addr.startswith('127.'):print('http://'+addr+':8766/')
            print('Open http://<computer LAN IP>:8766/ on your phone.')
        else:
            print('Open http://127.0.0.1:8765/ • Ctrl+C stops.')
            webbrowser.open('http://127.0.0.1:8765/')
        try:server.serve_forever()
        except KeyboardInterrupt:pass
