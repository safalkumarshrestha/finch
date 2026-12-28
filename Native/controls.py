"""Desktop control goals. Explicit local approval only, no network interface."""
from collections import deque
from pathlib import Path
from time import sleep
import json, sys, tempfile, os
if __package__:
    from .inspect_app import Windows, Mac
else:
    from inspect_app import Windows, Mac

class Stop(RuntimeError): pass
class VerificationTimeout(Stop): pass

def safe_label(value):
    return (isinstance(value,str) and 0<len(value)<=160 and value.strip()==value
            and value.isprintable())

ROLES={k:role for role,labels in {
    'branch':('treeitem','tree item','axdisclosuretriangle'),
    'checkbox':('checkbox','check box','axcheckbox'),
    'radio':('radiobutton','radio button','axradiobutton'),
    'tab':('tabitem','page tab','axtab')
}.items() for k in labels}

def kind(g):return g.get('role','checkbox')

def describe(g):
    if kind(g)=='branch':return ('Expand ' if g['on'] else 'Collapse ')+g['name']
    return (('Select '+kind(g)+' ') if kind(g)!='checkbox' else ('Turn ON ' if g['on'] else 'Turn OFF '))+g['name']

def validate(profile):
    if not isinstance(profile,dict) or not safe_label(profile.get('app')):raise Stop('Invalid app identity.')
    goals=profile.get('goals')
    if not isinstance(goals,list) or not 1<=len(goals)<=8:raise Stop('Choose 1–8 settings.')
    guards=profile.get('requires',[])
    if not isinstance(guards,list) or len(guards)>5:raise Stop('Invalid navigation context.')
    for guard in guards:
        if not isinstance(guard,dict) or kind(guard) not in ('tab','branch') or guard.get('on') is not True:
            raise Stop('Invalid navigation context.')
        validate(dict(app=profile['app'],goals=[guard]))
    names=set()
    for g in goals:
        if not isinstance(g,dict) or not safe_label(g.get('name')) or type(g.get('on')) is not bool:
            raise Stop('Invalid setting.')
        if not isinstance(g.get('id'),str) or len(g['id'])>240 or g['name'] in names:raise Stop('Duplicate or invalid setting.')
        if kind(g) not in ('checkbox','radio','tab','branch'):raise Stop('Unsupported role.')
        if kind(g)!='checkbox' and ((not g['on'] and kind(g)!='branch') or len(goals)!=1):
            raise Stop('Review one radio choice or tab at a time.')
        names.add(g['name'])

def scan(reader,w):
    if not reader.current(w):raise Stop('Focus changed.')
    q=deque([w]);visited=0;rows=[]
    while q:
        el=q.popleft();visited+=1
        if visited>800:raise Stop('Window too complex. Choose a smaller settings window.')
        role=reader.role(el).lower()
        if role in ('entry','edit','text','password text','axtextfield','axsecuretextfield','document','axtextarea'):continue
        if role in ROLES and reader.visible(el):
            state=reader.checked(el)
            if ROLES[role]!='branch' or state is not None:
                name=reader.label(el).strip()
                if safe_label(name):
                    rows.append((dict(name=name,id=reader.key(el),on=state,role=ROLES[role]),el))
        children=reader.children(el)
        if len(children)>120 or visited+len(children)+len(q)>800:raise Stop('Control tree too large.')
        q.extend(children)
    if not reader.current(w):raise Stop('Focus changed.')
    return rows

def locate(rows,goal,reader):
    pairs=[p for p in rows if p[0]['name']==goal['name']]
    if len(pairs)!=1:raise Stop('Missing or ambiguous setting: '+goal['name'])
    item,el=pairs[0]
    if kind(item)!=kind(goal) or item['id']!=goal['id'] or type(item['on']) is not bool or not reader.enabled(el):
        raise Stop('Changed, disabled or mixed-state setting: '+goal['name'])
    return item,el

class TimingPolicy:
    """Per-app, per-role bandit. Arms change read timing only."""
    schedules=((120,)*10,(30,60,90,120,150,150,150,150,150,150),
               (75,75,90,120,140,140,140,140,140,140))
    def __init__(self,path):
        self.path=path
        self.enabled=False
        self.rows={}
        self.warning=''
        if path.exists():
            try:
                data=json.loads(path.read_text())
                if data['version']!=1 or type(data['enabled'])!=bool or not isinstance(data['rows'],dict) or len(data['rows'])>256:raise ValueError()
                for key,row in data['rows'].items():
                    if len(key)!=32 or not isinstance(row,list) or len(row)!=3:raise ValueError()
                    for n,cost in row:
                        if type(n)!=int or not 0<=n<=10**12 or type(cost) not in (int,float) or not 0<=cost<=3000:raise ValueError()
                self.rows=data['rows']
                self.enabled=data['enabled'] is True
            except Exception:self.warning='Invalid timing data. Reset to resume learning.'
    def persist(self):
        try:
            save(self.path,dict(version=1,enabled=self.enabled,rows=self.rows))
            self.warning=''
        except OSError:
            self.enabled=False
            self.warning='Could not save timing data. Learning paused.'
    def reset(self):
        self.rows.clear()
        self.enabled=False
        self.persist()
    def choose(self,app,role):
        import hashlib,math
        key=hashlib.blake2s(json.dumps([app,role]).encode(),digest_size=16).hexdigest()
        row=self.rows.get(key,[[0,0] for _ in self.schedules])
        total=sum(n for n,_ in row)
        for arm,(n,_) in enumerate(row):
            if n==0:return key,arm
        # Lower confidence bound on cost, with occasional exploration.
        return key,min(range(3),key=lambda i:row[i][1]-18*math.sqrt(math.log(total+1)/row[i][0]))
    def update(self,key,arm,cost):
        if not self.enabled:return
        if key not in self.rows and len(self.rows)>=256:self.rows.pop(next(iter(self.rows)))
        row=self.rows.setdefault(key,[[0,0] for _ in self.schedules])
        n,old=row[arm]
        row[arm]=[n+1,round(old+(cost-old)/min(8,n+1),3)]
        self.persist()
    def summary(self):
        return self.warning or f"{len(self.rows)} contexts • {sum(n for row in self.rows.values() for n,_ in row)} outcomes"

def replay(reader,profile,report,wait=sleep,window=None,*,changed=None):
    validate(profile)
    w=reader.focus() if window is None else window
    def observe():
        if not reader.current(w) or reader.identity(w)!=profile['app']:raise Stop('Wrong app or focus changed.')
        rows=scan(reader,w)
        for guard in profile.get('requires',[]):
            if not locate(rows,guard,reader)[0]['on']:raise Stop('Navigation context changed.')
        return [locate(rows,g,reader) for g in profile['goals']]
    outcomes=[]
    policy=getattr(reader,"timing",None)
    state=observe()
    for i,g in enumerate(profile['goals']):
        state=observe()
        item,el=state[i]
        if item['on']==g['on']:
            report(g['name']+' already set')
            continue
        if (not reader.current(w) or reader.identity(w)!=profile['app'] or
                not reader.visible(el) or not reader.enabled(el) or
                reader.label(el).strip()!=item['name'] or reader.key(el)!=item['id'] or
                ROLES.get(reader.role(el).lower())!=kind(item) or reader.checked(el)!=item['on']):
            raise Stop('State changed before activation.')
        learning=policy is not None and policy.enabled
        if learning:
            key,arm=policy.choose(profile['app'],kind(g))
            schedule=policy.schedules[arm]
        else:schedule=(120,)*10
        reader.toggle(el)
        elapsed=0
        for count,delay in enumerate(schedule,1):
            wait(delay/1000)
            elapsed+=delay
            if observe()[i][0]['on']==g['on']:
                if learning:
                    wait(.03)
                    if observe()[i][0]['on']!=g['on']:raise Stop('Unstable setting. No retry sent.')
                    outcomes.append((key,arm,elapsed+30+15*count))
                break
        else:
            if learning:policy.update(key,arm,2000)
            raise VerificationTimeout('Could not verify '+g['name']+'. No retry sent.')
        if changed is not None and kind(g)=='checkbox':changed.append(g.copy())
        report(g['name']+' verified')
    if any(a['on']!=g['on'] for (a,_),g in zip(observe(),profile['goals'])):
        raise Stop('Settings changed during the run. Review them.')
    for outcome in outcomes:policy.update(*outcome)
    return True

class WinBoxes(Windows):
    def window_token(self,w):
        import win32process,psutil
        if not self.gui.IsWindow(self.h) or w.handle!=self.h:raise Stop('Window closed.')
        pid=win32process.GetWindowThreadProcessId(self.h)[1]
        return self.gui.GetWindowText(self.h),(self.h,pid,psutil.Process(pid).create_time(),tuple(w.element_info.element.GetRuntimeId()))
    def activate(self,w):
        self.gui.SetForegroundWindow(self.h)
    def identity(self,w):
        import psutil,win32process
        return psutil.Process(win32process.GetWindowThreadProcessId(self.h)[1]).exe()
    def checked(self,el):
        if self.role(el).lower()=='treeitem':
            try:v=el.iface_expand_collapse.CurrentExpandCollapseState
            except Exception:return None
            return bool(v) if v in (0,1) else None
        if ROLES.get(self.role(el).lower()) in ('radio','tab'):
            return bool(el.iface_selection_item.CurrentIsSelected)
        v=el.iface_toggle.CurrentToggleState
        return bool(v) if v in (0,1) else None
    def toggle(self,el):
        if self.role(el).lower()=='treeitem':
            iface=el.iface_expand_collapse
            return iface.Collapse() if self.checked(el) else iface.Expand()
        if ROLES.get(self.role(el).lower()) in ('radio','tab'):el.iface_selection_item.Select()
        else:el.iface_toggle.Toggle()

class MacBoxes(Mac):
    def window_token(self,w):
        err,pid=self.ax.AXUIElementGetPid(w,None)
        if err:raise Stop('Window closed.')
        return str(self.attr(w,'AXTitle') or ''),(pid,w)
    def activate(self,w):
        import AppKit
        pid=self.window_token(w)[1][0]
        app=AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if not app or not app.activateWithOptions_(0):raise Stop('Activation denied.')
        if self.ax.AXUIElementPerformAction(w,'AXRaise')!=0:raise Stop('Raise denied.')
    def identity(self,w):
        import AppKit
        return str(AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier() or '')
    def checked(self,el):
        v=self.attr(el,'AXValue')
        return bool(v) if v in (0,1) else None
    def toggle(self,el):
        if self.ax.AXUIElementPerformAction(el,'AXPress')!=0:raise Stop('AXPress rejected.')

def adapter():
    if sys.platform=='win32':return WinBoxes()
    if sys.platform=='darwin':return MacBoxes()
    if sys.platform.startswith('linux'):
        if __package__:from .linux_atspi import Boxes
        else:from linux_atspi import Boxes
        return Boxes()
    raise Stop('No adapter for this desktop.')

def save(path,items):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(items,f)
    os.replace(f.name,path)

def observe_settings(reader,w=None):
    """Only unique, enabled settings. No text fields, pixels or raw events."""
    if w is None:w=reader.focus()
    app=reader.identity(w)
    if not safe_label(app):raise Stop('Unavailable application identity.')
    rows=scan(reader,w)
    settings={}
    for item,el in rows:
        label=item['name']
        if sum(row['name']==label for row,_ in rows)!=1:raise Stop('Duplicate control labels.')
        if type(item['on']) is bool and reader.enabled(el):
            settings[label]=dict(item)
    if not settings or not reader.current(w):raise Stop('No stable controls.')
    return app,settings

def demonstration(before,after):
    app,old=before
    identity,new=after
    if app!=identity or old.keys()!=new.keys():raise Stop('Application or settings changed. Scan again.')
    if any(old[k]['id']!=new[k]['id'] or kind(old[k])!=kind(new[k]) for k in old):raise Stop('Control identity changed.')
    profile={'app':app,'goals':[new[k].copy() for k in old if new[k]['on']!=old[k]['on'] and (kind(new[k])=='checkbox' or new[k]['on'])]}
    if not profile['goals']:raise Stop('No changed settings detected.')
    validate(profile)
    return profile

def interpret(snapshot,command):
    """Ground a previously unseen request against visible labels only."""
    import re
    app,settings=snapshot
    goals=[]
    for clause in command.split(';'):
        m=re.fullmatch(r'(?:turn )?(on|off|enable|disable|select) (.+)', ' '.join(clause.casefold().split()))
        if not m:raise Stop('Use on Show grid or off Show tips. Separate goals with semicolons.')
        words=set(m[2].split())
        if words.intersection({'not','except','never','without','and','or'}):raise Stop('Use separate positive goals.')
        matches=[g for k,g in settings.items() if k.casefold()==m[2]]
        if not matches:matches=[g for k,g in settings.items() if words<=set(k.casefold().split())]
        if len(matches)!=1:raise Stop('Use a unique visible label.')
        if (kind(matches[0])!='checkbox')!=(m[1]=='select'):raise Stop('Use select for a tab or radio option and on/off for a checkbox.')
        goals.append(dict(matches[0],on=m[1] in ('on','enable','select')))
    profile={'app':app,'goals':goals}
    validate(profile)
    return profile

def stages(profile):
    if not isinstance(profile,dict):raise Stop('Invalid sequence.')
    parts=profile.get('stages',[profile])
    if not isinstance(parts,list) or not 1<=len(parts)<=6:raise Stop('Use one to six stages.')
    for stage in parts:
        validate(stage)
        if 'stages' in stage or stage['app']!=profile.get('app'):raise Stop('Use one application per sequence.')
    if sum(len(s['goals']) for s in parts)>12:raise Stop('Maximum twelve settings per sequence.')
    return parts

class MissingTarget(Stop):
    """Only raised before sending any input to the requested setting."""
    def __init__(self,app,goal,rows):
        super().__init__('Missing setting: '+goal['name'])
        self.app=app
        self.goal=goal.copy()
        self.snapshot=[g.copy() for g,_ in rows]

def check_destination(reader,w,stage):
    goal=stage['goals'][0]
    rows=scan(reader,w)
    for guard in stage.get('requires',[]):
        if not locate(rows,guard,reader)[0]['on']:raise Stop('Navigation context changed.')
    if any(g['name'].casefold()==goal['name'].casefold() or g['id']==goal['id'] for g,_ in rows):
        return
    if goal['id'].strip() and kind(goal) in ('radio','checkbox'):
        raise MissingTarget(stage['app'],goal,rows)

def plan_recovery(reader,w,missing,wait=sleep):
    goal=missing.goal
    if not goal['id'].strip():raise Stop('Cannot confirm the original control ID.')
    action='select' if kind(goal)=='radio' else ('on' if goal['on'] else 'off')
    route=navigate(reader,w,missing.app,missing.snapshot,goal['name'],action,wait)
    end=stages(route)[-1]['goals'][0]
    if any(goal[k]!=end[k] for k in ('name','id','on')) or kind(goal)!=kind(end):
        raise Stop('The discovered control does not match the original setting.')
    return route

def apply_recovery(reader,w,missing,route,report,wait=sleep):
    if not reader.current(w) or reader.identity(w)!=missing.app:raise Stop('Original window lost.')
    if [g for g,_ in scan(reader,w)]!=missing.snapshot:raise Stop('View changed after recovery review.')
    parts=stages(route)
    if route['app']!=missing.app or any(len(p['goals'])!=1 for p in parts):
        raise Stop('Invalid recovery route.')
    for part in parts[:-1]:
        g=part['goals'][0]
        if kind(g) not in ('tab','branch') or not g['on']:raise Stop('Unexpected recovery action.')
    final=parts[-1]['goals'][0]
    if kind(final)!=kind(missing.goal) or any(final[k]!=missing.goal[k] for k in ('name','id','on')):
        raise Stop('Recovery goal changed.')
    execute_sequence(reader,route,report,wait,window=w)

def execute_sequence(reader,profile,report,wait=sleep,window=None,detect_missing=False,observed=None,changed=None):
    parts=stages(profile)
    if window is None:window=reader.focus()
    for i,stage in enumerate(parts,1):
        if not reader.current(window) or reader.identity(window)!=stage['app']:raise Stop('Original window lost.')
        report(f'Stage {i} of {len(parts)}')
        if observed is not None and kind(stage['goals'][0])=='checkbox':
            rows=scan(reader,window)
            for goal in stage['goals']:
                item,_=locate(rows,goal,reader)
                if item['on']!=observed.get(goal['name'].casefold()) and item['on']!=goal['on']:
                    raise Stop('Setting changed since discovery.')
        if detect_missing and i==len(parts) and i>1:check_destination(reader,window,stage)
        replay(reader,stage,report,wait,window,changed=changed)
        if i<len(parts):wait(.25)

def tab_state(reader,w):
    app=reader.identity(w)
    if not safe_label(app):raise Stop('Unavailable application identity.')
    rows=scan(reader,w)
    tabs=[item for item,el in rows if kind(item)=='tab']
    if not 2<=len(tabs)<=6 or sum(t['on'] is True for t in tabs)!=1:
        raise Stop('Search needs 2–6 visible tabs with one selected.')
    for t in tabs:
        validate(dict(app=app,goals=[dict(t,on=True)]))
        locate(rows,t,reader)
    return app,tabs,rows

def search_tabs(reader,w,approved,label,on,wait=sleep):
    """Navigate only the approved strip. Never change a discovered setting."""
    app,tabs=approved
    if type(on)!=bool or not safe_label(label):raise Stop('Invalid search.')
    original=next(t for t in tabs if t['on'])
    def observe(expected):
        identity,current,rows=tab_state(reader,w)
        if identity!=app or current!=[dict(t,on=t==expected) for t in tabs]:
            raise Stop('App, tab list or selection changed. Inspect the window.')
        return rows
    def stage(t):return dict(app=app,goals=[dict(t,on=True)])
    active=original
    def visit(t):
        nonlocal active
        observe(active)
        if active!=t:
            replay(reader,stage(t),lambda _:None,wait,w)
            active=t
            wait(.25)
        return observe(t)
    matches=[]
    try:
        for tab in [original]+[t for t in tabs if t!=original]:
            rows=visit(tab)
            for item,el in rows:
                if kind(item)=='checkbox' and item['name'].casefold()==label.casefold():
                    locate(rows,item,reader)
                    matches.append(dict(app=app,stages=[stage(tab),dict(app=app,goals=[dict(item,on=on)])]))
    finally:
        if active!=original:visit(original)
    if len(matches)!=1:raise Stop('Expected one exact checkbox label across the reviewed tabs.')
    stages(matches[0])
    return matches[0]

def navigate(reader,w,app,approved,label,action,wait=sleep,limit=16):
    """Search one tab strip and newly revealed expandable rows, then unwind."""
    if not safe_label(app) or not safe_label(label) or action not in ('on','off','select'):raise Stop('Invalid target.')
    routes,_=discover_routes(reader,w,app,approved,{label.casefold():(action,label)},wait,limit)
    return routes[label]

def discover_routes(reader,w,app,approved,requested,wait=sleep,limit=16,*,label_key=str.casefold):
    if not safe_label(app) or not 1<=len(requested)<=4:raise Stop('Invalid discovery scope.')
    def inspect():
        if not reader.current(w) or reader.identity(w)!=app:raise Stop('Original window lost.')
        return scan(reader,w)
    def snapshot(rows):
        return sorted((kind(g),g['name'],g['id'],g['on'] is True,g['on'] is False) for g,_ in rows)
    def step(g,on=True):return dict(app=app,goals=[dict(g,on=on)])
    def move(g,on):
        replay(reader,step(g,on),lambda _:None,wait,w)
        wait(.2)
    initial=inspect()
    if [g for g,_ in initial]!=approved:raise Stop('Window changed since review.')
    tabs=[g for g,_ in initial if kind(g)=='tab']
    if tabs:tab_state(reader,w)
    original=next((g for g in tabs if g['on']),None)
    matches={key:[] for key in requested}
    def explore(rows,path,prior):
        nonlocal limit
        visible=snapshot(rows)
        candidates=[]
        for g,el in rows:
            if (kind(g),g['name'],g['id']) in prior:continue
            key=label_key(g['name'])
            if key in requested:
                action,label=requested[key]
                if kind(g)==('radio' if action=='select' else 'checkbox'):
                    locate(rows,g,reader)
                    matches[key].append((path+[step(g,action!='off')],g['on']))
            if kind(g)=='branch' and g['on'] is False and reader.enabled(el):
                locate(rows,g,reader)
                candidates.append(g)
        seen={(kind(g),g['name'],g['id']) for g,_ in rows}
        for g in candidates:
            if limit<=0 or len(path)>=5:raise Stop('Navigation limit reached. Start closer to the target.')
            limit-=1
            if snapshot(inspect())!=visible:raise Stop('Navigation changed.')
            move(g,True)
            try:
                children=inspect()
                if not locate(children,g,reader)[0]['on']:raise Stop('Branch closed.')
                explore(children,path+[step(g)],seen)
            finally:
                now=inspect()
                if not locate(now,g,reader)[0]['on']:raise Stop('Branch changed.')
                move(g,False)
                if snapshot(inspect())!=visible:raise Stop('Previous view could not be restored.')
    for tab in [original]+[g for g in tabs if g!=original]:
        if snapshot(inspect())!=snapshot(initial):raise Stop('Initial view changed.')
        if tab!=original:move(tab,True)
        try:
            rows=inspect()
            if [g for g,_ in rows if kind(g)=='tab']!=[dict(t,on=t==tab) for t in tabs]:
                raise Stop('Unexpected tab layout.')
            explore(rows,[step(tab)] if tab else [],set())
        finally:
            if tab!=original:
                if not locate(inspect(),tab,reader)[0]['on']:raise Stop('Selected tab changed.')
                move(original,True)
        if snapshot(inspect())!=snapshot(initial):raise Stop('Original view changed.')
    routes={};observed={}
    for key,hits in matches.items():
        label=requested[key][1]
        if len(hits)!=1:raise Stop(f'Need one accessible match for {label}. Found {len(hits)}.')
        path,observed[key]=hits[0]
        parts=json.loads(json.dumps(path))
        for i,part in enumerate(parts):
            part['requires']=[s['goals'][0].copy() for s in parts[:i]]
        profile=dict(app=app,stages=parts)
        stages(profile)
        routes[label]=profile
    return routes,observed

class PinnedReader:
    """Keep checking the same native reference and title throughout replay."""
    def __init__(self,reader,w,token):
        self.reader,self.window,self.token=reader,w,token
    def __getattr__(self,name):return getattr(self.reader,name)
    def current(self,w):
        return w is self.window and self.reader.current(w) and self.reader.window_token(w)==self.token

def pin_window(reader,profile):
    parts=stages(profile)
    w=reader.focus()
    title,ref=token=reader.window_token(w)
    if not safe_label(title) or not ref:raise Stop('Need a titled, identifiable window.')
    pinned=PinnedReader(reader,w,token)
    if not pinned.current(w) or pinned.identity(w)!=profile['app']:raise Stop('Wrong target application.')
    rows=scan(pinned,w)
    for goal in parts[0]['goals']:locate(rows,goal,pinned)
    return pinned,json.loads(json.dumps(profile))

def compile_chain(command,profiles,workflows):
    """Expand named skills in order without activating any application."""
    import re
    if not isinstance(command,str) or len(command)>240 or not command.isprintable():
        raise Stop('Use a short single-line chain.')
    clauses=re.split(r'\s+then\s+',command.strip(),flags=re.I)
    if not 2<=len(clauses)<=4:raise Stop('Combine two to four named skills with then.')
    items=[];seen=set();count=0
    for clause in clauses:
        match=re.fullmatch(r'(routine|workflow)\s+(.+)',clause,re.I)
        if not match:raise Stop('Use routine Name or workflow Name for each step.')
        group,name=match[1].lower(),match[2].casefold()
        table=profiles if group=='routine' else workflows
        names=[k for k in table if safe_label(k) and k.casefold()==name]
        if len(names)!=1:raise Stop('Unknown or ambiguous '+group+': '+name)
        key=names[0]
        if (group,key) in seen:raise Stop('Repeated skill: '+key)
        seen.add((group,key))
        entries=[dict(title=None,profile=table[key])] if group=='routine' else check_template(table[key])
        for entry in entries:
            profile=entry['profile']
            count+=sum(len(stage['goals']) for stage in stages(profile))
            items.append(dict(skill=group+' '+key,title=entry['title'],profile=profile))
    if len(items)>4 or count>16:raise Stop('Limit of four windows and sixteen goals.')
    fixed=[item for item in items if item['title'] is not None]
    if len(fixed)>1:check_template(fixed)
    return json.loads(json.dumps(items))

def interpret_outcome(text,profiles,workflows,examples,*,policy=None):
    if __package__:from .setting_intent import Model,split_request
    else:from setting_intent import Model,split_request
    labels=set()
    for profile in list(profiles.values())+[item['profile'] for flow in workflows.values() for item in check_template(flow)]:
        for part in stages(profile):
            labels.update(g['name'] for g in part['goals'] if kind(g)=='checkbox')
    parts,ordered=split_request(text,labels)
    model=Model(examples)
    goals=[]
    for label,phrase in parts:
        state=model.predict(phrase)
        if state is None:raise Stop('Uncertain wording: '+phrase+'. Use explicit settings or teach a phrase.')
        goals.append(('on ' if state else 'off ')+label)
    command=(' then ' if ordered else ' and ').join(goals)
    return command,compile_outcome(command,profiles,workflows,canonical=True,policy=policy)

def compile_outcome(command,profiles,workflows,*,canonical=False,policy=None):
    """Find an exact cover of requested settings using complete saved skills."""
    requested,ordered=parse_goals(command if canonical else english_settings(command))
    keys=tuple(requested)
    def candidate(entries,source):
        items=[];effects=[];targets={};cost=0
        for entry in entries:
            profile=entry['profile']
            parts=stages(profile)
            app=profile['app']
            title=entry['title']
            actions=[g for part in parts for g in part['goals']]
            cost+=len(actions)
            # No unrelated setting changes, implicit tab closures or trailing navigation.
            if kind(actions[-1])!='checkbox':return
            for g in actions:
                if kind(g) in ('tab','branch') and g['on']:continue
                label=g['name'].casefold()
                if (kind(g)!='checkbox' or label not in requested or label in targets
                        or g['on']!=(requested[label][0]=='on')):return
                effects.append(label)
                route=tuple((kind(a),a['id'],a['name']) for a in actions if kind(a) in ('tab','branch'))
                targets[label]=(app,title,g['id'],g['name'],route)
            items.append(dict(skill=source,title=title,profile=profile))
        return items,tuple(effects),targets,cost
    options=[]
    for name,profile in profiles.items():
        if safe_label(name):
            options.append(candidate([dict(title=None,profile=profile)],'routine '+name))
    for name,parts in workflows.items():
        if safe_label(name):
            options.append(candidate(check_template(parts),'workflow '+name))
    by_key={k:[] for k in keys}
    for option in options:
        if option:
            for key in option[1]:by_key[key].append(option)
    if any(not choices for choices in by_key.values()):
        missing=', '.join(requested[k][1] for k,v in by_key.items() if not v)
        raise Stop('No compatible saved skill for '+missing+'. Teach a routine first.')
    best=None
    identities={k:set() for k in keys}
    titles={k:set() for k in keys}
    budget=4096
    def search(items,effects,targets,cost,used):
        nonlocal best,budget
        if len(effects)==len(keys):
            if len({i['profile']['app'] for i in items})<2:return
            for k,(app,title,uid,label,route) in targets.items():
                identities[k].add((app,uid,label,route if not uid else ()))
                if title:titles[k].add(title)
            score=(len(items),cost,used,sum(i['title'] is None for i in items),
                   -sum(policy.value(i['profile']) for i in items) if policy else 0,
                   tuple(i['skill'].casefold() for i in items))
            if best is None or score<best[0]:best=(score,items)
            return
        key=next(k for k in keys if k not in effects)
        for group,add,ids,extra in by_key[key]:
            budget-=1
            if budget<0:raise Stop('Too many possible plans. Use named skills.')
            if len(items)+len(group)>4 or cost+extra>16 or targets.keys() & ids.keys():continue
            if ordered and effects+add!=keys[:len(effects)+len(add)]:continue
            combined=items+group
            seen={}
            for item in combined:
                app=item['profile']['app']
                title=(item['title'] or '').casefold()
                prior=seen.setdefault(app,set())
                if prior and (not title or '' in prior or title in prior):break
                prior.add(title)
            else:
                search(combined,effects+add,{**targets,**ids},cost+extra,used+1)
    search([],(),{},0,0)
    if best is None:raise Stop('No complete cross-application plan. Use discover for one window or chain named skills.')
    if any(len(identities[k])>1 or len(titles[k])>1 for k in keys):
        raise Stop('Multiple possible targets. Use a named chain instead.')
    return json.loads(json.dumps(best[1]))

def describe_chain(items):
    lines=[]
    for i,item in enumerate(items,1):
        title=item['title'] or 'Select a live window'
        lines.append(f"{i}. {item['skill']} • {title}\n{item['profile']['app']}")
        for part in stages(item['profile']):
            lines.append('    '+', '.join(describe(g) for g in part['goals']))
    return '\n'.join(lines)

def bind_chain(items,pending,reader):
    if not 2<=len(items)<=4 or len(pending)>=len(items):raise Stop('Invalid chain length.')
    item=items[len(pending)]
    pinned,profile=pin_window(reader,item['profile'])
    if item['title'] is not None and pinned.token[0]!=item['title']:raise Stop('Wrong saved window.')
    if any(r.token==pinned.token for r,_ in pending):raise Stop('Each skill needs its own window.')
    if pending:queue_preview(pending+[(pinned,profile)])
    pinned.initial_view=[g for g,_ in scan(pinned,pinned.window)]
    return pinned,profile

def queue_preview(queue):
    if not 2<=len(queue)<=4:raise Stop('Pin two to four windows.')
    template(queue)
    lines=[]
    count=0
    for i,(reader,profile) in enumerate(queue,1):
        goals=[g for part in stages(profile) for g in part['goals']]
        count+=len(goals)
        lines.append(f"{i}. {reader.token[0]}  [{profile['app']}]")
        lines.extend('    '+describe(g) for g in goals)
    if count>16:raise Stop('Use at most sixteen goals in a window queue.')
    return '\n'.join(lines)

def run_queue(queue,report,wait=sleep,*,policy=None):
    verified=[]
    queue_preview(queue)
    for reader,_ in queue:
        if reader.window_token(reader.window)!=reader.token:raise Stop('Pinned window changed before launch.')
    previous=None
    for i,(reader,profile) in enumerate(queue,1):
        w=reader.window
        if previous:
            if not previous.current(previous.window):raise Stop('Focus changed between windows.')
            if reader.window_token(w)!=reader.token:raise Stop('Next window changed.')
            reader.activate(w)
            for _ in range(15):
                if reader.current(w):break
                if not previous.current(previous.window):raise Stop('Unexpected window during switch.')
                wait(.1)
        if not reader.current(w):raise Stop('Expected window is not active.')
        if hasattr(reader,'initial_view') and [g for g,_ in scan(reader,w)]!=reader.initial_view:
            raise Stop('Window changed since chain review. Inspect before continuing.')
        report(f'Window {i} of {len(queue)}')
        changed=False
        def observe(line):
            nonlocal changed
            if line.endswith(' verified'):changed=True
            report(line)
        try:execute_sequence(reader,profile,observe,wait,window=w)
        except VerificationTimeout:
            if policy and reader.current(w) and reader.identity(w)==profile['app']:
                policy.feedback(profile,False)
            raise
        if not reader.current(w):raise Stop('Lost the target window.')
        if changed:verified.append(i)
        previous=reader
    return verified

def start_demo(reader):
    w=reader.focus()
    token=reader.window_token(w)
    if not safe_label(token[0]) or not token[1]:raise Stop('Choose a titled window.')
    pinned=PinnedReader(reader,w,token)
    return pinned,observe_settings(pinned,w)

def finish_demo(record):
    pinned,before=record
    if not pinned.current(pinned.window):raise Stop('Return to the original demonstration window.')
    return pinned,demonstration(before,observe_settings(pinned,pinned.window))

def check_template(items):
    if not isinstance(items,list) or not 2<=len(items)<=4:raise Stop('Use two to four windows.')
    seen=set()
    count=0
    for item in items:
        if not isinstance(item,dict) or not safe_label(item.get('title')):raise Stop('Invalid title.')
        profile=item.get('profile')
        count+=sum(len(part['goals']) for part in stages(profile))
        key=profile['app'],item['title'].casefold()
        if key in seen:raise Stop('Use distinct window titles within each app.')
        seen.add(key)
    if count>16:raise Stop('Maximum sixteen goals.')
    return items

def template(queue):
    items=[dict(title=r.token[0],profile=p) for r,p in queue]
    return json.loads(json.dumps(check_template(items)))

def bind_next(items,pending,reader):
    check_template(items)
    if len(pending)>=len(items):raise Stop('All windows are bound.')
    item=items[len(pending)]
    pinned,profile=pin_window(reader,item['profile'])
    if pinned.token[0]!=item['title']:raise Stop('Expected '+item['title']+'.')
    if any(r.token==pinned.token for r,_ in pending):raise Stop('Window already bound.')
    return pinned,profile

class RoutePolicy:
    """Rank saved routes to one exact setting. No automatic fallback."""
    def __init__(self,path):
        self.path=path
        self.rows={}
        self.enabled=False
        self.warning=''
        if path.exists():
            try:
                data=json.loads(path.read_text())
                rows=data['rows']
                if data['version']!=1 or type(data['enabled'])!=bool or not isinstance(rows,dict) or len(rows)>512:raise ValueError()
                for key,pair in rows.items():
                    if len(key)!=32 or not isinstance(pair,list) or len(pair)!=2 or any(type(n)!=int or n<0 or n>1000000 for n in pair):raise ValueError()
                self.rows=rows
                self.enabled=data['enabled']
            except Exception:self.warning='Invalid route data. Reset route history.'
    def store(self):
        try:
            save(self.path,dict(version=1,enabled=self.enabled,rows=self.rows))
            self.warning=''
        except OSError:
            self.enabled=False
            self.warning='Could not save route history. Learning paused.'
    def record(self,key,success):
        if not self.enabled:return
        if key not in self.rows and len(self.rows)>=512:self.rows.pop(next(iter(self.rows)))
        pair=self.rows.setdefault(key,[0,0])
        if sum(pair)>=32:pair[:]=[n//2 for n in pair]
        pair[0 if success else 1]+=1
        self.store()
    def rank(self,reader,w,profiles,action,label):
        import hashlib
        if action not in ('on','off','select') or not safe_label(label):raise Stop('Use suggest on Show totals.')
        app=reader.identity(w)
        rows=scan(reader,w)
        context=sorted((kind(g),g['id'],g['name'],str(g['on'])) for g,_ in rows if kind(g) in ('tab','branch'))
        ranked=[]
        targets=set()
        for name,p in profiles.items():
            if not safe_label(name) or p.get('app')!=app:continue
            parts=stages(p)
            if any(len(s['goals'])!=1 for s in parts):continue
            goals=[s['goals'][0] for s in parts]
            final=goals[-1]
            if any(kind(g) not in ('tab','branch') or not g['on'] for g in goals[:-1]):continue
            if kind(final)!=('radio' if action=='select' else 'checkbox') or final['on']!=(action!='off') or final['name'].casefold()!=label.casefold():continue
            try:
                locate(rows,goals[0],reader)
                if any(not locate(rows,g,reader)[0]['on'] for g in parts[0].get('requires',[])):continue
            except Stop:continue
            targets.add((final['name'],final['id']))
            key=hashlib.blake2s(json.dumps([app,context,parts],sort_keys=True).encode(),digest_size=16).hexdigest()
            wins,losses=self.rows.get(key,[0,0]) if self.enabled else (0,0)
            score=(wins+1)/(wins+losses+2)
            ranked.append((score,len(parts),name,key,wins,losses))
        if len(targets)>1:raise Stop('Different control IDs or labels. Choose a routine manually.')
        if not ranked:raise Stop('No matching saved route here. Try navigate or teach a routine.')
        return sorted(ranked,key=lambda r:(-r[0],r[1],r[2].casefold()))
    def execute(self,reader,w,profiles,action,label,selection,report,wait=sleep):
        choices=self.rank(reader,w,profiles,action,label)
        if selection not in choices:raise Stop('Route or context changed. Request a new suggestion.')
        _,_,name,key,_,_=selection
        changed=False
        def log(line):
            nonlocal changed
            if line.endswith(' verified'):changed=True
            report(line)
        try:execute_sequence(reader,profiles[name],log,wait,window=w,detect_missing=True)
        except Stop:
            if reader.current(w) and reader.identity(w)==profiles[name]['app']:self.record(key,False)
            raise
        if changed:self.record(key,True)

class PlanPolicy(RoutePolicy):
    """Greedy contextual bandit with a symmetric prior and bounded evidence."""
    @staticmethod
    def key(profile):
        import hashlib
        return hashlib.blake2s(json.dumps(stages(profile),sort_keys=True).encode(),digest_size=16).hexdigest()
    def value(self,profile):
        if not self.enabled:return 0
        wins,losses=self.rows.get(self.key(profile),(0,0))
        return (wins-losses)/(wins+losses+4)
    def feedback(self,profile,result):
        if not self.enabled or type(result)!=bool:return
        key=self.key(profile)
        if key not in self.rows and len(self.rows)>=512:
            self.warning='Plan memory full. New routes were not learned.'
            return
        self.record(key,result)
    def configure(self,mode):
        if mode=='reset':self.rows.clear()
        elif self.warning and not self.enabled:raise Stop('Reset plan history first.')
        elif mode not in ('on','off'):raise Stop('Choose on, off or reset.')
        self.enabled=mode=='on'
        self.store()

def english_settings(text):
    """Translate a small English grammar into exact, reviewable checkbox goals."""
    import re
    if not isinstance(text,str) or len(text)>240 or not text.isprintable():
        raise Stop('Use one short line of settings.')
    text=' '.join(text.split()).rstrip('.?!')
    text=re.sub(r'^(?:(?:can|could|would) you )?(?:please,? )?', '',text,flags=re.I)
    text=re.sub(r',? please$','',text,flags=re.I)
    text=re.sub(r',? and then ', ' then ',text,flags=re.I)
    text=re.sub(r', (and|then) ',r' \1 ',text,flags=re.I)
    segments=re.split(r' (and|then|before|after) ',text,flags=re.I)
    joins=[x.casefold() for x in segments[1::2]]
    if len(set(joins))>1 or (len(joins)>1 and joins[0] in ('before','after')):
        raise Stop('Use one connector. Only two goals can use before or after.')
    if len(joins)>3:raise Stop('Use at most four settings.')
    clauses=segments[::2]
    if joins==['after']:clauses.reverse()
    goals=[]
    for clause in clauses:
        m=re.fullmatch(r'(?:turn|switch)(?:ing)? (on|off) (.+)',clause,re.I)
        suffix=re.fullmatch(r'(?:turn|switch)(?:ing)? (.+) (on|off)',clause,re.I)
        setting=re.fullmatch(r'set(?:ting)? (.+) to (on|off)',clause,re.I)
        verb=re.fullmatch(r'(enable|disable|enabling|disabling|show|hide|showing|hiding|check|uncheck) (.+)',clause,re.I)
        if m and suffix:raise Stop('Give a single state per setting.')
        if m:state,label=m.groups()
        elif suffix or setting:label,state=(suffix or setting).groups()
        elif verb:
            word,label=verb.groups()
            word=word.casefold()
            state='on' if word in ('enable','enabling','show','showing','check') else 'off'
        else:raise Stop('Try Show the grid and hide tips, or Turn on Auto save.')
        label=re.sub(r'^the ','',label,flags=re.I)
        if (not safe_label(label) or re.search(r'[,;:?!]|\b(?:no|not|never|except|unless|without|instead|if|maybe|or|and|then|before|after|don.t|do|but|only|on|off|toggle|please|either|neither|nor)\b',label,re.I)):
            raise Stop('Use a clear checkbox label and one explicit state.')
        if verb and word in ('show','hide','showing','hiding'):label='Show '+label
        goals.append(state.lower()+' '+label)
    result=(' and ' if set(joins)=={'and'} else ' then ').join(goals)
    parse_goals(result,allow_one=True)
    return result

def parse_goals(command,allow_one=False):
    import re
    if not isinstance(command,str) or len(command)>240:raise Stop('Request too long.')
    ordered=bool(re.search(r'\s+then\s+',command,re.I))
    if ordered and re.search(r'\s+and\s+',command,re.I):raise Stop('Use either then or and.')
    clauses=re.split(r'\s+(?:then|and)\s+',command.strip(),flags=re.I)
    if not (1 if allow_one else 2)<=len(clauses)<=4:raise Stop('Use two to four goals separated by and or then.')
    requested={}
    for clause in clauses:
        match=re.fullmatch(r'(on|off)\s+(.+)',clause,re.I)
        if not match or not safe_label(match[2]):raise Stop('Use plan on Show grid and off Show tips.')
        action,label=match[1].lower(),match[2]
        if label.casefold() in requested:raise Stop('Repeated or conflicting setting: '+label)
        requested[label.casefold()]=(action,label)
    return requested,ordered

def transfer_key(label):
    words=label.casefold().split()
    if len(words)>1 and words[0]=='display':words[0]='show'
    return ' '.join(words)

def transfer_source(profiles,name):
    matches=[p for n,p in profiles.items() if n.casefold()==name.casefold()]
    if not safe_label(name) or len(matches)!=1:raise Stop('Name one saved routine to transfer.')
    source=matches[0]
    parts=stages(source)
    if (any(len(step['goals'])!=1 for step in parts)
            or any(kind(g) not in ('tab','branch') or not g['on'] for step in parts[:-1] for g in step['goals'])
            or kind(parts[-1]['goals'][0])!='checkbox'):
        raise Stop('Transfer requires a single checkbox with optional navigation.')
    goal=parts[-1]['goals'][0]
    return source['app'],goal['name'],goal['on']

def load_meanings(path):
    if __package__:from .control_match import Corrections
    else:from control_match import Corrections
    return Corrections(json.loads(path.read_text()) if path.exists() else [])

def teach_meaning(path,text,approve):
    before=path.read_bytes() if path.exists() else None
    if text.casefold()=='reset':
        updated,prompt=[], 'Clear all personal label corrections?'
    else:
        revised,prompt=load_meanings(path).edit(text)
        updated=revised.rows
    if not approve(prompt+'\nLabels are stored locally in plain text. No settings will change.'):return False
    if (path.read_bytes() if path.exists() else None)!=before:raise Stop('Corrections changed. Try again.')
    save(path,updated)
    return True

def transfer_plan(reader,w,app,approved,source,wait=sleep,*,meanings=None):
    origin,label,on=source
    if origin.casefold()==app.casefold():raise Stop('Choose a different application for transfer.')
    if __package__:from .control_match import classifier
    else:from control_match import classifier
    model=classifier()
    key=transfer_key(label)
    source_prediction=model.predict(label)
    def match(candidate):
        literal=transfer_key(candidate)
        if literal==key:return key
        decision=meanings.decision(label,candidate) if meanings else None
        if decision is not None:return key if decision else literal
        if source_prediction is None:return literal
        prediction=model.predict(candidate)
        if prediction and prediction[0]==source_prediction[0]:return key
        return literal
    routes,observed=discover_routes(reader,w,app,approved,{key:('on' if on else 'off',label)},
                                    wait,label_key=match)
    profile=routes[label]
    target=stages(profile)[-1]['goals'][0]['name']
    if [g for g,_ in scan(reader,w)]!=approved:raise Stop('Destination changed during search.')
    semantic=transfer_key(target)!=key
    personal=bool(semantic and meanings and meanings.decision(label,target))
    return dict(personal=personal,semantic=semantic,profile=profile,before=approved,names=[target],observed={target.casefold():observed[key]},
                discovered={target:profile},transfer=origin+' / '+label+' → '+app+' / '+target)

def discover_plan(reader,w,app,approved,command,policy,wait=sleep):
    requested,_=parse_goals(command,allow_one=True)
    profiles,observed=discover_routes(reader,w,app,approved,requested,wait)
    plan=compose_plan(reader,w,profiles,command,policy)
    if plan['before']!=approved:raise Stop('Initial view changed during discovery.')
    plan['observed']=observed
    plan['discovered']=profiles
    return plan

def compose_plan(reader,w,profiles,command,policy):
    import itertools
    requested,ordered=parse_goals(command,allow_one=True)
    app=reader.identity(w)
    before=[g for g,_ in scan(reader,w)]
    options=[policy.rank(reader,w,profiles,a,label)[:4] for a,label in requested.values()]
    if reader.identity(w)!=app or [g for g,_ in scan(reader,w)]!=before:raise Stop('View changed while planning.')
    best=None
    for picks in itertools.product(*options):
        routes=[stages(profiles[p[2]]) for p in picks]
        if any(sum(kind(step['goals'][0])=='tab' for step in parts)>1 for parts in routes):continue
        ids=[parts[-1]['goals'][0]['id'] for parts in routes]
        if len(set(filter(None,ids)))!=sum(bool(x) for x in ids):continue
        orders=[tuple(range(len(picks)))] if ordered else itertools.permutations(range(len(picks)))
        for order in orders:
            groups=[]
            for i in order:
                parts=routes[i]
                prefix=parts[:-1]
                guards=parts[-1].get('requires',[])
                goal=parts[-1]['goals'][0]
                if groups and (prefix,guards)==groups[-1][:2]:
                    groups[-1][2].append(goal)
                else:groups.append((prefix,guards,[goal]))
            # Direct controls are known to be accessible only in the initial view.
            if any(not prefix for prefix,_,_ in groups[1:]):continue
            length=sum(len(prefix)+1 for prefix,_,_ in groups)
            if length>6:continue
            cost=(sum(1-p[0] for p in picks),length,order,tuple(p[2] for p in picks))
            if best is not None and cost>=best[0]:continue
            plan=[]
            for prefix,guards,goals in groups:
                plan.extend(prefix)
                required=list(guards)
                for part in prefix:
                    nav=part['goals'][0]
                    if nav not in required:required.append(nav)
                plan.append(dict(app=app,goals=goals,requires=required))
            profile=dict(app=app,stages=plan)
            try:stages(profile)
            except Stop:continue
            best=(cost,dict(profile=profile,names=[picks[i][2] for i in order],before=before))
    if best is None:raise Stop('No compatible plan fits. Check control IDs, order or route length.')
    return json.loads(json.dumps(best[1]))

def run_plan(reader,w,plan,report,wait=sleep):
    if not reader.current(w) or reader.identity(w)!=plan['profile']['app']:raise Stop('Original window lost.')
    if [g for g,_ in scan(reader,w)]!=plan['before']:raise Stop('View changed after review. Request a new plan.')
    changed=[]
    execute_sequence(reader,plan['profile'],report,wait,window=w,observed=plan.get('observed'),changed=changed)
    if not reader.current(w) or reader.identity(w)!=plan['profile']['app']:raise Stop('Original window lost.')
    # Return only after every stage succeeded, never from partial execution.
    candidates=[]
    for profile in plan.get('discovered',{}).values():
        parts=stages(profile)
        goal=parts[-1]['goals'][0]
        if goal not in changed:continue
        if profile['app']!=plan['profile']['app'] or len(parts[-1]['goals'])!=1:continue
        if any(len(step['goals'])!=1 or kind(step['goals'][0]) not in ('tab','branch')
               or not step['goals'][0]['on'] for step in parts[:-1]):continue
        if parts[-1].get('requires',[])!=[step['goals'][0] for step in parts[:-1]]:continue
        candidates.append(profile)
    return json.loads(json.dumps(candidates))

def acquire_skills(path,profiles,candidates,approve):
    """Save reviewed single-target routes as one batch. No window snapshots."""
    additions={}
    used={name.casefold() for name in profiles}
    def signature(profile):
        return [dict(step,requires=step.get('requires',[])) for step in stages(profile)]
    existing=[signature(p) for p in profiles.values()]
    for profile in candidates:
        parts=signature(profile)
        if parts in existing:continue
        goal=parts[-1]['goals'][0]
        base=('Learned '+('on ' if goal['on'] else 'off ')+goal['name'])[:145].rstrip()
        name=base
        n=1
        while name.casefold() in used:
            n+=1
            name=f'{base} ({n})'
        used.add(name.casefold())
        existing.append(parts)
        additions[name]=profile
    if not additions:return []
    lines=[name+' • '+profile['app']+'\n'+' → '.join(describe(step['goals'][0]) for step in stages(profile))
           for name,profile in additions.items()]
    if not approve('\n\n'.join(lines)):return []
    disk=json.loads(path.read_text()) if path.exists() else {}
    if disk!=profiles:raise Stop('Saved routines changed. Reopen Finch before saving.')
    save(path,{**profiles,**additions})
    profiles.update(additions)
    return list(additions)

def main(initial=None):
    import tkinter as tk
    from tkinter import ttk,messagebox,simpledialog
    if sys.platform=='win32':
        import ctypes
        try:ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
        except AttributeError:pass
    root=tk.Tk();root.title('Finch • Desktop routines')
    path=Path.home()/'.finch'/'controls.json'
    plans=PlanPolicy(path.with_name('plan-history.json'))
    routes=RoutePolicy(path.with_name('route-history.json'))
    timing=TimingPolicy(path.with_name("verification-timing.json"))
    profiles=json.loads(path.read_text()) if path.exists() else {}
    body=ttk.Frame(root,padding=18);body.pack(fill='both',expand=True)
    ttk.Label(body,text='Desktop control routines',font=('TkDefaultFont',16,'bold')).pack(anchor='w')
    ttk.Label(body,text='Use a non-sensitive app. Scan, then select settings to change.\nReplay sets the saved values. Switch away from the target to interrupt.').pack(anchor='w',pady=10)
    picker=ttk.Combobox(body,state='readonly',width=55,values=list(profiles));picker.pack(fill='x')
    if profiles:picker.current(0)
    info=tk.StringVar(value='Scan a window or choose a saved routine.')
    ttk.Label(body,textvariable=info,wraplength=550).pack(anchor='w',pady=8)
    listing=tk.Listbox(body,width=70,height=9,selectmode='multiple',exportselection=False);listing.pack(fill='both',expand=True)
    scanned=[];app=''
    def later(op,needs_adapter=True):
        root.iconify()
        def perform():
            try:
                reader=adapter() if needs_adapter else None
                if reader is not None:reader.timing=timing
                op(reader)
            except Exception as e:info.set('Stopped. Earlier changes may remain. '+str(e))
            finally:
                summary.set(timing.summary());enabled.set(timing.enabled)
                route_enabled.set(routes.enabled)
                if routes.warning:info.set(info.get()+" • "+routes.warning)
                root.deiconify();root.lift()
        root.after(5000,perform)
    def teach():
        if not messagebox.askokcancel('Inspect once','Switch to the target within 5 seconds. Finch reads control names and states.'):return
        listing.delete(0,'end');scanned.clear()
        def inspect(reader):
            nonlocal app
            w=reader.focus();app=reader.identity(w)
            if not safe_label(app):raise Stop('Unavailable app identity.')
            rows=scan(reader,w)
            for item,el in rows:
                if type(item['on']) is not bool or not reader.enabled(el) or sum(x['name']==item['name'] for x,_ in rows)!=1:continue
                if kind(item)!='checkbox' and item['on']:continue
                scanned.append(dict(item,on=not item['on']))
                listing.insert('end',describe(scanned[-1]))
            info.set(app+' • '+str(len(scanned))+' eligible settings. Choose rows to save the displayed goals.')
        later(inspect)
    baseline=None
    def stage(profile):
        nonlocal app
        app=profile['app'];scanned.clear();listing.delete(0,'end')
        for g in profile['goals']:
            scanned.append(g)
            listing.insert('end',describe(g))
        listing.selection_set(0,'end')
        info.set('Review inferred goals. Deselect unwanted rows and use Save selected. No input sent.')
    def begin():
        nonlocal baseline
        if not messagebox.askokcancel('Before','Switch to a non-sensitive settings window in five seconds. Finch will read visible control labels and states once.'):return
        baseline=None;scanned.clear();listing.delete(0,'end')
        def before(reader):
            nonlocal baseline
            baseline=start_demo(reader)
            info.set('Change settings in that window yourself. Return here and choose Capture after.')
        later(before)
    def end():
        if not baseline:return info.set('Capture before first.')
        if not messagebox.askokcancel('After','Switch back to the same window within five seconds for a second scan.'):return
        def after(reader):
            nonlocal baseline
            pinned,result=finish_demo(baseline)
            baseline=None;stage(result)
            root.deiconify();root.lift()
            summary=pinned.token[0]+'\n'+'\n'.join(describe(g) for g in result['goals'])
            if messagebox.askyesno('Add demonstration to window queue?',summary+'\nAppend all these goals? No input will be sent.',default='no'):
                candidate=queue+[(pinned,result)]
                if queue:template(candidate)
                queue[:]=candidate
                info.set('Demonstrated: '+' → '.join(r.token[0] for r,_ in queue)+'. Capture another window or save workflow.')
        later(after)
    def request(predicted=None):
        command='use form '+predicted[0] if predicted else simpledialog.askstring('Propose settings','Example: on grid; off tips. Or find on Show totals. Switch to the target within five seconds after OK.',initialvalue=initial or '')
        if not command:return
        if command.strip().lower().startswith('workflow '):
            return load_workflow(command.strip().split(None,1)[1])
        parts=command.strip().split(None,2)
        meaning_path=path.with_name('label-meanings.json')
        if parts and parts[0].lower()=='meaning':
            text=command.strip()[len(parts[0]):].strip()
            try:
                if not text:
                    rows=load_meanings(meaning_path).rows
                    return messagebox.showinfo('Personal meanings','\n'.join(a+(' = ' if yes else ' ≠ ')+b for a,b,yes in rows) or 'No corrections. Try meaning Scale bar equals Distance ruler.')
                def confirm(prompt):
                    return messagebox.askokcancel('Review label correction',prompt,default='cancel')
                if teach_meaning(meaning_path,text,confirm):info.set('Label corrections updated.')
                else:info.set('Cancelled. No corrections changed.')
            except Exception as e:info.set(str(e))
            return
        if parts and parts[0].lower()=='learning':
            mode=command.strip().casefold()
            if mode in ('learning on','learning off','learning reset'):
                prompt={'learning on':'Learn from window queues? Save hashed routes and outcome counts locally. Verification timeouts count as failures. You can rate verified changes after each run.',
                        'learning off':'Pause learning and ignore saved plan scores?',
                        'learning reset':'Erase all plan scores and turn off plan learning?'}[mode]
                if not messagebox.askokcancel('Plan learning',prompt,default='cancel'):return
                try:plans.configure(parts[1].lower())
                except Stop as e:return info.set(str(e))
            return info.set(plans.warning or ('Plan learning '+('on' if plans.enabled else 'off')+f' • {len(plans.rows)} routes. Use learning on, off or reset.'))
        wording_path=path.with_name('setting-phrases.json')
        if parts and parts[0].lower()=='wording':
            if __package__:from .setting_intent import Model
            else:from setting_intent import Model
            if command.strip().casefold()=='wording reset':
                if messagebox.askyesno('Reset wording','Remove all custom setting phrases?',default='no'):
                    save(wording_path,{})
                    info.set('Custom phrases cleared.')
                return
            if len(parts)!=3 or parts[1].lower() not in ('on','off'):return info.set('Use wording on light up or wording reset.')
            try:
                examples=json.loads(wording_path.read_text()) if wording_path.exists() else {}
                phrase=' '.join(parts[2].casefold().split())
                state=parts[1].lower()=='on'
                examples[phrase]=state
                if Model(examples).predict(phrase)!=state:raise Stop('Use a more distinctive phrase.')
                if messagebox.askokcancel('Teach setting wording',phrase+' → '+parts[1].upper()+'\nSave this action phrase locally in plain text for all supported settings? Omit labels and private data.',default='cancel'):
                    save(wording_path,examples)
                    info.set('Saved. Try interpret with two saved checkbox names.')
            except Exception as e:info.set(str(e))
            return
        if parts and parts[0].lower() in ('chain','goal','interpret'):
            if queue:return info.set('Save or clear the current window queue first.')
            planner=compile_outcome if parts[0].lower()=='goal' else compile_chain
            try:
                task=command.strip()[len(parts[0]):].strip()
                explanation=''
                if parts[0].lower()=='interpret':
                    examples=json.loads(wording_path.read_text()) if wording_path.exists() else {}
                    parsed,items=interpret_outcome(task,profiles,workflows,examples,policy=plans)
                    explanation=task+'\nInterpreted as: '+parsed+'\n\n'
                elif parts[0].lower()=='goal':items=planner(task,profiles,workflows,policy=plans)
                else:items=planner(task,profiles,workflows)
            except Exception as e:return info.set(str(e))
            if not messagebox.askokcancel('Review combined skills',explanation+describe_chain(items)+'\n\nInspect these windows in order? No changes until final approval.',default='cancel'):return
            pending=[]
            def bind_prompt():
                if len(pending)==len(items):
                    queue[:]=pending
                    info.set('Chain ready. Review the queue or save it as a workflow.')
                    review_queue()
                    return
                item=items[len(pending)]
                prompt=describe_chain([item])+'\nFocus this window within five seconds.'
                if not messagebox.askokcancel(f'Bind {len(pending)+1} of {len(items)}',prompt,default='cancel'):
                    info.set('Cancelled. No changes applied.');return
                def bind(reader):
                    pending.append(bind_chain(items,pending,reader))
                    root.after_idle(bind_prompt)
                later(bind)
            bind_prompt()
            return
        if len(parts)==3 and [x.lower() for x in parts[:2]]==['form','discovery']:parts=['discovery','form',parts[2]]
        if len(parts)==3 and [x.lower() for x in parts[:2]]==['form','prediction']:parts=['prediction','form',parts[2]]
        if parts and (parts[0].lower()=='form' or (len(parts)>=2 and parts[0].lower() in ('teach','use','forget','discovery','prediction') and parts[1].lower()=='form')):
            if sys.platform!='win32':return info.set('Live form actions currently require Windows.')
            sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
            try:import vision
            finally:sys.path.pop(0)
            forms_path=path.with_name('form-templates.json')
            mode=parts[0].lower()
            history=vision.FormDiscovery(path.with_name('form-discovery.sqlite3'))
            predictor=vision.NextForm(path.with_name('form-predictions.sqlite3'))
            if mode=='prediction':
                option=parts[2].lower() if len(parts)==3 else ''
                if option not in ('on','off','reset'):return info.set('Use form prediction on, off or reset.')
                prompt={'on':'Learn pairs of verified saved form runs in the same application? Store hashed identifiers, counts and the last completion time locally.',
                        'off':'Pause predictions and keep counts and dismissals?',
                        'reset':'Turn predictions off and forget counts and dismissals? Saved forms stay available.'}[option]
                if messagebox.askokcancel('Next form',prompt,default='cancel'):
                    predictor.configure(option);info.set('Form prediction: '+option)
                return
            if mode=='discovery':
                option=parts[2].lower() if len(parts)==3 else ''
                if option not in ('on','off','reset'):return info.set('Use form discovery on, off or reset.')
                prompt={'on':'Count completed multi-step form commands locally? Store hashed patterns and counts. Suggest templates after two verified runs.',
                        'off':'Pause discovery and retain existing counts?',
                        'reset':'Pause discovery and clear counts and dismissals? Saved forms stay available.'}[option]
                if messagebox.askokcancel('Form discovery',prompt,default='cancel'):
                    history.configure(option);info.set('Form discovery: '+option)
                return
            if mode!='form':
                if len(parts)!=3 or not safe_label(parts[2]):return info.set('Use teach form Search, use form Search or forget form Search.')
                name=parts[2].casefold()
                try:forms=json.loads(forms_path.read_text()) if forms_path.exists() else {}
                except Exception as e:return info.set(str(e))
                if mode=='teach':
                    if name in forms:return info.set('Name in use. Choose another name.')
                    if not messagebox.askokcancel('Teach form','Capture two local OCR snapshots of a non-sensitive form? Start with empty text inputs. Switch to it in five seconds.',default='cancel'):return
                    def start(_):
                        source=vision.WindowsForm()
                        before=vision.form_snapshot(source)
                        root.deiconify();root.lift()
                        prompt='Switch to '+source.title+' and change the fields yourself. Leave the form open without submitting. Return here and choose OK, then focus the form again within five seconds.'
                        if not messagebox.askokcancel('Demonstrate changes',prompt,default='cancel'):return
                        def finish(_):
                            after=vision.form_snapshot(source)
                            root.deiconify();root.lift()
                            button=simpledialog.askstring('Optional final action','Leave blank or specify a button and result, e.g. press Preview expect Ready. Cancel discards the demonstration.')
                            if button is None:return
                            model=vision.learn_form(source.process.exe(),before,after,button.strip())
                            text='\n'.join(s['role']+' '+s['label']+(' → '+s['expect'] if 'expect' in s else '') for s in model['steps'])
                            if not messagebox.askokcancel('Save '+name,model['app']+'\n'+text+'\nSave this order, labels and optional button rule in plain text? Input values are omitted.',default='cancel'):return
                            if (json.loads(forms_path.read_text()) if forms_path.exists() else {})!=forms:raise Stop('Saved forms changed. Try again.')
                            save(forms_path,{**forms,name:model})
                            info.set('Saved. Open an empty form and request use form '+name+'.')
                        root.after_idle(lambda:later(finish,False))
                    later(start,False)
                    return
                if name not in forms:return info.set('No matching form. Saved names: '+', '.join(forms))
                if mode=='forget':
                    if messagebox.askyesno('Forget form','Delete '+name+'?',default='no'):
                        del forms[name];save(forms_path,forms);info.set('Form deleted.')
                    return
                model=forms[name]
                if predicted and model!=predicted[1]:return info.set('Suggested form changed. Request it again.')
                try:
                    values={}
                    for label in vision.form_inputs(model,model['app']):
                        value=simpledialog.askstring('New form inputs',label+' — enter a non-sensitive value or exact option')
                        if value is None:return
                        values[label]=value
                    steps=vision.bind_form(model,model['app'],values)
                except Exception as e:return info.set(str(e))
            else:
                try:steps=vision.parse_form(command.strip()[4:].strip())
                except ValueError as e:return info.set(str(e))
            if not messagebox.askokcancel('Review form capture',command+'\nCapture this window locally for OCR at each step? Avoid sensitive data. Focus it within five seconds. Each action needs approval.',default='cancel'):return
            run=vision.VerifiedFormRun(steps)
            def completed(source):
                summary=f'Verified {len(steps)} form steps.'
                info.set(summary)
                if mode=='use':
                    try:
                        saved=json.loads(forms_path.read_text()) if forms_path.exists() else {}
                        if saved.get(name)!=model:return
                        guess=run.predict(predictor,source.process.exe(),name,saved)
                        if not guess:return
                        nxt=guess['name']
                        root.deiconify();root.lift()
                        prompt=f"{nxt} followed {name} in {guess['count']} of {guess['total']} recorded transitions in this app.\nYes opens input prompts. No mutes this pair. Cancel skips once. Each action still requires approval."
                        answer=messagebox.askyesnocancel('Possible next form',prompt,default='cancel')
                        if answer is False:predictor.mute(guess)
                        if answer is True:root.after_idle(lambda:request((nxt,saved[nxt])))
                    except Exception as e:info.set(summary+' Prediction unavailable. '+str(e))
                    return
                if mode!='form' or len(steps)<2:return
                try:
                    if not history.enabled():return
                    saved=json.loads(forms_path.read_text()) if forms_path.exists() else {}
                    candidate=run.suggest(history,source.process.exe(),saved)
                    if not candidate:return
                    root.deiconify();root.lift()
                    lines=[candidate['app']]
                    for s in candidate['steps']:
                        lines.append(s['role']+' '+s['label']+(' → '+s['expect'] if 'expect' in s else ' (ask each time)'))
                    lines.append('Save this repeated workflow locally in plain text? Yes names it. No dismisses this pattern. Cancel asks again on a later run.')
                    accept=messagebox.askyesnocancel('Repeated form workflow','\n'.join(lines),default='cancel')
                    if accept is None:return
                    if not accept:
                        history.mute(candidate);info.set(summary+' Suggestion dismissed.');return
                    new_name=simpledialog.askstring('Save suggested form','Choose a new form name')
                    if not new_name:return
                    new_name=new_name.strip().casefold()
                    if not safe_label(new_name) or new_name in saved:raise ValueError('Use a new, short name.')
                    if (json.loads(forms_path.read_text()) if forms_path.exists() else {})!=saved:raise ValueError('Saved forms changed.')
                    save(forms_path,{**saved,new_name:candidate})
                    info.set(summary+' Saved. Replay with use form '+new_name+'.')
                except Exception as e:info.set(summary+' Discovery unavailable. '+str(e))
            def preview(source,index):
                from PIL import Image,ImageTk,ImageDraw
                step=steps[index]
                if mode=='use' and source.process.exe()!=model['app']:raise Stop('Wrong form application.')
                item=vision.FormReview(source,step)
                f=item.frame
                image=Image.frombytes('RGB',(f.width,f.height),f.rgb)
                x,y,r,b=item.target[1]
                ImageDraw.Draw(image).rectangle((x-2,y-2,r+2,b+2),outline='#1262df',width=2)
                crop=image.crop((max(0,min(item.anchor[0],x)-26),max(0,y-28),min(f.width,r+26),min(f.height,b+28)))
                crop.thumbnail((740,240))
                root.deiconify();root.lift()
                dialog=tk.Toplevel(root);dialog.title('Review form action');dialog.transient(root)
                photo=ImageTk.PhotoImage(crop)
                label=f'{index+1} of {len(steps)} • {source.title} • {source.process.name()}'
                ttk.Label(dialog,text=label,wraplength=550).pack(padx=16,pady=10)
                ttk.Label(dialog,image=photo).pack()
                action=(f'Press {step.label} and look for {step.value}' if step.role=='press'
                        else f'Set {step.label} to {step.value}')
                ttk.Label(dialog,text=action+'\nCheck the blue outline. This may trigger immediate changes.\nReturn to this window in five seconds. Earlier actions remain.',wraplength=530).pack(pady=8)
                accepted=[]
                def accept():
                    accepted.append(True);dialog.destroy()
                ttk.Button(dialog,text='Recheck and apply this step',command=accept).pack()
                ttk.Button(dialog,text='Stop workflow',command=dialog.destroy).pack(pady=8)
                dialog.bind('<Escape>',lambda e:dialog.destroy())
                dialog.grab_set();root.wait_window(dialog)
                if not accepted:return info.set('Stopped. Earlier actions remain.')
                def apply_step(_):
                    verdict=run.apply(item,approved=True)
                    info.set(verdict)
                    if index+1<len(steps):preview(source,index+1)
                    else:completed(source)
                root.after_idle(lambda:later(apply_step,False))
            later(lambda _:preview(vision.WindowsForm(),0),False)
            return
        strategy_path=path.with_name('task-strategies.sqlite3')
        world_path=path.with_name('task-transitions.sqlite3')
        if parts and parts[0].lower() in ('strategy','world'):
            predictive=parts[0].lower()=='world'
            sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
            try:
                from strategy import Strategy
                mode=command.strip().split(maxsplit=1)[1].lower() if len(parts)>1 else ''
                if predictive:
                    from world import World
                    history=World(world_path)
                else:history=Strategy(strategy_path)
                if mode:
                    prompts={'on':'Learn action order from completed groups and timeouts? Store hashed contexts and scores locally and reuse order across apps. Each step still needs approval.',
                             'off':'Pause strategy learning and ignore saved scores?', 'reset':'Clear strategy scores and pause learning?'}
                    if predictive:
                        prompts={'on':'Read requested slider, dropdown and switch values around task steps? Save hashed control pairs and change rates locally to predict side effects. Each action requires approval.',
                                 'off':'Pause transition learning and predictions?', 'reset':'Clear transition estimates and disable predictions?'}
                    if mode not in prompts:return info.set('Choose on, off or reset.')
                    if not messagebox.askokcancel('Task strategy',prompts[mode],default='cancel'):return
                    history.configure(mode)
                info.set(('World model ' if predictive else 'Strategy learning ')+('on' if history.enabled else 'off'))
            except Exception as e:info.set(str(e))
            finally:sys.path.pop(0)
            return
        planner_path=path.with_name('learned-tasks.json')
        if command.strip().casefold()=='recall reset':
            if messagebox.askyesno('Reset learned tasks','Clear all learned task names and step templates?',default='no'):
                save(planner_path,[])
                info.set('Learned task history cleared.')
            return
        if parts and parts[0].lower() in ('task','practice','recall','compose'):
            mode=parts[0].lower()
            if sys.platform!='win32':return info.set('Live form tasks require Windows.')
            request_text=command.strip()[len(parts[0]):].strip()
            def start_task(_):
                sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
                try:
                    import vision,task_plan,strategy,world
                    source=task_plan.WindowsPanel(vision.WindowsPixels(),WinBoxes())
                    plan_text=request_text
                    if mode!='task':import learned_tasks
                    if mode=='compose':
                        plan_text,origins=learned_tasks.compose(learned_tasks.load(planner_path),source.app,request_text)
                    if mode=='recall':
                        import re
                        fields=re.split(' +with +',request_text,flags=re.I)
                        if len(fields)!=2:raise Stop('Use recall team meeting with French and 42.')
                        steps=learned_tasks.predict(learned_tasks.load(planner_path),source.app,fields[0])
                        plan_text=learned_tasks.expand(steps,re.split(' +and +',fields[1],flags=re.I))
                    job=task_plan.Task(source,plan_text,load_meanings(meaning_path),timing,strategy.Strategy(strategy_path),world.World(world_path))
                    # Load optional vision dependencies before leaving the import scope.
                    import widget_model
                finally:sys.path.pop(0)
                def advance(status):
                    if not job.pending:
                        info.set(f'Completed {len(job.done)} reviewed steps. '+status+' '+job.strategy.warning)
                        if mode=='practice':
                            root.deiconify();root.lift()
                            cue=simpledialog.askstring('Learn completed task','Give this task a short name, such as prepare team meeting. Cancel to skip.')
                            def approve(row):
                                summary='\n'.join(op+' '+name for _,op,name in row['steps'])
                                return messagebox.askokcancel('Save learned task',cue+'\n'+summary+'\nSave this name and these steps locally in plain text? Supply new values in this order when recalling.',default='cancel')
                            try:
                                if cue and learned_tasks.remember(planner_path,job,cue,approve):info.set('Learned '+cue)
                            except Exception as exc:info.set('Task completed. Learning skipped. '+str(exc))
                        return
                    step=job.prepare()
                    root.deiconify();root.lift()
                    prompt=f"{source.app}\n{source.title}\n{request_text}\n{status}\nStep {len(job.done)+1}: {step}\nApprove this step only? Return to the target within five seconds. Earlier changes remain if stopped."
                    if not messagebox.askokcancel('Review task step',prompt,default='cancel'):
                        return info.set('Stopped. Earlier changes may remain.')
                    root.after_idle(lambda:later(lambda _:advance(job.apply(True)),False))
                if mode=='compose':
                    details='Composed plan\n'+plan_text+'\n'+'\n'.join(label+' from '+cue for label,cue in origins)
                    advance(details)
                else:advance('Predicted task: '+plan_text if mode=='recall' else 'Review each action separately.')
            if messagebox.askokcancel('Inspect task','Inspect the foreground window and accessible controls? Use non-sensitive data and focus the target within five seconds.',default='cancel'):
                later(start_task,False)
            return
        if parts and parts[0].lower()=='verified':
            if sys.platform!='win32':return info.set('Live verified actions require Windows.')
            if len(parts)==3 and parts[1].lower() in ('press','edit','adjust','select'):
                task=command.strip().split(None,1)[1]
                def preview_action(_):
                    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
                    try:
                        import vision,action_loop
                        source=action_loop.WindowsActions(vision.WindowsPixels(),WinBoxes())
                        review=action_loop.Review(source,task,load_meanings(meaning_path),timing)
                    finally:sys.path.pop(0)
                    root.deiconify();root.lift()
                    _,target,effect,*_=review.before
                    prompt=f"{source.app}\n{source.title}\nRequested {task}\nTarget {target['name']}\nExpected {effect['name']} = {review.value}\nAllow at most one action? Changes may be irreversible. Return to the target within five seconds."
                    if messagebox.askokcancel('Review action',prompt,default='cancel'):
                        root.after_idle(lambda:later(lambda _:info.set(review.apply(True)),False))
                if messagebox.askokcancel('Local inspection','Inspect the foreground image and accessible controls? Only use non-sensitive test data. Switch to the target in five seconds.',default='cancel'):
                    later(preview_action,False)
                return
            if len(parts)!=3 or parts[1].lower() not in ('on','off'):return info.set('Use verified on Notifications.')
            def inspect_switch(_):
                sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
                try:
                    import vision,switch_loop
                    source=switch_loop.WindowsSwitch(vision.WindowsPixels(),WinBoxes())
                    review=switch_loop.Review(source,parts[2],parts[1].lower()=='on',load_meanings(meaning_path),timing)
                finally:sys.path.pop(0)
                root.deiconify();root.lift()
                target=review.target
                prompt=f"{source.app}\n{source.title}\nRequested {parts[2]}\nFound {target['name']} • {target['state']} → {review.wanted}\nAllow at most one switch action? Changes may be immediate. Return to this window within five seconds."
                if not messagebox.askokcancel('Review verified switch',prompt,default='cancel'):return
                root.after_idle(lambda:later(lambda _:info.set(review.apply(approved=True)),False))
            if messagebox.askokcancel('Inspect switch','Read the foreground window image and accessibility labels locally? Switch to a non-sensitive settings panel within five seconds.',default='cancel'):
                later(inspect_switch,False)
            return
        if parts and parts[0].lower()=='propose':
            if sys.platform!='win32':return info.set('Live proposals require Windows. Use the paired screenshot command elsewhere.')
            task=command.strip()[len(parts[0]):].strip()
            def inspect_proposal(_):
                sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
                try:
                    import fusion,vision
                    fusion.parse(task)
                    source=vision.WindowsPixels()
                    result=fusion.live(source,Windows(),task,load_meanings(meaning_path))
                finally:sys.path.pop(0)
                info.set(f"Read only • {source.title} • {result['proposed']} {result['label']} • {result['role']} • {result['label_match']} • No input sent.")
            if messagebox.askokcancel('Inspect control','Read the foreground window image and accessibility labels locally? Switch to a non-sensitive settings panel within five seconds. No input will be sent.',default='cancel'):
                later(inspect_proposal,False)
            return
        if parts and parts[0].lower()=='pixel':
            if sys.platform!='win32':return info.set('Live pixel mode currently requires Windows.')
            if len(parts)!=3 or parts[1].lower() not in ('on','off'):return info.set('Use pixel on Underline.')
            if not messagebox.askokcancel('Review local capture','Capture the focused window locally for OCR? Use a non-sensitive window. Switch to it within five seconds.',default='cancel'):return
            def inspect_pixels(_):
                sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
                try:import vision
                finally:sys.path.pop(0)
                from PIL import Image,ImageTk,ImageDraw
                source=vision.WindowsPixels()
                item=vision.PixelReview(source,parts[2],parts[1].lower()=='on')
                f=item.frame;x,y=item.point;d=item.size//2+3
                image=Image.frombytes('RGB',(f.width,f.height),f.rgb)
                ImageDraw.Draw(image).rectangle((x-d,y-d,x+d,y+d),outline='#1262df',width=2)
                crop=image.crop((max(0,x-54),max(0,y-42),min(f.width,x+440),min(f.height,y+42)))
                root.deiconify();root.lift()
                dialog=tk.Toplevel(root);dialog.title('Review live checkbox');dialog.transient(root)
                photo=ImageTk.PhotoImage(crop)
                ttk.Label(dialog,text=source.title+'\n'+source.process.name(),wraplength=480).pack(padx=16,pady=8)
                ttk.Label(dialog,image=photo).pack()
                ttk.Label(dialog,text=item.label+' • '+item.state+' → '+item.desired+'\nBoth visual checks agree. Check the blue outline and switch back within five seconds.\nA click may trigger immediate changes.',wraplength=480).pack(pady=8)
                accepted=[]
                def accept():
                    accepted.append(True);dialog.destroy()
                ttk.Button(dialog,text='Recheck and apply once',command=accept).pack()
                ttk.Button(dialog,text='Cancel',command=dialog.destroy).pack(pady=8)
                dialog.bind('<Escape>',lambda e:dialog.destroy())
                dialog.grab_set();root.wait_window(dialog)
                if not accepted:return info.set('Cancelled. No click sent.')
                def apply_pixels(_):
                    try:info.set(item.apply(approved=True))
                    except Exception as e:info.set('Stopped. Check actual state before retrying. '+str(e))
                root.after_idle(lambda:later(apply_pixels,False))
            later(inspect_pixels,False)
            return
        if parts and parts[0].lower().strip(',') in ('please','can','could','would','show','hide','turn','switch','enable','disable','check','uncheck','set'):
            try:command='discover '+english_settings(command)
            except Stop as e:return info.set(str(e))
            parts=command.split(None,2)
        if parts and parts[0].lower() in ('plan','discover','transfer'):
            task=command.strip()[len(parts[0]):].strip()
            source=None
            try:
                if parts[0].lower()=='transfer':source=transfer_source(profiles,task)
                else:parse_goals(task,allow_one=True)
            except Stop as e:return info.set(str(e))
            if sequence:return info.set('Save or clear the pending sequence first.')
            def propose(reader):
                w=reader.focus()
                token=reader.window_token(w)
                if not safe_label(token[0]) or not token[1]:raise Stop('Choose a titled window.')
                pinned=PinnedReader(reader,w,token)
                if parts[0].lower()=='discover' or source:
                    app=pinned.identity(w)
                    if source and source[0].casefold()==app.casefold():raise Stop('Choose a different application for transfer.')
                    approved=[g for g,_ in scan(pinned,w)]
                    root.deiconify();root.lift()
                    prompt=token[0]+'\n'+app+'\n'+task+'\nSearch up to six tabs and sixteen tree rows, including hidden sections? Navigation can trigger app actions. Return to the window in five seconds.'
                    if source:prompt='Transfer from '+source[0]+' / '+source[1]+(' ON' if source[2] else ' OFF')+'\n'+prompt
                    if not messagebox.askokcancel('Review discovery',prompt,default='cancel'):return
                    def discover(_):
                        plan=transfer_plan(pinned,w,app,approved,source,meanings=load_meanings(meaning_path)) if source else discover_plan(pinned,w,app,approved,task,routes)
                        review(pinned,w,token,plan)
                    root.after_idle(lambda:later(discover))
                else:review(pinned,w,token,compose_plan(pinned,w,profiles,task,routes))
            def review(pinned,w,token,plan):
                steps=stages(plan['profile'])
                lines=[token[0],plan['profile']['app'],('Discovered: ' if 'observed' in plan else 'Routines: ')+', '.join(plan['names'])]
                if 'transfer' in plan:lines.append(plan['transfer'])
                if plan.get('personal'):lines.append('Based on a personal correction. Check both labels before applying.')
                elif plan.get('semantic'):lines.append('Model suggestion. Check that these labels mean the same thing before applying.')
                lines.extend(f'{i}. '+', '.join(describe(g) for g in part['goals']) for i,part in enumerate(steps,1))
                lines.append('Apply in this order? Return to the same window in five seconds. Completed steps remain if stopped.')
                root.deiconify();root.lift()
                if not messagebox.askokcancel('Review combined plan','\n'.join(lines),default='cancel'):
                    info.set('Plan cancelled. No checkbox changes applied.');return
                def approved(_):
                    log=[]
                    candidates=run_plan(pinned,w,plan,log.append)
                    sequence[:]=steps
                    info.set(' • '.join(log)+'. Use Save sequence to reuse the plan.')
                    def offer():
                        def approve(summary):
                            return messagebox.askokcancel('Save verified routines?',summary+'\n\nSave these separate routines locally? App identity, control labels, IDs and states are stored in plain text. Future runs still require review.',default='cancel')
                        try:names=acquire_skills(path,profiles,candidates,approve)
                        except Exception as e:return info.set('Plan completed. Routines not saved. '+str(e))
                        if names:
                            picker['values']=list(profiles)
                            picker.set(names[0])
                            sequence.clear()
                            info.set('Saved separate routines: '+', '.join(names))
                    if candidates:root.after_idle(offer)
                root.after_idle(lambda:later(approved))
            later(propose)
            return
        if parts and parts[0].lower()=='suggest':
            if len(parts)!=3:return info.set('Use suggest on Show totals.')
            action,label=parts[1].lower(),parts[2]
            def recommend(reader):
                w=reader.focus()
                title,ref=token=reader.window_token(w)
                if not safe_label(title) or not ref:raise Stop('Need a titled window.')
                pinned=PinnedReader(reader,w,token)
                ranked=routes.rank(pinned,w,profiles,action,label)
                root.deiconify();root.lift()
                for selection in ranked:
                    _,_,name,_,wins,losses=selection
                    profile=profiles[name]
                    text=title+'\n'+profile['app']+'\n'+name+f' • {wins} successes, {losses} stops\n'
                    text+=' → '.join(describe(s['goals'][0]) for s in stages(profile))
                    text+='\nYes runs this route. Switch back in five seconds. No shows the next match. Earlier changes remain if stopped.'
                    response=messagebox.askyesnocancel('Review suggested route',text,default='cancel')
                    if response is None:return
                    if not response:continue
                    def approved(_):
                        log=[]
                        try:routes.execute(pinned,w,profiles,action,label,selection,log.append)
                        except MissingTarget as error:
                            missing=error
                            info.set(' • '.join(log+[str(error)])+'. Earlier navigation remains.')
                            if sequence:
                                info.set(info.get()+' Save or clear your draft before requesting recovery.')
                                return
                            root.deiconify();root.lift()
                            prompt=title+'\n'+str(error)+'\nSearch up to six tabs and sixteen expandable rows here? Switching views may trigger app actions. Return to this window within five seconds.'
                            if not messagebox.askokcancel('Search for moved setting?',prompt,default='cancel'):return
                            def search_again(_):
                                repair=plan_recovery(pinned,w,missing)
                                steps=' → '.join(describe(s['goals'][0]) for s in stages(repair))
                                root.deiconify();root.lift()
                                prompt=title+'\n'+missing.app+'\n'+steps+'\nApply this new route once? Switch back in five seconds. Completed steps will remain.'
                                if not messagebox.askokcancel('Review replacement route',prompt,default='cancel'):
                                    info.set('Recovery cancelled. Earlier navigation may remain.');return
                                def finish(_):
                                    trace=[]
                                    apply_recovery(pinned,w,missing,repair,trace.append)
                                    sequence[:]=stages(repair)
                                    info.set(' • '.join(trace)+'. Use Save sequence to keep this route under a new name.')
                                root.after_idle(lambda:later(finish))
                            root.after_idle(lambda:later(search_again))
                            return
                        info.set(' • '.join(log))
                    root.after_idle(lambda:later(approved))
                    return
                info.set('No more matches. Nothing applied.')
            later(recommend)
            return
        if parts and parts[0].lower()=='navigate':
            if sequence:return info.set('Save or clear the pending sequence first.')
            if len(parts)!=3 or parts[1].lower() not in ('on','off','select') or not safe_label(parts[2]):
                return info.set('Use navigate on Show totals or navigate select Portrait.')
            def preview(reader):
                w=reader.focus()
                identity=reader.identity(w)
                if not safe_label(identity):raise Stop('Unknown app.')
                approved=[g for g,_ in scan(reader,w)]
                names=[g['name'] for g in approved if kind(g) in ('tab','branch')]
                root.deiconify();root.lift()
                prompt=identity+'\n'+', '.join(names[:12])+'\nExplore up to 6 tabs and 16 expandable rows including newly revealed ones? Navigation can trigger app actions. Return to the same window within 5 seconds.'
                if not messagebox.askokcancel('Review navigation',prompt,default='cancel'):return
                def discover(_):
                    result=navigate(reader,w,identity,approved,parts[2],parts[1].lower())
                    sequence[:]=result['stages']
                    listing.delete(0,'end');scanned.clear()
                    route=' → '.join(describe(x['goals'][0]) for x in sequence)
                    info.set(route+'. Use Save sequence to keep this route.')
                    root.deiconify();root.lift()
                    if messagebox.askokcancel('Apply discovered route?',identity+'\n'+route+'\nSwitch back within five seconds. Earlier changes remain if interrupted.',default='cancel'):
                        def apply_route(_):
                            if not reader.current(w):raise Stop('Original window lost.')
                            log=[]
                            execute_sequence(reader,result,log.append,window=w)
                            info.set(' • '.join(log)+' • Save sequence to reuse.')
                        root.after_idle(lambda:later(apply_route))
                root.after_idle(lambda:later(discover))
            later(preview)
            return
        if parts and parts[0].lower()=='find':
            if len(parts)!=3 or parts[1].lower() not in ('on','off') or not safe_label(parts[2]):
                return info.set('Use find on Show totals with an exact checkbox label.')
            def plan(reader):
                w=reader.focus()
                identity,tabs,_=tab_state(reader,w)
                root.deiconify();root.lift()
                text=identity+'\n'+' → '.join(t['name'] for t in tabs)
                if not messagebox.askokcancel('Review tab search',text+'\nVisit these tabs to find '+parts[2]+'? Switching tabs can trigger app actions. Return to the same window in five seconds. No checkbox will be changed.',default='cancel'):return
                def discover(_):
                    result=search_tabs(reader,w,(identity,tabs),parts[2],parts[1].lower()=='on')
                    sequence[:]=result['stages']
                    listing.delete(0,'end');scanned.clear()
                    info.set('Found a route. '+ ' → '.join(describe(x['goals'][0]) for x in sequence)+'. Use Save sequence, then Review & run.')
                root.after_idle(lambda:later(discover))
            if sequence:return info.set('Save or clear the pending sequence before searching.')
            later(plan)
        else:later(lambda reader:stage(interpret(observe_settings(reader),command)))
    demo=ttk.Frame(body);demo.pack(pady=5)
    for title,fn in [('Capture before',begin),('Capture after',end),('Describe goals',request)]:
        ttk.Button(demo,text=title,command=fn).pack(side='left',padx=3)
    def remember():
        goals=[scanned[i] for i in listing.curselection()]
        if not goals:return info.set('Select the settings to change first.')
        name=simpledialog.askstring('Routine','Name this routine')
        if not name:return
        name=name.strip()
        if not safe_label(name) or name in profiles:return info.set('Use a new, short name.')
        profile=dict(app=app,goals=goals)
        try:validate(profile);save(path,{**profiles,name:profile})
        except Exception as e:return info.set(str(e))
        profiles[name]=profile;picker['values']=list(profiles);picker.set(name);info.set('Saved. No changes applied.')
    sequence=[]
    def add_stage():
        item=profiles.get(picker.get())
        if not item:return info.set('Select a saved routine first.')
        try:
            candidate=sequence+stages(item)
            stages(dict(app=candidate[0]['app'],stages=candidate))
        except Stop as e:return info.set(str(e))
        sequence[:]=candidate
        info.set('Pending stages: '+' → '.join(', '.join(describe(g) for g in part['goals']) for part in sequence))
    def clear_sequence():
        sequence.clear();info.set('Sequence draft cleared.')
    def store_sequence():
        if not sequence:return info.set('Add a saved routine to the sequence first.')
        name=simpledialog.askstring('Save sequence','New sequence name')
        if not name:return
        name=name.strip()
        if not safe_label(name) or name in profiles:return info.set('Choose a new name.')
        profile=dict(app=sequence[0]['app'],stages=list(sequence))
        try:stages(profile);save(path,{**profiles,name:profile})
        except Exception as e:return info.set(str(e))
        profiles[name]=profile;picker['values']=list(profiles);picker.set(name)
        sequence.clear();info.set('Saved a snapshot of the stages. Review before running.')
    bar=ttk.Frame(body);bar.pack(pady=4)
    for title,fn in [('Append selected routine',add_stage),('Save sequence',store_sequence),('Clear sequence',clear_sequence)]:
        ttk.Button(bar,text=title,command=fn).pack(side='left',padx=3)
    def run():
        profile=profiles.get(picker.get())
        if not profile:return info.set('Choose a routine.')
        try:parts=stages(profile)
        except Exception as e:return info.set(str(e))
        preview=profile['app']+'\n\n'+'\n'.join(f"{i}. "+describe(g) for i,part in enumerate(parts,1) for g in part["goals"])
        if not messagebox.askokcancel('Review and run',preview+'\n\nSwitch to that window within 5 seconds. Earlier changes remain if stopped.',default="cancel"):return
        def apply(reader):
            log=[];execute_sequence(reader,profile,log.append);info.set(' • '.join(log))
        later(apply)
    def remove():
        key=picker.get()
        if key in profiles and messagebox.askyesno('Delete','Delete '+key+'?'):
            new={k:v for k,v in profiles.items() if k!=key};save(path,new);del profiles[key];picker['values']=list(profiles);picker.set('')
    row=ttk.Frame(body);row.pack(pady=10)
    for title,fn in [('Scan window',teach),('Save selected',remember),('Review & run',run),('Delete',remove)]:
        ttk.Button(row,text=title,command=fn).pack(side='left',padx=3)
    queue=[]
    def pin():
        profile=profiles.get(picker.get())
        if not profile:return info.set('Select a saved routine to pin.')
        if len(queue)>=4:return info.set('Queue full. Run or clear it first.')
        if not messagebox.askokcancel('Pin live window','Switch to the target within five seconds. Finch will hold its title and reference in memory until cleared.'):return
        def capture(reader):
            item=pin_window(reader,profile)
            if queue:queue_preview(queue+[item])
            queue.append(item)
            info.set('Pinned: '+' → '.join(r.token[0] for r,_ in queue))
        later(capture)
    def clear_queue():
        queue.clear();info.set('Window queue cleared.')
    def review_queue():
        try:preview=queue_preview(queue)
        except Exception as e:return info.set(str(e))
        if not messagebox.askokcancel('Review all windows',preview+'\n\nSwitch to the first window within five seconds. Finch will request focus for the others in order. Earlier changes remain if interrupted.',default='cancel'):return
        pending=queue.copy()
        queue.clear()
        def run_pending(_):
            log=[]
            try:verified=run_queue(pending,log.append,policy=plans)
            except Exception as e:raise Stop(' • '.join(log+[str(e)])) from e
            info.set(' • '.join(log))
            def rate():
                for i in verified:
                    if not plans.enabled:break
                    reader,profile=pending[i-1]
                    prompt=f'Window {i} • {reader.token[0]}\n'+', '.join(describe(g) for part in stages(profile) for g in part['goals'])
                    answer=messagebox.askyesnocancel('Plan feedback',prompt+'\nWas this the intended result? Yes rewards this route. No lowers its score. Cancel skips this rating. Feedback will not undo changes.',default='cancel')
                    plans.feedback(profile,answer)
                    if plans.warning:info.set(plans.warning)
            if plans.enabled and verified:root.after_idle(rate)
        later(run_pending)
    windows=ttk.Frame(body);windows.pack(pady=4)
    for title,fn in [('Pin window',pin),('Review window queue',review_queue),('Clear queue',clear_queue)]:
        ttk.Button(windows,text=title,command=fn).pack(side='left',padx=3)
    library=path.with_name('window-workflows.json')
    workflows=json.loads(library.read_text()) if library.exists() else {}
    def save_workflow():
        try:
            items=template(queue)
            preview=queue_preview(queue)
        except Exception as e:return info.set(str(e))
        if not messagebox.askokcancel('Save workflow',preview+'\nStore titles, application identifiers and goals locally in plain text?',default='cancel'):return
        name=simpledialog.askstring('Save workflow','New workflow name')
        if not name:return
        name=name.strip()
        if not safe_label(name) or name.casefold() in {k.casefold() for k in workflows}:return info.set('Choose a unique name.')
        try:save(library,{**workflows,name:items})
        except Exception as e:return info.set(str(e))
        workflows[name]=items
        choice['values']=list(workflows);choice.set(name)
        info.set('Saved. Clear the live queue before loading a workflow.')
    def load_workflow(name=None):
        if queue:return info.set('Clear the live queue before loading.')
        key=name or choice.get()
        match=[k for k in workflows if k.casefold()==key.casefold()]
        if len(match)!=1:return info.set('Select a saved workflow.')
        choice.set(match[0])
        try:items=check_template(workflows[match[0]])
        except Exception as e:return info.set(str(e))
        pending=[]
        def prompt():
            if len(pending)==len(items):
                queue[:]=pending
                info.set('Bound all windows. Review the queue before running.')
                return
            item=items[len(pending)]
            text=item['profile']['app']+'\n'+item['title']+'\nSwitch to this window within five seconds for inspection.'
            if not messagebox.askokcancel('Bind window '+str(len(pending)+1),text,default='cancel'):
                info.set('Cancelled. No changes applied.');return
            def bind(reader):
                pending.append(bind_next(items,pending,reader))
                root.after_idle(prompt)
            later(bind)
        prompt()
    def delete_workflow():
        name=choice.get()
        if name in workflows and messagebox.askyesno('Delete workflow','Delete '+name+'?'):
            updated={k:v for k,v in workflows.items() if k!=name}
            try:save(library,updated)
            except Exception as e:return info.set(str(e))
            del workflows[name]
            choice.set('');choice['values']=list(workflows)
            info.set('Workflow deleted. Any live queue is unchanged.')
    tools=ttk.Frame(body);tools.pack(pady=4)
    choice=ttk.Combobox(tools,state='readonly',width=20,values=list(workflows));choice.pack(side='left')
    for title,fn in [('Save workflow',save_workflow),('Load workflow',load_workflow),('Delete workflow',delete_workflow)]:
        ttk.Button(tools,text=title,command=fn).pack(side='left',padx=3)
    learn=ttk.Frame(body);learn.pack(pady=3)
    enabled=tk.BooleanVar(value=timing.enabled)
    summary=tk.StringVar(value=timing.summary())
    def enable():
        if enabled.get() and not messagebox.askokcancel('Learn verification timing','Save local costs and counts by hashed application and control type? Finch may check sooner. No extra activations.',default='cancel'):
            enabled.set(False);return
        timing.enabled=enabled.get()
        timing.persist()
        summary.set(timing.summary());enabled.set(timing.enabled)
    def forget():
        if messagebox.askyesno('Reset timing','Clear timing history and disable learning?'):
            timing.reset();enabled.set(False);summary.set(timing.summary())
    ttk.Checkbutton(learn,text='Learn verification timing',variable=enabled,command=enable).pack(side='left')
    ttk.Label(learn,textvariable=summary).pack(side='left',padx=6)
    ttk.Button(learn,text='Reset timing',command=forget).pack(side='left')
    routebar=ttk.Frame(body);routebar.pack(pady=2)
    route_enabled=tk.BooleanVar(value=routes.enabled)
    def configure_routes(reset=False):
        if reset:
            if not messagebox.askyesno('Reset routes','Forget route scores and pause learning? Saved routines stay available.'):return
            routes.rows.clear();route_enabled.set(False)
        elif route_enabled.get() and not messagebox.askokcancel('Learn route preferences','Store hashed route and navigation context keys with success and stop counts locally? Applies to suggest requests.',default='cancel'):
            route_enabled.set(False);return
        routes.enabled=route_enabled.get()
        routes.store()
        route_enabled.set(routes.enabled)
        info.set(routes.warning or 'Use Describe goals and enter suggest on Show totals.')
    ttk.Checkbutton(routebar,text='Learn route preferences',variable=route_enabled,command=configure_routes).pack(side='left')
    ttk.Button(routebar,text='Reset routes',command=lambda:configure_routes(True)).pack(side='left')
    if initial:root.after(250,request)
    root.mainloop()

if __name__=='__main__':
    main(json.loads(sys.stdin.buffer.read(4096)) if sys.argv[1:]==['--preview'] else None)
