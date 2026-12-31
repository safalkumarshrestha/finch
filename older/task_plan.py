"""Bounded English goals, resolved anew before every reviewed step."""
import re
from time import sleep
import action_loop, switch_loop, fusion

def parse(text):
    if not text.isprintable() or len(text)>230:raise ValueError('Use one short task.')
    text=re.sub(r'^please +','',text.strip(),flags=re.I)
    goals=[]
    seen=set()
    for group,part in enumerate(re.split(r' +then +',text,flags=re.I)):
        for clause in re.split(r' +and +',part,flags=re.I):
            if re.search(r"\b(not|never|unless|except|or|before|after|if|dont|don't)\b",clause,re.I):
                raise ValueError('Use positive requests with and or then.')
            m=re.fullmatch(r'turn (.+?) (on|off)',clause,re.I)
            if m:clause='set '+m[1]+' to '+m[2].lower()
            if re.match('set ',clause,re.I):
                _,label,result,value=action_loop.parse('edit '+clause[4:])
                verb='toggle' if m else 'set'
            else:verb,label,result,value=action_loop.parse(clause)
            if fusion.norm(label) in seen:raise ValueError('Repeated target.')
            if goals and goals[-1][1]=='press':raise ValueError('Place a button last.')
            seen.add(fusion.norm(label))
            goals.append((group,verb,label,result,value))
    if not 2<=len(goals)<=5:raise ValueError('Use two to five goals.')
    return goals

class WindowsPanel(action_loop.WindowsActions):
    def controls(self):
        rows=super().controls()
        for row in rows:
            if row['role']=='toggle':row['state']=self.reader.checked(self.nodes[row['uid']])
        return rows

class Gate:
    """Distinguish preflight failure from uncertain delivery."""
    def __init__(self,source):
        self.source=source
        self.attempted=False
    def __getattr__(self,name):return getattr(self.source,name)
    def dispatch(self,method,*args):
        if self.attempted:raise ValueError('Duplicate input blocked.')
        self.attempted=True
        method(*args)
    def send_action(self,*args):self.dispatch(self.source.send_action,*args)
    def send(self,*args):self.dispatch(self.source.send,*args)

class Task:
    def __init__(self,source,text,meanings=None,policy=None,strategy=None,world=None):
        self.monitor=None
        if world and world.enabled:
            from world import Monitor
            self.monitor=Monitor(world,source)
        self.strategy=strategy
        self.episode=[]
        self.pending=parse(text)
        self.source,self.meanings,self.policy=source,meanings,policy
        self.done=[]
        self.trace=[]
        self.ids=set()
        self.review=None
        self.stopped=False
        self.replans=0
    def prepare(self):
        if self.stopped or self.review or not self.pending:raise ValueError('No step available.')
        rows=self.source.controls()
        reserved=set(self.ids)
        ready=[]
        for goal in self.pending:
            group,verb,label,result,value=goal
            matches=[r for r in rows if fusion.norm(r['name'])==fusion.norm(label)
                     or (self.meanings and self.meanings.decision(label,r['name']))]
            if len(matches)>1:raise ValueError('Ambiguous control '+label)
            if not matches:continue
            row=matches[0]
            if not row.get('uid') or row['uid'] in reserved:raise ValueError('Overlapping goals.')
            reserved.add(row['uid'])
            if self.monitor:self.monitor.track(row)
            if group!=self.pending[0][0] or not row['enabled'] or not row['visible']:continue
            if verb=='press' and len(self.pending)>1:continue
            role=row['role']
            op={'slider':'adjust','dropdown':'select','text_field':'edit','toggle':'toggle'}.get(role) if verb=='set' else verb
            if not op or {'adjust':'slider','select':'dropdown','edit':'text_field','toggle':'toggle','press':'button'}[op]!=role:
                raise ValueError('Unsupported target for '+label)
            if op=='toggle' and value.lower() not in ('on','off'):raise ValueError('Specify on or off.')
            ready.append((goal,row,op))
        if not ready:raise ValueError('No available control in this step. Earlier changes may remain.')
        i,self.credit=0,None
        if self.strategy and self.strategy.enabled:
            i,self.credit=self.strategy.choose(self.source.app,[item[2] for item in ready])
        forecast=''
        if self.monitor:
            choice,forecast=self.monitor.model.order(self.source.app,ready,i)
            if choice!=i:self.credit=None
            i=choice
        goal,row,op=ready[i]
        self.actor=row
        group,verb,label,result,value=goal
        self.gate=Gate(self.source)
        if op=='toggle':
            review=switch_loop.Review(self.gate,label,value.lower()=='on',self.meanings,self.policy)
            target=effect=review.target
        else:
            cmd=op+' '+label+(' expect '+result if op=='press' else '')+' to '+str(value)
            review=action_loop.Review(self.gate,cmd,self.meanings,self.policy)
            _,target,effect,*_=review.before
        if target!=row:raise ValueError('Control changed while planning.')
        if self.monitor:self.wanted=review.wanted if op=='toggle' else review.value
        self.resolved=(group,op,target['name'])
        self.goal,self.review,self.uid=goal,review,row['uid']
        prefix='Learned order • ' if i else ''
        if forecast:prefix=forecast+'\n'
        return prefix+f"{op} {target['name']} • expected {effect['name']} = {value}"
    def apply(self,approved=False,wait=sleep):
        if not self.review or self.stopped:raise ValueError('No reviewed step.')
        review,self.review=self.review,None
        if approved is not True:
            self.stopped=True
            raise ValueError('Task cancelled.')
        if self.monitor:
            try:self.monitor.begin()
            except Exception:
                self.stopped=True
                raise
        try:verdict=review.apply(True,wait)
        except Exception as exc:
            if self.gate.attempted and self.strategy and isinstance(exc.__cause__,fusion.StableTimeout):
                self.strategy.finish(self.episode+[self.credit],False)
            if self.gate.attempted or self.replans>=1:
                self.stopped=True
                raise
            self.replans+=1
            return 'Preflight stopped before input. Inspect the revised step and approve again.'
        if self.monitor:
            try:self.monitor.end(self.actor,self.gate.attempted,self.wanted)
            except Exception:
                self.stopped=True
                raise
        self.done.append(verdict)
        self.trace.append((*self.resolved,self.gate.attempted))
        self.ids.add(self.uid)
        self.pending.remove(self.goal)
        if self.strategy and self.strategy.enabled:
            if self.gate.attempted:self.episode.append(self.credit)
            if not self.pending or self.pending[0][0]!=self.goal[0]:
                self.strategy.finish(self.episode,True)
                self.episode.clear()
        return verdict
