"""Single-use, explicitly reviewed switch actions on a pinned window."""
from time import monotonic,sleep
from statistics import median
import fusion

def position(image,box):
    x,y,w,h=box
    if not 1.6<=w/h<=2.6:raise ValueError('Unsupported switch shape.')
    gray=image.crop((x,y,x+w,y+h)).convert('L')
    def sample(cx):
        return median(gray.getpixel((cx+i,h//2+j)) for i in range(-h//8,h//8+1)
                      for j in range(-h//8,h//8+1))
    left,right=sample(h//2),sample(w-1-h//2)
    if max(left,right)<190 or abs(left-right)<55:
        raise ValueError('Uncertain switch thumb position.')
    return right>left

class WindowsSwitch:
    def __init__(self,source,reader):
        self.source,self.reader=source,reader
        self.app=source.process.exe()
        self.title=source.title
    def image(self):
        from PIL import Image
        f=self.source.frame()
        return Image.frombytes('RGB',(f.width,f.height),f.rgb)
    def controls(self):
        nodes=[]
        rows=fusion.inventory(self.reader,self.source,nodes)
        self.nodes={}
        for row,node in zip(rows,nodes):
            if row['role']!='toggle':continue
            key=tuple(node.element_info.element.GetRuntimeId())
            if not key or key in self.nodes:raise ValueError('Switch identity unavailable.')
            self.nodes[key]=node
            row.update(uid=key,state=self.reader.checked(node))
        return rows
    def send(self,target):
        # Invoke only the exact UI Automation element, never a screen coordinate.
        node=self.nodes[target['uid']]
        s=self.source
        if (s.geometry()!=s.origin or not self.reader.visible(node) or not self.reader.enabled(node)
                or self.reader.label(node)!=target['name'] or self.reader.checked(node)!=target['state']
                or tuple(node.element_info.element.GetRuntimeId())!=target['uid']
                or node.element_info.process_id!=s.process.pid):
            raise ValueError('Switch changed before activation.')
        self.reader.toggle(node)

class Review:
    def __init__(self,source,label,wanted,meanings=None,policy=None):
        if type(wanted)!=bool:raise ValueError('Specify on or off.')
        self.source=source
        self.command='toggle '+label
        self.wanted=wanted
        self.meanings=meanings
        self.policy=policy
        self.used=False
        self.target,self.pixels,self.rows=self.inspect()
        self.started=monotonic()
    def inspect(self):
        rows=self.source.controls()
        image=self.source.image()
        result=fusion.propose(self.command,*fusion.observe(image),rows,self.meanings)
        matches=[c for c in rows if c['role']=='toggle' and fusion.aligned(c['box'],result['box'])]
        if len(matches)!=1 or not matches[0].get('uid'):raise ValueError('Need one identifiable switch.')
        target=matches[0]
        if position(image,result['box']) is not target.get('state'):
            raise ValueError('Visible and accessible switch states disagree.')
        pixels=fusion.digest(image)
        if rows!=self.source.controls() or pixels!=fusion.digest(self.source.image()):
            raise ValueError('Window changed during inspection.')
        return target,pixels,rows
    def current(self):
        rows=self.source.controls()
        hits=[r for r in rows if r.get('uid')==self.target['uid']]
        if len(hits)!=1 or type(hits[0].get('state'))!=bool:
            raise ValueError('Lost the switch or its state.')
        state=hits[0]['state']
        if rows!=[dict(r,state=state) if r==self.target else r for r in self.rows]:
            raise ValueError('Control inventory changed.')
        return state
    def apply(self,approved=False,wait=sleep):
        if self.used:raise ValueError('Review already consumed.')
        self.used=True
        if approved is not True or monotonic()-self.started>90:raise ValueError('Cancelled or expired.')
        if self.inspect()!=(self.target,self.pixels,self.rows) or monotonic()-self.started>90:
            raise ValueError('Reviewed window changed or expired. Request a fresh review.')
        if self.target['state']==self.wanted:return 'Already verified. No action sent.'
        policy=self.policy
        learning=policy is not None and policy.enabled
        if learning:
            key,arm=policy.choose(self.source.app,'fused-switch')
            schedule=policy.schedules[arm]
        else:schedule=(120,)*10
        if self.current()!=self.target['state']:raise ValueError('State changed. Review again.')
        elapsed=0
        try:
            self.source.send(self.target)
            for count,ms in enumerate(schedule,1):
                wait(ms/1000)
                elapsed+=ms
                if self.current()==self.wanted:
                    # Allow an animation to settle without ever repeating the action.
                    for _ in range(5):
                        wait(.10)
                        elapsed+=100
                        if self.current()!=self.wanted:raise ValueError('Switch reverted.')
                        image=self.source.image()
                        try:shown=position(image,self.target['box'])
                        except ValueError:continue
                        if shown==self.wanted:break
                    else:raise ValueError('Visible and accessible switch states disagree.')

                    target,pixels,rows=self.inspect()
                    if target!=dict(self.target,state=self.wanted) or pixels==self.pixels or self.current()!=self.wanted:
                        raise ValueError('Final switch identity or state changed.')
                    if learning:policy.update(key,arm,elapsed+15*count)
                    return 'One switch action sent. Visual and accessible states verified.'
            if fusion.digest(self.source.image())==self.pixels:
                if learning:policy.update(key,arm,2000)
                raise fusion.StableTimeout('Timed out with the window unchanged.')
            raise TimeoutError('Verification timed out.')
        except Exception as exc:
            raise ValueError(f'Action may have occurred. {exc} No retry. Inspect the switch before a new review.') from exc
