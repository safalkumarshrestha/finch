"""Three isolated, cooperating Qt programs. Focus is simulated by the coordinator."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from contextlib import ExitStack
from Native.controls import PlanPolicy,Stop,interpret_outcome,compile_outcome,compile_chain,bind_chain,run_queue,scan

def child(program):
    from PyQt5.QtWidgets import QApplication,QFontDialog,QDialog,QCheckBox,QVBoxLayout
    from Native.qt_controls import QtControls
    app=QApplication([])
    if program=='editor':
        w=QFontDialog()
        w.setWindowTitle('Report font')
        result=lambda:w.currentFont().underline()
    elif program=='charts':
        w=QDialog()
        w.setWindowTitle('Plot preferences')
        layout=QVBoxLayout(w)
        legend=QCheckBox('Show legend');layout.addWidget(legend)
        grid=QCheckBox('Show grid');layout.addWidget(grid)
        scale=QCheckBox('Show scale bar');layout.addWidget(scale)
        result=legend.isChecked
    elif program=='maps':
        from PyQt5.QtWidgets import QTabWidget,QWidget
        w=QTabWidget()
        w.setWindowTitle('Map preferences')
        w.addTab(QWidget(),'General')
        page=QWidget()
        w.addTab(page,'Layers')
        legend=QCheckBox('Display the color key')
        legend.setObjectName('mapLegend')
        layout=QVBoxLayout(page)
        layout.addWidget(legend)
        ruler=QCheckBox('Display the distance ruler')
        ruler.setObjectName('mapScale')
        layout.addWidget(ruler)
        result=legend.isChecked
    else:raise ValueError(program)
    w.show();w.activateWindow();app.processEvents()
    reader=QtControls(w,program)
    for line in sys.stdin:
        request=json.loads(line)
        rows=scan(reader,w)
        if request is not None:
            matches=[e for g,e in rows if g==request and reader.enabled(e)]
            if len(matches)!=1:raise RuntimeError('Control changed')
            reader.toggle(matches[0])
            rows=scan(reader,w)
        print(json.dumps([reader.identity(w),w.windowTitle(),[g for g,e in rows if reader.enabled(e)],result()]),flush=True)

class Fixture:
    def __init__(self,process,focus):
        self.p=process;self.active=focus
        self.refresh()
    def refresh(self,action=None):
        self.p.stdin.write(json.dumps(action)+'\n');self.p.stdin.flush()
        self.app,self.title,self.rows,self.result=json.loads(self.p.stdout.readline())
    def focus(self):return self
    def activate(self,w):self.active[0]=self
    def current(self,w):return self.active[0] is self and self.p.poll() is None
    def identity(self,w):return self.app
    def window_token(self,w):
        self.refresh()
        return self.title,self.p.pid
    def children(self,w):
        if w is not self:return []
        self.refresh()
        return self.rows
    def role(self,e):return 'window' if e is self else {'tab':'page tab','branch':'tree item'}.get(e['role'],e['role'])
    def key(self,e):return e['id']
    def label(self,e):return e['name']
    def checked(self,e):return e['on']
    def visible(self,e):return True
    def enabled(self,e):return True
    def toggle(self,e):self.refresh(e)
    def profile(self,label):
        return dict(app=self.app,goals=[dict(next(g for g in self.rows if g['name']==label),on=True)])

def evaluate():
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        def spawn(name):
            env=dict(os.environ,QT_QPA_PLATFORM='offscreen',HOME=tmp,XDG_RUNTIME_DIR=tmp,XDG_CONFIG_HOME=tmp)
            proc=stack.enter_context(subprocess.Popen([sys.executable,str(Path(__file__).resolve()),name],
                env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True))
            return Fixture(proc,active)
        active=[None]
        a,b=spawn('editor'),spawn('charts')
        profiles={'Format':a.profile('Underline'),'Plot':b.profile('Show legend')}
        items=compile_chain('routine Format then routine Plot',profiles,{})
        def bind():
            queue=[]
            for reader in (a,b):
                reader.activate(reader)
                queue.append(bind_chain(items,queue,reader))
            a.activate(a)
            return queue
        queue=bind()
        b.toggle(next(g for g in b.rows if g['name']=='Show grid'))
        try:run_queue(queue,lambda _:None)
        except Stop as e:
            if 'Window changed since chain review' not in str(e):raise
        else:raise RuntimeError('Stale window accepted')
        a.refresh();b.refresh()
        if not a.result or b.result:raise RuntimeError('Wrong partial result')
        a.toggle(next(g for g in a.rows if g['name']=='Underline'))
        trace=[]
        run_queue(bind(),trace.append)
        a.refresh();b.refresh()
        if a.p.pid==b.p.pid or not (a.result and b.result):raise RuntimeError('Chain failed')
        a.toggle(next(g for g in a.rows if g['name']=='Underline'))
        b.toggle(next(g for g in b.rows if g['name']=='Show legend'))
        profiles['Unrequested']=b.profile('Show legend')
        profiles['Unrequested']['goals'].append(b.profile('Show grid')['goals'][0])
        command='Enable Underline and show the legend'
        items=compile_outcome(command,profiles,{})
        if [item['skill'] for item in items]!=['routine Format','routine Plot']:raise RuntimeError('Wrong skill selection')
        goal_trace=[]
        run_queue(bind(),goal_trace.append)
        a.refresh();b.refresh()
        if not a.result or not b.result:raise RuntimeError('Goal not achieved')
        a.toggle(next(g for g in a.rows if g['name']=='Underline'))
        b.toggle(next(g for g in b.rows if g['name']=='Show legend'))
        spoken='make Underline active and keep the legend visible'
        parsed,items=interpret_outcome(spoken,profiles,{},{})
        semantic=[]
        policy=PlanPolicy(Path(tmp)/'scores.json')
        policy.configure('on')
        verified=run_queue(bind(),semantic.append,policy=policy)
        a.refresh();b.refresh()
        if not a.result or not b.result:raise RuntimeError('Interpreted goal failed')
        if verified!=[1,2]:raise RuntimeError('Missing verified windows')
        for i in verified:policy.feedback(items[i-1]['profile'],i==1)
        fresh=PlanPolicy(policy.path)
        scores=[fresh.value(item['profile']) for item in items]
        if not scores[0]>0>scores[1]:raise RuntimeError('Feedback lost')
        if run_queue(bind(),lambda _:None,policy=fresh):raise RuntimeError('Rewarded unchanged window')
        from Native.controls import transfer_source,transfer_plan,run_plan
        c=spawn('maps')
        c.activate(c)
        source=transfer_source(profiles,'Plot')
        plan=transfer_plan(c,c,c.app,[g for g,_ in scan(c,c)],source,lambda _:None)
        if not plan['semantic']:raise RuntimeError('Expected a model match')
        if c.result or len(plan['profile']['stages'])!=2:raise RuntimeError('Unexpected discovery state')
        transfer_trace=[]
        learned=run_plan(c,c,plan,transfer_trace.append,lambda _:None)
        c.refresh()
        if not c.result or learned[0]['stages'][-1]['goals'][0]['id']!='mapLegend':
            raise RuntimeError('Failed to adapt to map legend')
        from Native.controls import teach_meaning,load_meanings
        from Native.control_match import detector
        path=Path(tmp)/'labels.json'
        original=transfer_source({'Scale':b.profile('Show scale bar')},'Scale')
        def propose():
            return transfer_plan(c,c,c.app,[g for g,_ in scan(c,c)],original,lambda _:None,meanings=load_meanings(path))
        try:propose()
        except Stop as e:
            if 'Found 0' not in str(e):raise
        else:raise RuntimeError('Matched unknown setting before teaching')
        teach_meaning(path,'Scale bar equals Distance ruler',lambda _:True)
        detector.cache_clear()
        adapted=propose()
        if not adapted['personal']:raise RuntimeError('Personal correction missing')
        adapted_trace=[]
        run_plan(c,c,adapted,adapted_trace.append,lambda _:None)
        c.refresh()
        if not c.result or not any(g['id']=='mapScale' and g['on'] for g in c.rows):
            raise RuntimeError('Personalized transfer failed')
        return dict(verified=7,adapted_transfer=adapted['transfer'],adapted_trace=adapted_trace,semantic=plan['semantic'],transfer=plan['transfer'],transfer_trace=transfer_trace,simulated_feedback_scores=scores,spoken=spoken,interpreted=parsed,semantic_trace=semantic,command=command,goal_trace=goal_trace,applications=[a.app,b.app,c.app],focus='simulated',stale_target='stopped before second action',trace=trace)

if __name__=='__main__':
    if len(sys.argv)>1:child(sys.argv[1])
    else:print(json.dumps(evaluate(),indent=2))
