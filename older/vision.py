"""One-shot local OCR from bounded RGB pixels. No disk writes by Finch."""
import pixel_model
import os, shutil, subprocess, threading
from pathlib import Path

limit=threading.BoundedSemaphore(1)

def engine():
    found=shutil.which('tesseract')
    if found:return found
    if os.name=='nt':
        p=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Tesseract-OCR'/'tesseract.exe'
        if p.is_file():return str(p)
    return None

def lines(tsv,w,h):
    result=[]
    segment=0
    for row in tsv.splitlines():
        cols=row.split('\t',11)
        if len(cols)!=12 or cols[0]!='5':continue
        x,y,dx,dy=map(int,cols[6:10])
        conf=float(cols[10])
        label=cols[11].strip()
        if not label or not 45<=conf<=100 or min(x,y)<0 or min(dx,dy)<1 or x+dx>w or y+dy>h:continue
        if result and x-result[-1]['x']-result[-1]['w']>2*dy:segment+=1
        result.append(dict(x=x,y=y,w=dx,h=dy,text=label[:100],confidence=round(conf),line='-'.join(cols[1:5])+f'-{segment}'))
        if len(result)>1000:raise ValueError('Too many words')
    return result

def recognize(raw,w,h):
    if not (1<=w<=4096 and 1<=h<=4096 and w*h<=4000000 and len(raw)==3*w*h):raise ValueError('Invalid frame')
    exe=engine()
    if not exe:raise RuntimeError('Install Tesseract with English language data.')
    if not limit.acquire(False):raise RuntimeError('OCR is busy.')
    try:
        words=[]
        for mode in ('11','3'):
            proc=subprocess.run([exe,'stdin','stdout','-l','eng','--psm',mode,'tsv'],
                input=f'P6\n{w} {h}\n255\n'.encode()+raw,capture_output=True,timeout=12)
            if proc.returncode:raise RuntimeError('Local OCR failed. Check English language data.')
            for word in lines(proc.stdout.decode('utf8','replace'),w,h):
                word['line']=mode+'-'+word['line']
                cx,cy=word['x']+word['w']/2,word['y']+word['h']/2
                if any(a['x']<=cx<=a['x']+a['w'] and a['y']<=cy<=a['y']+a['h'] for a in words):continue
                words.append(word)
        return words
    except subprocess.TimeoutExpired:raise RuntimeError('OCR timed out.')
    finally:limit.release()

# Live actions are separate from the HTTP OCR handler. No coordinates accepted from it.
from dataclasses import dataclass
from time import sleep,monotonic
import json

@dataclass(frozen=True)
class Frame:
    scope:tuple
    width:int
    height:int
    rgb:bytes

def detect_box(frame,label):
    words=recognize(frame.rgb,frame.width,frame.height)
    # Send all untrusted data over stdin, never as executable JS or process arguments.
    header=json.dumps([words,frame.width,frame.height,label]).encode('ascii')
    js="""const data=require('fs').readFileSync(0),n=data.indexOf(10);
    const [words,width,height,label]=JSON.parse(data.subarray(0,n));
    const rgba=new Uint8Array(width*height*4);
    for(let i=n+1,j=0;i<data.length;i+=3,j+=4)rgba.set(data.subarray(i,i+3),j);
    try{console.log(JSON.stringify(require('./Portable/vision.js').checkbox({width,height,data:rgba},words,label)))}
    catch(e){console.log(JSON.stringify({error:e.message}))}"""
    node=shutil.which('node')
    if not node:raise RuntimeError('Install Node.js 20 or newer.')
    out=subprocess.run([node,'-e',js],cwd=Path(__file__).resolve().parent,
        input=header+b'\n'+frame.rgb,capture_output=True,timeout=10,check=True)
    box=json.loads(out.stdout)
    if 'error' in box:raise RuntimeError(box['error'])
    if box['state'] not in ('empty','marked'):raise RuntimeError('Uncertain checkbox state.')
    pixel_model.verify(frame,box)
    return tuple(box['center']),box['w'],box['state']

def patch(frame,point,radius):
    x,y=point
    left,right=max(x-radius,0),min(x+radius*4,frame.width)
    top,bottom=max(y-radius,0),min(y+radius,frame.height)
    return b''.join(frame.rgb[(r*frame.width+left)*3:(r*frame.width+right)*3] for r in range(top,bottom))

class PixelReview:
    def __init__(self,source,label,on,detect=detect_box):
        if not isinstance(label,str) or not label.isprintable() or not 1<=len(label.strip())<=120 or type(on)!=bool:
            raise ValueError('Supply an exact checkbox label.')
        self.source=source
        self.label=label.strip()
        self.desired='marked' if on else 'empty'
        self.detect=detect
        self.used=False
        self.frame=source.frame()
        self.point,self.size,self.state=detect(self.frame,self.label)
        self.target=source.target(self.point)
        self.started=monotonic()
    def fresh(self):
        f=self.source.frame()
        if (f.scope,f.width,f.height)!=(self.frame.scope,self.frame.width,self.frame.height):
            raise RuntimeError('Window identity or geometry changed.')
        return f
    def apply(self,approved=False,wait=sleep):
        if self.used:raise RuntimeError('Review already consumed.')
        self.used=True
        if approved is not True or monotonic()-self.started>90:raise RuntimeError('Review cancelled or expired.')
        before=self.fresh()
        if self.detect(before,self.label)!=(self.point,self.size,self.state):
            raise RuntimeError('Target moved or changed.')
        last=self.fresh()
        if any(patch(f,self.point,self.size)!=patch(self.frame,self.point,self.size) for f in (before,last)):
            raise RuntimeError('Pixels changed since review.')
        if self.source.target(self.point)!=self.target:raise RuntimeError('Control replaced.')
        if self.desired==self.state:return 'Already set. No click sent.'
        self.source.click(self.point,self.target)
        wait(.35)
        after=self.fresh()
        if self.detect(after,self.label)!=(self.point,self.size,self.desired):
            raise RuntimeError('Click sent but result unverified. Inspect the window. No retry.')
        if self.source.target(self.point)!=self.target or patch(self.fresh(),self.point,self.size)!=patch(after,self.point,self.size):
            raise RuntimeError('Result changed after click. No retry.')
        return 'One click sent. Visual result verified.'

class WindowsPixels:
    def __init__(self):
        import win32gui,win32process,psutil
        self.gui=win32gui
        self.pid=lambda h:win32process.GetWindowThreadProcessId(h)[1]
        self.h=win32gui.GetForegroundWindow()
        self.process=psutil.Process(self.pid(self.h))
        self.title=win32gui.GetWindowText(self.h)
        if not self.title.strip():raise RuntimeError('Need a titled window.')
        self.origin=self.geometry()
    def geometry(self):
        g=self.gui;h=self.h
        if (g.GetForegroundWindow()!=h or not self.process.is_running() or self.pid(h)!=self.process.pid
                or g.GetWindowText(h)!=self.title or g.IsIconic(h)):
            raise RuntimeError('Original window lost.')
        x,y=g.ClientToScreen(h,(0,0))
        _,_,w,hgt=g.GetClientRect(h)
        if min(w,hgt)<1 or max(w,hgt)>4096 or w*hgt>4000000:raise RuntimeError('Use a smaller window.')
        return (x,y,x+w,y+hgt)
    def frame(self):
        from PIL import ImageGrab
        if self.geometry()!=self.origin:raise RuntimeError('Window moved.')
        im=ImageGrab.grab(bbox=self.origin,all_screens=True,include_layered_windows=True).convert('RGB')
        x,y,r,b=self.origin
        if im.size!=(r-x,b-y) or self.geometry()!=self.origin:raise RuntimeError('Capture mismatch.')
        return Frame((self.h,self.title,self.origin),*im.size,im.tobytes())
    def target(self,point):
        g=self.gui
        if self.geometry()!=self.origin:raise RuntimeError('Window moved.')
        pos=g.ClientToScreen(self.h,point)
        child=g.WindowFromPoint(pos)
        if (not child or not g.IsChild(self.h,child) or self.pid(child)!=self.process.pid
            or g.GetClassName(child).lower()!='button' or (g.GetWindowLong(child,-16)&15)!=3
            or not g.IsWindowEnabled(child) or not g.IsWindowVisible(child)):
            raise RuntimeError('Need an unobstructed standard Windows auto-checkbox.')
        return child,g.ScreenToClient(child,pos)
    def click(self,point,target):
        if self.target(point)!=target:raise RuntimeError('Control changed.')
        # BM_CLICK is scoped to the validated auto-checkbox HWND, never the global cursor.
        self.gui.SendMessageTimeout(target[0],0x00F5,0,0,2,1500)

@dataclass(frozen=True)
class FormStep:
    role:str
    label:str
    value:str

def parse_form(command):
    import re
    if not isinstance(command,str) or not command.isprintable() or len(command)>230:
        raise ValueError('Use a short single-line form command.')
    parts=re.split(r'\s+then\s+',command.strip(),flags=re.I)
    if not 1<=len(parts)<=4:raise ValueError('Use one to four steps.')
    result=[]
    for part in parts:
        match=re.fullmatch(r'(fill|choose|press) (.+?) (with|for|expect) (.+)',part,re.I)
        if not match:raise ValueError('Use fill Query with Mars then choose Author for Category then press Preview expect Ready.')
        role,a,connector,b=match.groups()
        role=role.lower()
        if connector.lower()!=dict(fill='with',choose='for',press='expect')[role]:
            raise ValueError('Use fill with, choose for, or press expect.')
        label,value=(b,a) if role=='choose' else (a,b)
        if any(x!=x.strip() or len(x)>80 or not x for x in (label,value)):
            raise ValueError('Use short labels and values.')
        if role=='press' and len(result)!=len(parts)-1:raise ValueError('Use one button at the end.')
        if any(s.label.casefold()==label.casefold() for s in result):raise ValueError('Duplicate target.')
        result.append(FormStep(role,label,value))
    return result

def read_frame(frame):return recognize(frame.rgb,frame.width,frame.height)

def anchors(words,label):
    lines={}
    for word in words:lines.setdefault(word['line'],[]).append(word)
    hits=[]
    for line in lines.values():
        line.sort(key=lambda t:t['x'])
        if ' '.join(t['text'] for t in line).rstrip(':').casefold()!=label.casefold():continue
        if min(t['confidence'] for t in line)<65:raise RuntimeError('Low OCR confidence.')
        hits.append((min(t['x'] for t in line),min(t['y'] for t in line),
                     max(t['x']+t['w'] for t in line),max(t['y']+t['h'] for t in line)))
    return hits

def form_target(source,step,words):
    hits=anchors(words,step.label)
    if len(hits)!=1:raise RuntimeError('Need one visible exact label: '+step.label)
    x,y,r,b=hits[0]
    cy=(y+b)/2
    matches=[]
    for handle,rect in source.controls(step.role):
        X,Y,R,B=rect
        if not Y<=cy<B:continue
        if step.role=='press':
            if X<=x and r<=R:matches.append((handle,rect))
        elif 0<=X-r<=240:matches.append((handle,rect))
    if len(matches)!=1:raise RuntimeError('Missing or ambiguous control for '+step.label)
    return hits[0],matches[0]

class FormReview:
    def __init__(self,source,step,read=read_frame):
        self.source,self.step,self.read=source,step,read
        self.frame=source.frame()
        words=read(self.frame)
        self.anchor,self.target=form_target(source,step,words)
        self.state=source.value(self.target,step)
        if step.role=='fill' and self.state:raise RuntimeError('Only empty text fields are supported.')
        if step.role=='press' and anchors(words,step.value):raise RuntimeError('Expected result already visible.')
        self.started=monotonic()
        self.used=False
    def fresh(self):
        f=self.source.frame()
        if (f.scope,f.width,f.height)!=(self.frame.scope,self.frame.width,self.frame.height):
            raise RuntimeError('Window changed.')
        return f
    def apply(self,approved=False,wait=sleep):
        if self.used:raise RuntimeError('Review consumed.')
        self.used=True
        if approved is not True or monotonic()-self.started>90:raise RuntimeError('Review expired or cancelled.')
        source,step=self.source,self.step
        before=self.fresh()
        words=self.read(before)
        if form_target(source,step,words)!=(self.anchor,self.target) or source.value(self.target,step)!=self.state:
            raise RuntimeError('Target changed since review.')
        if step.role=='press' and anchors(words,step.value):raise RuntimeError('Expected result already visible.')
        if step.role=='choose' and self.state==step.value:return 'Selection already set.'
        last=self.fresh()
        x,y,r,b=self.anchor
        def region(f):
            return b''.join(f.rgb[(j*f.width+x)*3:(j*f.width+r)*3] for j in range(y,b))
        if region(last)!=region(before):raise RuntimeError('Label changed during inspection.')
        if form_target(source,step,words)!=(self.anchor,self.target):raise RuntimeError('Target moved.')
        if source.value(self.target,step)!=self.state:raise RuntimeError('State changed.')
        source.act(self.target,step)
        wait(.35)
        after=self.fresh()
        words=self.read(after)
        if step.role=='press':
            if len(anchors(words,step.value))!=1:raise RuntimeError('Expected result not verified. No retry.')
        else:
            if form_target(source,step,words)!=(self.anchor,self.target) or source.value(self.target,step)!=step.value:
                raise RuntimeError('New value not verified. No retry.')
            X,Y,R,B=self.target[1]
            inside=[t for t in words if X<=t['x']+t['w']/2<R and Y<=t['y']+t['h']/2<B]
            if len(anchors(inside,step.value))!=1:raise RuntimeError('New text not visually verified. No retry.')
        self.fresh()
        return step.label+' verified.'

class WindowsForm(WindowsPixels):
    def marker(self,target,step):
        obj=self.wrapper(target,step)
        if step.role=='choose':return obj.selected_index()
        return bool(obj.window_text())
    def controls(self,role):
        g=self.gui
        if self.geometry()!=self.origin:raise RuntimeError('Window moved.')
        controls=[]
        def collect(child,_):
            if not g.IsWindowVisible(child) or not g.IsWindowEnabled(child) or self.pid(child)!=self.process.pid:return True
            name=g.GetClassName(child).lower()
            style=g.GetWindowLong(child,-16)
            if role=='fill':
                if name!='edit' or style & (0x20|0x800|4) or g.GetClassName(g.GetParent(child)).lower()=='combobox':return True
            elif role=='choose':
                if name!='combobox' or style&3!=3 or style&0x30:return True
            elif name!='button' or style&15 not in (0,1):return True
            x,y,r,b=g.GetWindowRect(child)
            left,top,right,bottom=self.origin
            if left<=x<r<=right and top<=y<b<=bottom:
                controls.append((child,(x-left,y-top,r-left,b-top)))
            return True
        g.EnumChildWindows(self.h,collect,None)
        return controls
    def wrapper(self,target,step):
        from pywinauto import Desktop
        if target not in self.controls(step.role):raise RuntimeError('Control changed.')
        handle,(x,y,r,b)=target
        pos=self.gui.ClientToScreen(self.h,((x+r)//2,(y+b)//2))
        if self.gui.WindowFromPoint(pos)!=handle:raise RuntimeError('Control obstructed.')
        return Desktop(backend="win32").window(handle=handle).wrapper_object()
    def value(self,target,step):
        obj=self.wrapper(target,step)
        if step.role=='choose':
            if obj.item_texts().count(step.value)!=1:raise RuntimeError('Need one exact option.')
            return obj.selected_text()
        value=obj.window_text()
        if step.role=='press' and value.replace('&','').casefold()!=step.label.casefold():
            raise RuntimeError('Button caption mismatch.')
        return value
    def act(self,target,step):
        obj=self.wrapper(target,step)
        if step.role=='fill':
            if obj.window_text():raise RuntimeError('Text field no longer empty.')
            obj.set_edit_text(step.value)
        elif step.role=='choose':obj.select(obj.item_texts().index(step.value))
        else:self.gui.SendMessageTimeout(target[0],0x00F5,0,0,2,1500)

def form_snapshot(source,read=read_frame):
    """One local observation. Keep only empty/nonempty flags and dropdown indices in RAM."""
    frame=source.frame()
    words=read(frame)
    lines={}
    for word in words:lines.setdefault(word['line'],[]).append(word)
    fields={}
    for role in ('fill','choose'):
        controls=source.controls(role)
        if len(controls)>32:raise RuntimeError('Choose a smaller form.')
        for handle,rect in controls:
            X,Y,R,B=rect
            labels=[]
            for line in lines.values():
                if not all(Y<=t['y']+t['h']/2<B for t in line):continue
                if not 0<=X-max(t['x']+t['w'] for t in line)<=240:continue
                label=' '.join(t['text'] for t in sorted(line,key=lambda t:t['x'])).rstrip(':')
                if label and len(label)<=80 and label.isprintable():labels.append(label)
            if len(labels)!=1:raise RuntimeError('Each input needs one unambiguous label to its left.')
            step=FormStep(role,labels[0],'')
            _,target=form_target(source,step,words)
            key=step.label.casefold()
            if key in fields or target!=(handle,rect):raise RuntimeError('Ambiguous form target.')
            fields[key]=(step.label,role,target,source.marker(target,step))
    if not fields or source.frame().scope!=frame.scope:raise RuntimeError('No stable labelled form.')
    return frame.scope,fields

def learn_form(app,before,after,button=''):
    scope,old=before
    if after[0]!=scope or old.keys()!=after[1].keys():raise RuntimeError('Form or window changed.')
    changes=[]
    for key,(label,role,target,marker) in old.items():
        current=after[1][key]
        if current[:3]!=(label,role,target):raise RuntimeError('Control moved or changed.')
        if marker==current[3]:continue
        if role=='fill' and marker:raise RuntimeError('Start with empty text fields.')
        changes.append((target[1][1],target[1][0],dict(role=role,label=label)))
    if not changes:raise RuntimeError('No changed fields detected.')
    steps=[s for _,_,s in sorted(changes,key=lambda entry:entry[:2])]
    if button:
        parsed=parse_form(button)
        if len(parsed)!=1 or parsed[0].role!='press':raise ValueError('Use press Preview expect Ready.')
        steps.append(dict(role='press',label=parsed[0].label,expect=parsed[0].value))
    template=dict(app=app,steps=steps)
    form_inputs(template,app)
    return template

def form_inputs(template,app):
    if not isinstance(template,dict) or not app or template.get('app')!=app:raise ValueError('Wrong form application.')
    steps=template.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=4:raise ValueError('Use up to four steps including the button.')
    labels=set();fields=[]
    for i,s in enumerate(steps):
        if not isinstance(s,dict):raise ValueError('Invalid step.')
        role=s.get('role')
        if role=='press' and i==len(steps)-1 and i>0:keys={'role','label','expect'}
        elif role in ('fill','choose'):keys={'role','label'};fields.append(s.get('label'))
        else:raise ValueError('Unexpected form action.')
        if set(s)!=keys or any(not isinstance(v,str) or not v.isprintable() or not 1<=len(v)<=80 or v!=v.strip() for v in s.values()):
            raise ValueError('Invalid step fields.')
        if s['label'].casefold() in labels:raise ValueError('Duplicate field.')
        labels.add(s['label'].casefold())
    return fields

def bind_form(template,app,values):
    labels=form_inputs(template,app)
    if set(values)!=set(labels):raise ValueError('Supply one value per learned input.')
    if any(not isinstance(v,str) or not v.isprintable() or not 1<=len(v)<=80 or v!=v.strip() for v in values.values()):
        raise ValueError('Use nonempty single-line values of at most 80 characters.')
    # Bind literally so that a user value cannot become an extra instruction.
    return [FormStep(s['role'],s['label'],s['expect'] if s['role']=='press' else values[s['label']]) for s in template['steps']]

class FormDiscovery:
    """Count verified structures without writing commands or example values."""
    def __init__(self,path):
        self.path=Path(path)
    def connect(self):
        import sqlite3
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=2)
        db.execute('CREATE TABLE IF NOT EXISTS options(enabled INTEGER PRIMARY KEY)')
        db.execute('CREATE TABLE IF NOT EXISTS patterns(key TEXT UNIQUE, count INTEGER, muted INTEGER)')
        return db
    def configure(self,mode):
        from contextlib import closing
        if mode not in ('on','off','reset'):raise ValueError('Use on, off or reset.')
        with closing(self.connect()) as db,db:
            db.execute('DELETE FROM options')
            if mode=='on':db.execute('INSERT INTO options VALUES(1)')
            if mode=='reset':db.execute('DELETE FROM patterns')
    def enabled(self):
        from contextlib import closing
        if not self.path.exists():return False
        with closing(self.connect()) as db:
            return bool(db.execute('SELECT 1 FROM options WHERE enabled=1').fetchone())
    def key(self,model):
        import hashlib
        return hashlib.blake2s(json.dumps(model,sort_keys=True).encode(),digest_size=16).hexdigest()
    def mute(self,model):
        from contextlib import closing
        with closing(self.connect()) as db,db:
            db.execute('UPDATE patterns SET muted=1 WHERE key=?',(self.key(model),))
    def completed(self,app,steps,saved):
        from contextlib import closing
        if len(steps)<2 or not self.enabled():return None
        items=[]
        for s in steps:
            entry=dict(role=s.role,label=s.label)
            if s.role=='press':entry['expect']=s.value
            items.append(entry)
        model=dict(app=app,steps=items)
        form_inputs(model,app)
        if model in saved.values():return None
        key=self.key(model)
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM options WHERE enabled=1').fetchone():return None
            db.execute('INSERT INTO patterns VALUES(?,1,0) ON CONFLICT(key) DO UPDATE SET count=min(count+1,1000000)',(key,))
            db.execute('DELETE FROM patterns WHERE rowid IN (SELECT rowid FROM patterns ORDER BY rowid DESC LIMIT -1 OFFSET 256)')
            count,muted=db.execute('SELECT count,muted FROM patterns WHERE key=?',(key,)).fetchone()
        return model if count>=2 and not muted else None

class VerifiedFormRun:
    """Credit only an ordered, complete run of fresh reviews against one source."""
    def __init__(self,steps):
        self.steps=tuple(steps)
        self.index=0
        self.source=None
        self.closed=False
    def apply(self,item,approved=False,wait=sleep):
        if self.closed or self.index>=len(self.steps):raise RuntimeError('Form run closed.')
        self.closed=True
        if item.step!=self.steps[self.index] or (self.index and item.source is not self.source):
            raise RuntimeError('Workflow target or order changed.')
        self.source=item.source
        verdict=item.apply(approved,wait)
        self.index+=1
        self.closed=False
        return verdict
    def suggest(self,discovery,app,saved):
        if self.closed or not self.steps or self.index!=len(self.steps):return None
        self.closed=True
        return discovery.completed(app,self.steps,saved)
    def predict(self,policy,app,name,saved,now=None):
        if self.closed or not self.steps or self.index!=len(self.steps):return None
        self.closed=True
        model=saved.get(name)
        if not model or model.get('app')!=app:return None
        fields=form_inputs(model,app)
        values={s.label:s.value for s in self.steps if s.role!='press'}
        if set(fields)!=set(values) or tuple(bind_form(model,app,values))!=self.steps:return None
        return policy.record(app,name,saved,now)

class NextForm:
    """Local first-order transitions across completed named forms only."""
    def __init__(self,path):self.path=Path(path)
    def connect(self):
        import sqlite3
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=2)
        db.executescript('''
          CREATE TABLE IF NOT EXISTS opt(enabled INTEGER PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS recent(last TEXT,stamp INTEGER);
          CREATE TABLE IF NOT EXISTS edges(src TEXT,dst TEXT,n INTEGER,muted INTEGER,UNIQUE(src,dst));
        ''')
        return db
    def configure(self,mode):
        from contextlib import closing
        if mode not in ('on','off','reset'):raise ValueError('Use on, off or reset.')
        with closing(self.connect()) as db,db:
            db.execute('DELETE FROM opt')
            db.execute('DELETE FROM recent')
            if mode=='on':db.execute('INSERT INTO opt VALUES(1)')
            if mode=='reset':db.execute('DELETE FROM edges')
    def key(self,name,model):
        import hashlib
        return hashlib.blake2s(json.dumps([name,model],sort_keys=True).encode(),digest_size=16).hexdigest()
    def mute(self,suggestion):
        from contextlib import closing
        with closing(self.connect()) as db,db:
            db.execute('UPDATE edges SET muted=1 WHERE src=? AND dst=?',(suggestion['src'],suggestion['dst']))
    def record(self,app,name,saved,now=None):
        from contextlib import closing
        import time
        if not self.path.exists():return None
        now=int(time.time() if now is None else now)
        keys={self.key(k,v):k for k,v in saved.items() if v.get('app')==app}
        current=self.key(name,saved[name])
        if current not in keys:return None
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM opt WHERE enabled=1').fetchone():return None
            prior=db.execute('SELECT last,stamp FROM recent').fetchone()
            db.execute('DELETE FROM recent')
            db.execute('INSERT INTO recent VALUES(?,?)',(current,now))
            if prior and prior[0] in keys and 0<=now-prior[1]<=1800:
                db.execute('INSERT INTO edges VALUES(?,?,1,0) ON CONFLICT(src,dst) DO UPDATE SET n=min(1000000,n+1)',(prior[0],current))
                db.execute('DELETE FROM edges WHERE rowid IN (SELECT rowid FROM edges ORDER BY rowid DESC LIMIT -1 OFFSET 512)')
            edges=[(dst,n,m) for dst,n,m in db.execute('SELECT dst,n,muted FROM edges WHERE src=? ORDER BY n DESC',(current,)) if dst in keys]
            if not edges:return None
            dst,n,muted=edges[0]
            total=sum(e[1] for e in edges)
            if muted or dst==current or n<2 or n*3<total*2:return None
            form_inputs(saved[keys[dst]],app)
            return dict(name=keys[dst],src=current,dst=dst,count=n,total=total)

def inspect_image(path,label=None,*,proposal=None,metadata=None,meanings=None):
    """Read-only local screenshot check, independent of any live desktop."""
    from PIL import Image
    with Image.open(path,formats=['PNG','JPEG','BMP']) as img:
        w,h=img.size
        if max(w,h)>4096 or w*h>4000000 or getattr(img,'n_frames',1)!=1:
            raise ValueError('Use a single screenshot up to 4096 per side and four million pixels.')
        if 'A' in img.getbands() or 'transparency' in img.info:
            if img.convert('RGBA').getchannel('A').getextrema()!=(255,255):
                raise ValueError('Use an opaque screenshot.')
        if proposal is not None:
            from fusion import inspect_file
            return inspect_file(img.convert('RGB'),metadata,proposal,meanings)
        if label is None:
            from widget_model import inspect_controls
            return inspect_controls(img.convert('RGB'))
        frame=Frame((),w,h,img.convert('RGB').tobytes())
    point,size,state=detect_box(frame,label)
    return dict(label=label,center=point,size=size,state=state,read_only=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Inspect a local screenshot without clicking.')
    parser.add_argument('screenshot')
    parser.add_argument('label',nargs='?')
    parser.add_argument('--controls',action='store_true',help='Find five control types without OCR')

    parser.add_argument('--propose',help='Read-only control request such as "press Apply"')
    parser.add_argument('--accessibility',type=Path,help='JSON snapshot of the same screenshot')
    args=parser.parse_args()
    if sum([args.controls,args.label is not None,args.propose is not None])!=1 or (args.propose is None)!=(args.accessibility is None):
        parser.error('Use a checkbox label, --controls or --propose with --accessibility.')
    try:
        meta=meanings=None
        if args.accessibility:
            from Native.controls import load_meanings
            if args.accessibility.stat().st_size>262144:raise ValueError('Accessibility inventory too large.')
            meta=json.loads(args.accessibility.read_text(encoding='utf-8'))
            meanings=load_meanings(Path.home()/'.finch'/'label-meanings.json')
        print(json.dumps(inspect_image(args.screenshot,args.label,proposal=args.propose,metadata=meta,meanings=meanings)))
    except Exception as exc:parser.error(str(exc))
