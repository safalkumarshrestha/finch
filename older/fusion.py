"""Read-only, single-frame proposals. No click or keyboard interface."""
import hashlib
from collections import deque

ACTIONS={'press':'button','edit':'text_field','open':'dropdown','adjust':'slider','toggle':'toggle'}

def norm(text):
    return ' '.join(text.casefold().split())

def parse(command):
    verb,sep,label=command.strip().partition(' ')
    if not sep or not label.strip() or not command.isprintable() or len(label)>100 or verb.lower() not in ACTIONS:
        raise ValueError('Use press, edit, open, adjust or toggle followed by a control label.')
    return verb.lower(),label.strip()

def valid_box(box,w,h):
    return (isinstance(box,(list,tuple)) and len(box)==4 and all(type(i)==int for i in box)
            and min(box[:2])>=0 and min(box[2:])>0 and box[0]+box[2]<=w and box[1]+box[3]<=h)

def overlap(a,b):
    x,y,w,h=a
    u,v,s,t=b
    shared=max(0,min(x+w,u+s)-max(x,u))*max(0,min(y+h,v+t)-max(y,v))
    return shared/min(w*h,s*t)

def aligned(a,b):
    x,y,w,h=a
    u,v,s,t=b
    return (overlap(a,b)>=.80 and min(w,s)>=.72*max(w,s) and min(h,t)>=.30*max(h,t)
            and abs(x+w/2-u-s/2)<=.12*max(w,s) and abs(y+h/2-v-t/2)<=.2*max(h,t))

def read_labels(words,role,box):
    x,y,w,h=box
    groups={}
    for word in words:
        groups.setdefault(word['line'],[]).append(word)
    for group in groups.values():
        group.sort(key=lambda g:g['x'])
        left=group[0]['x']
        right=max(g['x']+g['w'] for g in group)
        if not all(abs(g['y']+g['h']/2-y-h/2)<=h*.45 for g in group):continue
        if role=='button':
            if left<x or right>x+w:continue
        elif not 0<=x-right<=min(480,max(160,h*12)):continue
        yield right,' '.join(g['text'] for g in group),min(g['confidence'] for g in group)

def propose(command,visual,words,controls,meanings=None):
    verb,label=parse(command)
    role=ACTIONS[verb]
    def matches(text):
        if norm(label)==norm(text):return True
        return bool(meanings and meanings.decision(label,text))
    if not isinstance(controls,list) or len(controls)>300:raise ValueError('Invalid accessibility inventory.')
    for c in controls:
        if (not isinstance(c,dict) or c.get('role') not in ACTIONS.values()
            or not isinstance(c.get('name'),str) or len(c['name'])>160
            or not valid_box(c.get('box'),visual['width'],visual['height'])):
            raise ValueError('Invalid accessibility entry.')
    targets=[c for c in controls if c['role']==role and matches(c['name'])]
    if len(targets)!=1:raise ValueError('Need one accessible control matching the requested role and label.')
    target=targets[0]
    if target.get('enabled') is not True or target.get('visible') is not True:
        raise ValueError('Control is disabled or hidden.')
    candidates=[]
    for candidate in visual['controls']:
        if not aligned(candidate['box'],target['box']):continue
        candidates.append(candidate)
    if len(candidates)!=1 or candidates[0]['role']!=role or not .90<=candidates[0]['score']<=1:
        raise ValueError('Visual role or position is uncertain.')
    item=candidates[0]
    if any(other is not target and overlap(other['box'],item['box'])>.5 for other in controls):
        raise ValueError('Overlapping accessibility targets.')
    labels=list(read_labels(words,role,target['box']))
    if not labels:raise ValueError('No nearby label. Check the screenshot.')
    right,text,confidence=max(labels,key=lambda t:t[0])
    if (confidence<75 or norm(text)!=norm(target['name']) or
            sum(matches(s) for _,s,_ in labels)!=1 or (role=='button' and len(labels)!=1)):
        raise ValueError('OCR and accessibility labels disagree or are ambiguous.')
    if role!='button' and any(right<=c['box'][0]<target['box'][0] and
            abs(c['box'][1]+c['box'][3]/2-target['box'][1]-target['box'][3]/2)<=target['box'][3]/2
            for c in controls if c is not target):
        raise ValueError('Another control separates the label and target.')
    return dict(read_only=True,proposed=verb,label=text,role=role,box=item['box'],
                visual_score=item['score'],ocr_confidence=confidence,
                label_match='exact' if norm(label)==norm(text) else 'personal correction')

def observe(image):
    from widget_model import inspect_controls
    from vision import recognize
    return inspect_controls(image),recognize(image.tobytes(),*image.size)

def digest(image):
    return hashlib.sha256(image.tobytes()).hexdigest()

def inspect_file(image,metadata,command,meanings=None):
    if (metadata.get('size')!=list(image.size) or metadata.get('rgb_sha256')!=digest(image)):
        raise ValueError('Accessibility snapshot does not match this screenshot.')
    return propose(command,*observe(image),metadata.get('controls'),meanings)

def inventory(reader,source,nodes=None):
    root=reader.focus()
    if reader.h!=source.h or source.geometry()!=source.origin:raise ValueError('Window changed.')
    x,y,r,b=source.origin
    pending=deque([root])
    rows=[]
    visited=0
    while pending:
        node=pending.popleft()
        visited+=1
        if visited+len(pending)>800:raise ValueError('Window too complex.')
        info=node.element_info
        if info.element.CurrentIsPassword:raise ValueError('Password control present. Choose another window.')
        kind=(info.control_type or '').lower()
        role={'button':'button','edit':'text_field','combobox':'dropdown','slider':'slider','checkbox':'toggle'}.get(kind)
        if role:
            if reader.visible(node):
                rect=node.rectangle()
                box=[rect.left-x,rect.top-y,rect.width(),rect.height()]
                rows.append(dict(role=role,box=box,name=reader.label(node),enabled=bool(reader.enabled(node)),visible=True))
                if nodes is not None:nodes.append(node)
        elif kind not in ('document','text'):
            pending.extend(reader.children(node))
    return rows

def live(source,reader,command,meanings):
    from PIL import Image
    controls=inventory(reader,source)
    frame=source.frame()
    image=Image.frombytes('RGB',(frame.width,frame.height),frame.rgb)
    result=propose(command,*observe(image),controls,meanings)
    if inventory(reader,source)!=controls or source.frame()!=frame:
        raise ValueError('Window changed during inspection. Request another proposal.')
    return result

class StableTimeout(TimeoutError):
    """No change in the target state or window image after polling."""
