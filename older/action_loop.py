"""One reviewed UI Automation action with an explicit observable result."""
import math,re
from time import monotonic,sleep
import fusion
from switch_loop import WindowsSwitch

def parse(text):
    if not text.isprintable() or len(text)>220:raise ValueError('Use one short action.')
    m=re.fullmatch(r'(edit|select|adjust|press) (.+?) to (.+)',text,re.I)
    if not m:raise ValueError('Try edit Project title to Atlas.')
    verb,label,value=m.groups()
    verb=verb.lower()
    if verb=='press':
        p=re.fullmatch('(.+?) expect (.+)',label,re.I)
        if not p:raise ValueError('Use press Apply expect Status to Ready.')
        label,result=p.groups()
    else:result=label
    if not all(x.strip()==x and 0<len(x)<=100 for x in (label,result,value)):
        raise ValueError('Invalid label or value.')
    if verb=='adjust':
        if not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',value):raise ValueError('Use a numeric slider value.')
        value=float(value)
    return verb,label,result,value

class WindowsActions(WindowsSwitch):
    def controls(self):
        nodes=[]
        rows=fusion.inventory(self.reader,self.source,nodes)
        self.nodes={}
        for row,node in zip(rows,nodes):
            uid=tuple(node.element_info.element.GetRuntimeId())
            if not uid or uid in self.nodes:raise ValueError('Ambiguous runtime ID.')
            row['uid']=uid
            self.nodes[uid]=node
        return rows
    def node(self,target):
        node=self.nodes[target['uid']]
        if (self.source.geometry()!=self.source.origin or node.element_info.process_id!=self.source.process.pid
            or tuple(node.element_info.element.GetRuntimeId())!=target['uid']
            or not self.reader.enabled(node) or not self.reader.visible(node)
            or self.reader.label(node)!=target['name'] or node.element_info.element.CurrentIsPassword):
            raise ValueError('Control unavailable.')
        return node
    def options(self,node):
        return [item for item in node.descendants(control_type='ListItem') if self.reader.enabled(item)]
    def read(self,target):
        node=self.node(target)
        if target['role']=='slider':
            a=node.iface_range_value
            if a.CurrentIsReadOnly:raise ValueError('Read-only slider.')
            return a.CurrentValue,(a.CurrentMinimum,a.CurrentMaximum)
        if target['role']=='dropdown':
            items=self.options(node)
            selected=[self.reader.label(i) for i in items if i.iface_selection_item.CurrentIsSelected]
            if len(selected)!=1:raise ValueError('Need a single accessible selection.')
            return selected[0],tuple(self.reader.label(i) for i in items)
        a=node.iface_value
        return a.CurrentValue,bool(a.CurrentIsReadOnly)
    def send_action(self,verb,target,value):
        node=self.node(target)
        if verb=='press':node.iface_invoke.Invoke()
        elif verb=='edit':node.iface_value.SetValue(value)
        elif verb=='adjust':node.iface_range_value.SetValue(value)
        else:
            options=[i for i in self.options(node) if self.reader.label(i)==value]
            if len(options)!=1:raise ValueError('Option changed.')
            self.node(target)
            options[0].iface_selection_item.Select()

class Review:
    def __init__(self,source,text,meanings=None,policy=None):
        self.source,self.meanings,self.policy=source,meanings,policy
        self.verb,self.label,self.result,self.value=parse(text)
        self.used=False
        self.before=self.inspect()
        self.started=monotonic()
    def inspect(self):
        s=self.source
        rows=s.controls()
        image=s.image()
        visual,words=fusion.observe(image)
        def find(verb,label):
            result=fusion.propose(verb+' '+label,visual,words,rows,self.meanings)
            hits=[row for row in rows if row['role']==result['role'] and fusion.aligned(row['box'],result['box'])]
            if len(hits)!=1 or not hits[0].get('uid'):raise ValueError('Unstable identity.')
            return hits[0]
        target=find('open' if self.verb=='select' else self.verb,self.label)
        effect=find('edit',self.result) if self.verb=='press' else target
        current,limits=s.read(effect)
        if self.verb=='edit' and limits:raise ValueError('Read-only field.')
        if self.verb=='adjust' and not (math.isfinite(current) and limits[0]<=self.value<=limits[1]):
            raise ValueError('Outside slider range.')
        if self.verb=='select' and limits.count(self.value)!=1:raise ValueError('Need one exact option.')
        pixels=fusion.digest(image)
        if rows!=s.controls() or pixels!=fusion.digest(s.image()) or (current,limits)!=s.read(effect):
            raise ValueError('Window changed during review.')
        x,y,w,h=effect['box']
        return rows,target,effect,current,limits,pixels,fusion.digest(image.crop((x,y,x+w,y+h)))
    def apply(self,approved=False,wait=sleep):
        if self.used:raise ValueError('Approval consumed.')
        self.used=True
        if approved is not True or monotonic()-self.started>90:raise ValueError('Cancelled or expired.')
        if self.inspect()!=self.before or monotonic()-self.started>90:raise ValueError('Review changed or expired.')
        rows,target,effect,current,limits,_,crop=self.before
        if current==self.value:return 'Expected result already present. No input sent.'
        s=self.source
        policy=self.policy
        learning=policy is not None and policy.enabled
        if learning:
            key,arm=policy.choose(s.app,'verified-'+self.verb)
            schedule=policy.schedules[arm]
        else:schedule=(120,)*10
        elapsed=0
        try:
            s.send_action(self.verb,target,self.value)
            for count,ms in enumerate(schedule,1):
                wait(ms/1000)
                elapsed+=ms
                if s.controls()!=rows:raise ValueError('Inventory changed.')
                state,bounds=s.read(effect)
                if bounds!=limits:raise ValueError('Options or range changed.')
                if state==self.value:
                    wait(.12)
                    final=self.inspect()
                    if final[:3]!=self.before[:3] or final[3:5]!=(self.value,limits) or final[-1]==crop:
                        raise ValueError('Result did not stabilize or pixels did not change.')
                    if learning:policy.update(key,arm,elapsed+120+15*count)
                    return 'One action sent. Expected value and visual change verified.'
                if state!=current:raise ValueError('Unexpected result.')
            if fusion.digest(s.image())==self.before[5]:
                if learning:policy.update(key,arm,2000)
                raise fusion.StableTimeout('Timed out with the window unchanged.')
            raise TimeoutError('Timed out.')
        except Exception as exc:
            raise ValueError(f'Action may have occurred. {exc} No retry. Inspect before trying again.') from exc
