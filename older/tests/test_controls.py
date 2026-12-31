from Native.controls import replay,Stop,validate
from unittest import TestCase
class View:
    def __init__(self):
        self.values={'Show grid':False,'Show tips':True}
        self.calls=[];self.focused=True;self.duplicate=False;self.disabled=False
    def current(self,w):return self.focused
    def focus(self):return 'main'
    def identity(self,w):return 'demo'
    def enabled(self,x):return not self.disabled
    def role(self,x):return 'Window' if x=='main' else 'CheckBox'
    def label(self,x):return x
    def visible(self,x):return True
    def key(self,x):return 'id'+x
    def children(self,w):return list(self.values)+(['Show tips'] if self.duplicate else []) if w=='main' else []
    def checked(self,x):return self.values[x]
    def toggle(self,x):self.calls.append(x);self.values[x]=not self.values[x]
class Controls(TestCase):
    def setUp(self):
        self.v=View()
        self.p=dict(app='demo',goals=[dict(name=k,id='id'+k,on=not v) for k,v in self.v.values.items()])
    def play(self):return replay(self.v,self.p,lambda _:None,lambda _:None)
    def test_replay(self):
        self.assertTrue(self.play());self.assertTrue(self.play())
        self.assertEqual(self.v.calls,['Show grid','Show tips'])
    def test_ambiguous(self):
        self.v.duplicate=True
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)
    def test_wrong_app(self):
        self.p['app']='other'
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)
    def test_disabled(self):
        self.v.disabled=True
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)
    def test_partial(self):
        def leave(x):
            self.v.calls.append(x);self.v.focused=False
        self.v.toggle=leave
        with self.assertRaises(Stop):self.play()
        self.assertEqual(self.v.calls,['Show grid'])
    def test_miss(self):
        self.v.toggle=self.v.calls.append
        with self.assertRaises(Stop):self.play()
        self.assertEqual(self.v.calls,['Show grid'])
    def test_invalid(self):
        self.p['goals'][0]['on']='yes'
        with self.assertRaises(Stop):validate(self.p)

class Sequences(TestCase):
    def setUp(self):
        from Native.controls import interpret,observe_settings
        self.v=View()
        self.profile=dict(app="demo",stages=[interpret(observe_settings(self.v),s) for s in ["on grid","off tips"]])
    def play(self,wait=lambda _:None):
        from Native.controls import execute_sequence
        execute_sequence(self.v,self.profile,lambda _:None,wait)
    def test_preflight(self):
        self.profile["stages"][1]["app"]="other"
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)
    def test_role_change(self):
        self.v.role=lambda e:"RadioButton" if e=="Show grid" else View.role(self.v,e)
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)
    def test_focus_loss(self):
        def interrupt(delay):
            if delay==.25:self.v.focused=False
        with self.assertRaises(Stop):self.play(interrupt)
        self.assertEqual(self.v.calls,["Show grid"])
    def test_radio(self):
        from Native.controls import interpret,observe_settings
        self.v.role=lambda e:"RadioButton" if e=="Show grid" else View.role(self.v,e)
        self.assertEqual(interpret(observe_settings(self.v),"select grid")["goals"][0]["role"],"radio")
        with self.assertRaises(Stop):interpret(observe_settings(self.v),"off grid")
    def test_nested(self):
        self.profile["stages"][1]["stages"]=[]
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.v.calls)

class TabView(View):
    def __init__(self):
        super().__init__()
        self.values={'Home':True,'Data':False,'Layout':False,'Show totals':False}
        self.pages={'Data'}
    def children(self,w):
        if w!='main':return []
        return ['Home','Data','Layout']+(['Show totals'] if any(self.values[p] for p in self.pages) else [])
    def role(self,x):return super().role(x) if x in ('main','Show totals') else 'page tab'
    def toggle(self,x):
        if x=='Show totals':return super().toggle(x)
        self.calls.append(x)
        for t in ('Home','Data','Layout'):self.values[t]=t==x

class SearchTests(TestCase):
    def setUp(self):
        from Native.controls import tab_state
        self.v=TabView()
        self.snapshot=tab_state(self.v,'main')[:2]
    def search(self,label='Show totals'):
        from Native.controls import search_tabs
        return search_tabs(self.v,'main',self.snapshot,label,True,lambda _:None)
    def test_route(self):
        route=self.search('show totals')
        self.assertEqual(route['stages'][0]['goals'][0]['name'],'Data')
        self.assertEqual(self.v.calls,['Data','Layout','Home'])
        self.assertFalse(self.v.values['Show totals'])
    def test_ambiguous(self):
        self.v.pages.add('Layout')
        with self.assertRaises(Stop):self.search()
        self.assertTrue(self.v.values['Home'])
        self.assertNotIn('Show totals',self.v.calls)
    def test_exact(self):
        with self.assertRaises(Stop):self.search('totals')
        self.assertTrue(self.v.values['Home'])
    def test_stale(self):
        self.v.toggle('Layout')
        with self.assertRaises(Stop):self.search()
        self.assertEqual(self.v.calls,['Layout'])
    def test_interrupt(self):
        activate=self.v.toggle
        def interrupt(x):
            activate(x)
            self.v.focused=False
        self.v.toggle=interrupt
        with self.assertRaises(Stop):self.search()
        self.assertEqual(self.v.calls,['Data'])

class NavigationTests(TestCase):
    def setUp(self):
        from Native.controls import scan
        self.v=TabView()
        self.v.values.update(Display=False,Charts=False)
        def children(w):
            if w!='main':return []
            result=['Home','Data','Layout']
            if self.v.values['Data']:
                result.append('Display')
                if self.v.values['Display']:
                    result.append('Charts')
                    if self.v.values['Charts']:result.append('Show totals')
            return result
        self.v.children=children
        self.v.role=lambda x:'tree item' if x in ('Display','Charts') else TabView.role(self.v,x)
        def toggle(x):
            if x in ('Display','Charts'):View.toggle(self.v,x)
            elif x=='Show totals':View.toggle(self.v,x)
            else:
                self.v.calls.append(x)
                for name in ('Home','Data','Layout'):self.v.values[name]=name==x
        self.v.toggle=toggle
        self.approved=[g for g,_ in scan(self.v,'main')]
    def route(self,limit=16,action='on'):
        from Native.controls import navigate
        return navigate(self.v,'main','demo',self.approved,'Show totals',action,lambda _:None,limit)
    def test_reversible(self):
        from Native.controls import execute_sequence
        result=self.route()
        self.assertTrue(self.v.values['Home'])
        self.assertFalse(any(self.v.values[x] for x in ('Display','Charts','Show totals')))
        execute_sequence(self.v,result,lambda _:None,lambda _:None)
        self.assertTrue(self.v.values['Show totals'])
    def test_budget(self):
        with self.assertRaises(Stop):self.route(1)
        self.assertEqual(self.v.calls,['Data','Display','Display','Home'])
    def test_lost_focus(self):
        toggle=self.v.toggle
        def interrupt(x):
            toggle(x)
            if x=='Charts':self.v.focused=False
        self.v.toggle=interrupt
        with self.assertRaises(Stop):self.route()
        self.assertEqual(self.v.calls,['Data','Display','Charts'])
    def test_ambiguous(self):
        children=self.v.children
        self.v.children=lambda w:children(w)+(['Show totals'] if w=='main' and self.v.values['Layout'] else [])
        with self.assertRaises(Stop):self.route()
        self.assertNotIn('Show totals',self.v.calls)
    def test_stale_approval(self):
        self.v.key=lambda x:'other'
        with self.assertRaises(Stop):self.route()
        self.assertFalse(self.v.calls)
    def test_radio(self):
        role=self.v.role
        self.v.role=lambda x:'radio button' if x=='Show totals' else role(x)
        self.assertEqual(self.route(action='select')['stages'][-1]['goals'][0]['role'],'radio')
        self.assertNotIn('Show totals',self.v.calls)
    def test_wrong_target(self):
        from Native.controls import execute_sequence
        route=self.route()
        key=self.v.key
        self.v.key=lambda x:'new' if x=='Show totals' else key(x)
        with self.assertRaises(Stop):execute_sequence(self.v,route,lambda _:None,lambda _:None)
        self.assertNotIn('Show totals',self.v.calls)

    def test_missing_ancestor(self):
        route=self.route()
        self.v.values.update(Data=True,Home=False,Display=True,Charts=True)
        children=self.v.children
        self.v.children=lambda w:[x for x in children(w) if x!='Display']
        with self.assertRaises(Stop):replay(self.v,route['stages'][-1],lambda _:None,lambda _:None)
        self.assertNotIn('Show totals',self.v.calls)

class QueueTests(TestCase):
    def setUp(self):
        from Native.controls import pin_window
        self.queue=[]
        self.views=[View(),View()]
        self.titles=['Report','Caption']
        self.active=None
        for i,v in enumerate(self.views):
            self.active=i
            v.current=lambda w,i=i:self.active==i
            v.window_token=lambda w,i=i:(self.titles[i],i+1)
            v.activate=lambda w,i=i:setattr(self,'active',i)
            label=list(v.values)[i]
            p=dict(app='demo',goals=[dict(name=label,id=v.key(label),on=not v.values[label])])
            self.queue.append(pin_window(v,p))
            p['goals'].clear()
        self.active=0
    def play(self):
        from Native.controls import run_queue
        run_queue(self.queue,lambda _:None,lambda _:None)
    def test_two(self):
        self.play()
        self.assertEqual([v.calls for v in self.views],[['Show grid'],['Show tips']])
    def test_wrong_first(self):
        self.active=1
        with self.assertRaises(Stop):self.play()
        self.assertFalse(any(v.calls for v in self.views))
    def test_renamed(self):
        self.titles[1]='Other'
        with self.assertRaises(Stop):self.play()
        self.assertEqual(self.active,0)
        self.assertFalse(any(v.calls for v in self.views))
    def test_denied(self):
        self.views[1].activate=lambda w:None
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.views[1].calls)
    def test_replaced(self):
        self.views[1].window_token=lambda w:('Caption',123)
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.views[1].calls)
    def test_focus_stolen(self):
        self.views[1].activate=lambda w:setattr(self,'active',2)
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.views[1].calls)
    def test_renamed_during_switch(self):
        def swap(w):
            self.active=1
            self.titles[1]='Other'
        self.views[1].activate=swap
        with self.assertRaises(Stop):self.play()
        self.assertFalse(self.views[1].calls)

class DemoWorkflowTests(TestCase):
    def setUp(self):
        from Native.controls import start_demo,finish_demo,template
        self.items=[]
        for title,label in [('Report','Show grid'),('Caption','Show tips')]:
            v=self.view(title)
            record=start_demo(v)
            v.toggle(label)
            self.items.append(finish_demo(record))
        self.saved=template(self.items)
    def view(self,title):
        v=View()
        v.window_token=lambda w:(title,123)
        return v
    def test_wrong_title(self):
        from Native.controls import bind_next
        v=self.view('Caption')
        with self.assertRaises(Stop):bind_next(self.saved,[],v)
        self.assertEqual(v.calls,[])
    def test_changed_target(self):
        from Native.controls import start_demo,finish_demo
        v=self.view('Report')
        before=start_demo(v)
        v.toggle('Show grid')
        v.window_token=lambda w:('Report',124)
        with self.assertRaises(Stop):finish_demo(before)
    def test_same_titles(self):
        from Native.controls import check_template
        self.saved[1]['title']='REPORT'
        with self.assertRaises(Stop):check_template(self.saved)
    def test_storage(self):
        self.items[0][1]['goals'].clear()
        self.assertEqual(self.saved[0]['profile']['goals'][0]['name'],'Show grid')
        self.assertEqual(set(self.saved[0]),{'title','profile'})
    def test_changed_control(self):
        from Native.controls import bind_next
        v=self.view('Report')
        v.key=lambda w:'new'
        with self.assertRaises(Stop):bind_next(self.saved,[],v)
    def test_invalid_last(self):
        from Native.controls import bind_next
        self.saved[1]['profile']['goals']=[]
        with self.assertRaises(Stop):bind_next(self.saved,[],self.view('Report'))

class TimingTests(TestCase):
    def setUp(self):
        from Native.controls import TimingPolicy,observe_settings,interpret
        from tempfile import TemporaryDirectory
        from pathlib import Path
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'stats.json'
        self.v=View()
        self.v.timing=self.policy=TimingPolicy(self.path)
        self.p=interpret(observe_settings(self.v),'on grid')
        self.delays=[]
    def run_once(self):
        return replay(self.v,self.p,lambda _:None,self.delays.append)
    def test_opt_in(self):
        self.run_once()
        self.assertEqual(self.delays,[.12])
        self.assertFalse(self.path.exists())
    def test_load(self):
        from Native.controls import TimingPolicy
        self.policy.enabled=True
        for _ in range(4):
            self.v.values['Show grid']=False
            self.run_once()
        self.assertEqual(self.delays[-2:],[.03,.03])
        self.assertNotIn('demo',self.path.read_text())
        self.assertNotIn('grid',self.path.read_text())
        restored=TimingPolicy(self.path)
        self.assertTrue(restored.enabled)
        self.assertEqual(restored.choose('demo','checkbox')[1],1)
        self.assertEqual(restored.choose('demo','radio')[1],0)
        restored.reset()
        self.assertFalse(TimingPolicy(self.path).rows)
    def test_timeout(self):
        self.policy.enabled=True
        self.v.toggle=self.v.calls.append
        with self.assertRaises(Stop):self.run_once()
        self.assertEqual(self.v.calls,['Show grid'])
        self.assertEqual(next(iter(self.policy.rows.values()))[0],[1,2000])
    def test_stale(self):
        self.policy.enabled=True
        self.v.toggle=lambda _:setattr(self.v,'focused',False)
        with self.assertRaises(Stop):self.run_once()
        self.assertFalse(self.policy.rows)
    def test_unchanged(self):
        self.policy.enabled=True
        self.v.values['Show grid']=True
        self.run_once()
        self.assertFalse(self.policy.rows)
    def test_unstable(self):
        self.policy.enabled=True
        def pause(t):
            if t==.03:self.v.values['Show grid']=False
        with self.assertRaises(Stop):replay(self.v,self.p,lambda _:None,pause)
        self.assertFalse(self.policy.rows)
        self.assertEqual(len(self.v.calls),1)
    def test_bounded(self):
        for schedule in self.policy.schedules:
            self.assertEqual(sum(schedule),1200)
            self.assertEqual(len(schedule),10)
    def test_slow(self):
        self.policy.enabled=True
        for _ in range(6):
            self.v.values['Show grid']=False
            self.v.toggle=self.v.calls.append
            delays=[]
            def pause(t):
                delays.append(t)
                if sum(delays)>=.11:self.v.values['Show grid']=True
            replay(self.v,self.p,lambda _:None,pause)
        self.assertEqual(self.policy.choose('demo','checkbox')[1],0)
        self.assertEqual(len(self.v.calls),6)

class RouteTests(TestCase):
    def setUp(self):
        from Native.controls import RoutePolicy,observe_settings,interpret
        from tempfile import TemporaryDirectory
        from pathlib import Path
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'routes.json'
        self.policy=RoutePolicy(self.path);self.policy.enabled=True
        self.v=View()
        self.p=interpret(observe_settings(self.v),'on grid')
        self.profiles={'Grid':self.p}
        self.args=(self.v,'main',self.profiles,'on','Show grid')
    def rank(self):return self.policy.rank(*self.args)
    def play(self,selection):self.policy.execute(*self.args,selection,lambda _:None,lambda _:None)
    def test_credit(self):
        self.play(self.rank()[0])
        self.assertEqual(self.rank()[0][4:],(1,0))
        self.play(self.rank()[0])
        self.assertEqual(self.rank()[0][4:],(1,0))
        self.assertNotIn('grid',self.path.read_text().lower())
    def test_disabled(self):
        self.policy.enabled=False
        self.play(self.rank()[0])
        self.assertFalse(self.path.exists())
    def test_interrupted(self):
        self.v.toggle=lambda x:setattr(self.v,'focused',False)
        with self.assertRaises(Stop):self.play(self.rank()[0])
        self.assertFalse(self.path.exists())
    def test_no_extra_changes(self):
        from Native.controls import interpret,observe_settings
        extra=interpret(observe_settings(self.v),'off tips')
        self.profiles['Extra']=dict(app='demo',stages=[extra,self.p])
        self.assertEqual(len(self.rank()),1)
    def test_mismatch(self):
        self.p['goals'][0]['on']=False
        with self.assertRaises(Stop):self.rank()
    def test_changed_after_review(self):
        selection=self.rank()[0]
        self.v.key=lambda x:'different'
        with self.assertRaises(Stop):self.play(selection)
        self.assertFalse(self.v.calls)
    def test_failure(self):
        self.v.toggle=self.v.calls.append
        with self.assertRaises(Stop):self.play(self.rank()[0])
        self.assertEqual(self.rank()[0][4:],(0,1))
        self.assertEqual(len(self.v.calls),1)
    def test_stale_context(self):
        from Native.controls import interpret,observe_settings
        v=TabView()
        snapshot=observe_settings(v)
        start=interpret(snapshot,'select Data')
        end=dict(app='demo',goals=[dict(name='Show totals',id='idShow totals',on=True)])
        other=dict(app='demo',goals=[dict(name='Show totals',id='new',on=True)])
        routes={'one':dict(app='demo',stages=[start,end])}
        args=(v,'main',routes,'on','Show totals')
        chosen=self.policy.rank(*args)[0]
        routes['two']=dict(app='demo',stages=[start,other])
        with self.assertRaises(Stop):self.policy.rank(*args)
        del routes['two']
        v.toggle('Layout')
        with self.assertRaises(Stop):self.policy.execute(*args,chosen,lambda _:None)
        self.assertEqual(v.calls,['Layout'])

class RecoveryTests(TestCase):
    def setUp(self):
        from Native.controls import interpret,observe_settings,execute_sequence,MissingTarget
        self.v=TabView()
        start=interpret(observe_settings(self.v),'select Layout')
        end=dict(app='demo',goals=[dict(name='Show totals',id='idShow totals',on=True)])
        self.route=dict(app='demo',stages=[start,end])
        with self.assertRaises(MissingTarget) as ctx:
            execute_sequence(self.v,self.route,lambda _:None,lambda _:None,detect_missing=True)
        self.m=ctx.exception
    def plan(self):
        from Native.controls import plan_recovery
        return plan_recovery(self.v,'main',self.m,lambda _:None)
    def apply(self,route):
        from Native.controls import apply_recovery
        apply_recovery(self.v,'main',self.m,route,lambda _:None,lambda _:None)
    def test_replan(self):
        route=self.plan()
        self.assertTrue(self.v.values['Layout'])
        self.assertFalse(self.v.values['Show totals'])
        self.apply(route)
        self.assertEqual(self.v.calls.count('Show totals'),1)
    def test_changed_id(self):
        key=self.v.key
        self.v.key=lambda x:'other' if x=='Show totals' else key(x)
        with self.assertRaises(Stop):self.plan()
        self.assertNotIn('Show totals',self.v.calls)
    def test_lost_focus(self):
        self.v.focused=False
        with self.assertRaises(Stop):self.plan()
        self.assertEqual(self.v.calls,['Layout'])
    def test_duplicate(self):
        self.v.pages.add('Home')
        with self.assertRaises(Stop):self.plan()
        self.assertNotIn('Show totals',self.v.calls)
    def test_after_review(self):
        route=self.plan()
        self.v.toggle('Home')
        with self.assertRaises(Stop):self.apply(route)
        self.assertNotIn('Show totals',self.v.calls)
    def test_goal_mutation(self):
        route=self.plan()
        route['stages'][-1]['goals'][0]['on']=False
        with self.assertRaises(Stop):self.apply(route)
        self.assertNotIn('Show totals',self.v.calls)
    def test_timeout_never_replans(self):
        from Native.controls import execute_sequence,MissingTarget
        self.v.pages={'Layout'}
        self.v.toggle=self.v.calls.append
        with self.assertRaises(Stop) as ctx:
            execute_sequence(self.v,self.route,lambda _:None,lambda _:None,detect_missing=True)
        self.assertNotIsInstance(ctx.exception,MissingTarget)
        self.assertEqual(self.v.calls.count('Show totals'),1)
    def test_no_id(self):
        from Native.controls import execute_sequence,MissingTarget
        self.route['stages'][-1]['goals'][0]['id']=''
        with self.assertRaises(Stop) as ctx:
            execute_sequence(self.v,self.route,lambda _:None,lambda _:None,detect_missing=True)
        self.assertNotIsInstance(ctx.exception,MissingTarget)

class PlanTests(TestCase):
    def setUp(self):
        from Native.controls import interpret,observe_settings,RoutePolicy
        from pathlib import Path
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.policy=RoutePolicy(Path(tmp.name)/'history.json')
        self.v=View()
        self.skills={k:interpret(observe_settings(self.v),k) for k in ('on grid','off tips')}
    def plan(self,command='on Show grid and off Show tips'):
        from Native.controls import compose_plan
        return compose_plan(self.v,'main',self.skills,command,self.policy)
    def apply(self,p):
        from Native.controls import run_plan
        run_plan(self.v,'main',p,lambda _:None,lambda _:None)
    def test_combine(self):
        p=self.plan()
        self.assertFalse(self.v.calls)
        self.assertEqual(len(p['profile']['stages']),1)
        self.apply(p)
        self.assertEqual(self.v.calls,['Show grid','Show tips'])
    def test_snapshot(self):
        p=self.plan()
        self.skills['on grid']['goals'][0]['on']=False
        self.apply(p)
        self.assertTrue(self.v.values['Show grid'])
    def test_conflict(self):
        with self.assertRaises(Stop):self.plan('on Show grid then off Show grid')
        self.assertFalse(self.v.calls)
    def test_unknown(self):
        with self.assertRaises(Stop):self.plan('on Show grid and on Show toolbar')
        self.assertFalse(self.v.calls)
    def test_order(self):
        p=self.plan('off Show tips then on Show grid')
        self.apply(p)
        self.assertEqual(self.v.calls,['Show tips','Show grid'])
    def test_changed(self):
        p=self.plan()
        self.v.values['Show tips']=False
        with self.assertRaises(Stop):self.apply(p)
        self.assertFalse(self.v.calls)
    def test_skip(self):
        self.v.values['Show tips']=False
        self.apply(self.plan())
        self.assertEqual(self.v.calls,['Show grid'])
    def test_shared_id(self):
        self.v.key=lambda x:'shared'
        for p in self.skills.values():p['goals'][0]['id']='shared'
        with self.assertRaises(Stop):self.plan()
    def test_focus(self):
        p=self.plan();self.v.focused=False
        with self.assertRaises(Stop):self.apply(p)
        self.assertFalse(self.v.calls)
    def test_mixed(self):
        with self.assertRaises(Stop):self.plan('on Show grid then off Show tips and on Legend')

class DiscoverTests(TestCase):
    def setUp(self):
        from Native.controls import RoutePolicy,scan
        from pathlib import Path
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.policy=RoutePolicy(Path(tmp.name)/'empty.json')
        self.v=TabView()
        self.v.values['Show tips']=True
        self.v.role=lambda x:'CheckBox' if x=='Show tips' else TabView.role(self.v,x)
        original=self.v.children
        self.v.children=lambda w:original(w)+(['Show tips'] if w=='main' and self.v.values['Layout'] else [])
        toggle=self.v.toggle
        def change(x):
            if x in ('Show tips','Show totals'):View.toggle(self.v,x)
            else:
                tips=self.v.values['Show tips']
                toggle(x)
                self.v.values['Show tips']=tips
        self.v.toggle=change
        self.preview=[g for g,_ in scan(self.v,'main')]
    def plan(self,command='on Show totals and off Show tips'):
        from Native.controls import discover_plan
        return discover_plan(self.v,'main','demo',self.preview,command,self.policy,lambda _:None)
    def run_it(self,plan):
        from Native.controls import run_plan
        run_plan(self.v,'main',plan,lambda _:None,lambda _:None)
    def test_single_pass(self):
        p=self.plan()
        self.assertEqual(self.v.calls,['Data','Home','Layout','Home'])
        self.assertFalse(self.v.values['Show totals'])
        self.assertTrue(self.v.values['Show tips'])
        self.run_it(p)
        self.assertTrue(self.v.values['Show totals'])
        self.assertFalse(self.v.values['Show tips'])
    def test_unknown(self):
        with self.assertRaises(Stop):self.plan('on Show totals and off Unknown')
        self.assertTrue(self.v.values['Home'])
        self.assertNotIn('Show totals',self.v.calls)
    def test_conflict(self):
        with self.assertRaises(Stop):self.plan('on Show totals and off Show totals')
        self.assertFalse(self.v.calls)
    def test_repeated(self):
        self.v.pages.add('Layout')
        with self.assertRaises(Stop):self.plan()
        self.assertTrue(self.v.values['Home'])
    def test_order(self):
        p=self.plan('off Show tips then on Show totals')
        self.run_it(p)
        self.assertEqual(self.v.calls[-4:],['Layout','Show tips','Data','Show totals'])
    def test_hidden_drift(self):
        self.v.values['Show totals']=True
        p=self.plan()
        self.v.values['Show totals']=False
        with self.assertRaises(Stop):self.run_it(p)
        self.assertNotIn('Show totals',self.v.calls)
    def test_stale_view(self):
        p=self.plan()
        self.v.toggle('Layout')
        with self.assertRaises(Stop):self.run_it(p)
        self.assertNotIn('Show tips',self.v.calls)

class EnglishTests(TestCase):
    def test_polarity(self):
        from Native.controls import english_settings
        for text,result in [
            ('Please show the grid and hide tips.', 'on Show grid and off Show tips'),
            ('Enable Auto Save then disable Suggestions','on Auto Save then off Suggestions'),
            ('Turn Dark Mode off, and then turn on Auto Save','off Dark Mode then on Auto Save'),
            ('set Grid to on','on Grid'),('Check Icons and uncheck Shadows','on Icons and off Shadows'),
            ('Could you switch Auto Save off please?', 'off Auto Save')]:
            with self.subTest(text=text):self.assertEqual(english_settings(text),result)
    def test_order(self):
        from Native.controls import english_settings
        for text in ('Hide tips after showing grid','Show grid before hiding tips',
                     'Show grid, then hide tips','Show grid and then hide tips'):
            self.assertEqual(english_settings(text),'on Show grid then off Show tips')
    def test_refuse_ambiguous(self):
        from Native.controls import english_settings
        for text in ('Please do not show grid','Hide tips unless enabled','Show grid or hide tips',
                     'Turn on grid off','Show grid and hide grid','Show grid then hide tips and enable Zoom',
                     'Toggle Auto save','Show grid if needed','Disable A then enable B then enable C then enable D then enable E',
                     'Show grid; close file','Show grid after showing tips after hiding totals'):
            with self.subTest(text=text),self.assertRaises(Stop):english_settings(text)
    def test_single(self):
        from Native.controls import discover_plan,english_settings,run_plan,scan,RoutePolicy
        from pathlib import Path
        from tempfile import TemporaryDirectory
        v=View()
        with TemporaryDirectory() as tmp:
            p=discover_plan(v,'main','demo',[g for g,_ in scan(v,'main')],english_settings('Please hide tips'),RoutePolicy(Path(tmp)/'p'),lambda _:None)
            self.assertFalse(v.calls)
            run_plan(v,'main',p,lambda _:None,lambda _:None)
            self.assertEqual(v.calls,['Show tips'])

class SkillChainTests(TestCase):
    def setUp(self):
        from Native.controls import compile_chain
        self.profile={'app':'demo','goals':[dict(name='Show grid',id='idShow grid',on=True)]}
        self.profiles={'Format':self.profile,'Plot':self.profile}
        self.workflows={'Review':[dict(title=title,profile=self.profile) for title in ('Caption','Chart')]}
        self.compile=lambda text:compile_chain(text,self.profiles,self.workflows)
    def test_expansion(self):
        items=self.compile('routine format then workflow Review')
        self.assertEqual([x['title'] for x in items],[None,'Caption','Chart'])
        self.profile['goals'].clear()
        self.assertEqual(items[-1]['profile']['goals'][0]['name'],'Show grid')
    def test_invalid(self):
        for text in ['routine Format','routine Format then routine format','routine Format then workflow Missing','routine Format then form Other','routine Format then workflow Review then routine Plot then routine Other']:
            with self.subTest(text=text),self.assertRaises(Stop):self.compile(text)
    def test_ambiguous(self):
        self.profiles['format']=self.profile
        with self.assertRaises(Stop):self.compile('routine Format then routine Plot')
    def test_expanded_limit(self):
        self.workflows['Review'].append(dict(title='Extra',profile=self.profile))
        with self.assertRaises(Stop):self.compile('routine Format then workflow Review then routine Plot')
    def test_bad_late_stage(self):
        self.workflows['Review'][-1]['profile']={'app':'demo','goals':[]}
        with self.assertRaises(Stop):self.compile('routine Format then workflow Review')
    def test_wrong_saved_title(self):
        from Native.controls import bind_chain
        v=View();v.window_token=lambda w:('Other',12)
        with self.assertRaises(Stop):bind_chain(self.compile('workflow Review then routine Plot'),[],v)
        self.assertFalse(v.calls)
    def test_same_window(self):
        from Native.controls import bind_chain
        v=View();v.window_token=lambda w:('Other',12)
        items=self.compile('routine Format then routine Plot')
        first=bind_chain(items,[],v)
        with self.assertRaises(Stop):bind_chain(items,[first],v)
        self.assertFalse(v.calls)
    def test_duplicate_titles(self):
        self.workflows['More']=[dict(title=title,profile=self.profile) for title in ('caption','Legend')]
        with self.assertRaises(Stop):self.compile('workflow Review then workflow More')

class OutcomeTests(TestCase):
    def setUp(self):
        self.profiles={'Format':self.profile('Editor','Underline'),
                       'Plot':self.profile('Charts','Show legend')}
        self.workflows={}
    def profile(self,app,label,on=True):
        return dict(app=app,goals=[dict(name=label,id=label,on=on)])
    def plan(self,command='Enable Underline and show the legend'):
        from Native.controls import compile_outcome
        return compile_outcome(command,self.profiles,self.workflows)
    def test_no_names(self):
        plan=self.plan()
        self.assertEqual([i['skill'] for i in plan],['routine Format','routine Plot'])
        self.profiles['Plot']['goals'].clear()
        self.assertEqual(plan[1]['profile']['goals'][0]['name'],'Show legend')
    def test_other_app(self):
        self.profiles['Legend']=self.profile('Maps','Show legend')
        with self.assertRaises(Stop):self.plan()
    def test_other_control(self):
        self.profiles['Legend']=self.profile('Charts','Show legend')
        self.profiles['Legend']['goals'][0]['id']='different'
        with self.assertRaises(Stop):self.plan()
    def test_extra(self):
        self.profiles['Plot']['goals'].extend(self.profile('Charts','Show grid')['goals'])
        with self.assertRaises(Stop):self.plan()
        self.assertEqual(len(self.plan('enable Underline and show legend and show grid')),2)
    def test_extra_workflow(self):
        self.workflows['Dashboard']=[dict(title='Plot',profile=self.profiles.pop('Plot')),
            dict(title='Table',profile=self.profile('Sheet','Show totals'))]
        with self.assertRaises(Stop):self.plan()
        items=self.plan('enable Underline and show legend and show totals')
        self.assertEqual([x['title'] for x in items],[None,'Plot','Table'])
    def test_order(self):
        self.assertEqual(self.plan('enable Underline after showing legend')[0]['skill'],'routine Plot')
    def test_nested_order(self):
        self.workflows['Mixed']=[dict(title='Plot',profile=self.profiles.pop('Plot')),
            dict(title='Text',profile=self.profiles.pop('Format'))]
        with self.assertRaises(Stop):self.plan('enable Underline then show legend')
        self.assertEqual(len(self.plan()),2)
    def test_wrong_state(self):
        with self.assertRaises(Stop):self.plan('disable Underline and show legend')
    def test_conflict(self):
        with self.assertRaises(Stop):self.plan('enable Underline and disable Underline')
    def test_one_app(self):
        self.profiles['Plot']['app']='Editor'
        with self.assertRaises(Stop):self.plan()
    def test_no_partial(self):
        with self.assertRaises(Stop):self.plan('enable Underline and show legend and show tips')
    def test_prioritize_existing_workflow(self):
        self.workflows['Views']=[dict(title='Report',profile=self.profiles['Format']),
            dict(title='Graph',profile=self.profiles['Plot'])]
        self.assertEqual(self.plan()[0]['skill'],'workflow Views')

class IntentTests(TestCase):
    def setUp(self):
        from Native.setting_intent import Model
        self.model=Model()
        self.profiles={k:dict(app=k,goals=[dict(name=k,on=True,id=k)]) for k in ('Underline','Show legend')}
    def test_new_phrasings(self):
        from Native.setting_intent import SEEDS
        for state,phrases in [(True,['make active','keep visible','please turn on','leave enabled','please check','i want checked']),
                              (False,['leave hidden','make inactive','please disable','keep invisible','please turn off','leave off'])]:
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    self.assertNotIn(phrase,SEEDS[int(state)])
                    self.assertIs(self.model.predict(phrase),state)
    def test_ambiguous(self):
        for phrase in ('active disabled','enable off','unknown active','i would like','please switch','keep'):
            self.assertIsNone(self.model.predict(phrase))
    def test_negatives(self):
        from Native.setting_intent import split_request
        for text in ("don't show legend","do not enable Underline","enable Underline or show legend","never display legend","hide legend unless needed","enable Underline and disable Underline"):
            with self.subTest(text=text),self.assertRaises(ValueError):split_request(text,self.profiles)
    def test_training(self):
        from Native.setting_intent import Model
        self.assertIsNone(self.model.predict('please light up'))
        trained=Model({'light up':True})
        self.assertTrue(trained.predict('please light up'))
        self.assertIsNone(trained.predict('up'))
        with self.assertRaises(ValueError):Model({'turn on':False})
    def test_labels(self):
        from Native.setting_intent import split_request
        with self.assertRaises(ValueError):split_request('keep legend visible',['Legend','Show legend'])
        with self.assertRaises(ValueError):split_request('keep grid visible',self.profiles)
    def test_personal_plan(self):
        from Native.controls import interpret_outcome
        text='please light up Underline then make legend visible'
        with self.assertRaises(Stop):interpret_outcome(text,self.profiles,{},{})
        parsed,plan=interpret_outcome(text,self.profiles,{},dict([('light up',True)]))
        self.assertEqual(parsed,'on Underline then on Show legend')
        self.assertEqual(len(plan),2)

class PlanLearningTests(TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from Native.controls import PlanPolicy
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'plan.json'
        self.policy=PlanPolicy(self.path)
        self.policy.configure('on')
        self.q=QueueTests()
        self.q.setUp()
        self.profile=self.q.queue[0][1]
    def run_windows(self):
        from Native.controls import run_queue
        return run_queue(self.q.queue,lambda _:None,lambda _:None,policy=self.policy)
    def test_verified_only(self):
        self.assertEqual(self.run_windows(),[1,2])
        self.q.active=0
        self.assertEqual(self.run_windows(),[])
        self.policy.feedback(self.profile,None)
        self.assertFalse(self.policy.rows)
    def test_timeout(self):
        self.q.views[0].toggle=lambda el:None
        with self.assertRaisesRegex(Stop,'Could not verify'):self.run_windows()
        self.assertLess(self.policy.value(self.profile),0)
        self.assertEqual(len(self.policy.rows),1)
    def test_focus(self):
        self.q.active=1
        with self.assertRaises(Stop):self.run_windows()
        self.assertFalse(self.policy.rows)
    def test_retention(self):
        from Native.controls import PlanPolicy
        for _ in range(40):self.policy.feedback(self.profile,True)
        self.policy.feedback(self.profile,False)
        self.assertGreater(self.policy.value(self.profile),0)
        self.assertEqual(self.policy.value(self.q.queue[1][1]),0)
        self.assertNotIn('Show grid',self.path.read_text())
        self.policy.configure('off')
        self.assertEqual(self.policy.value(self.profile),0)
        old=self.path.read_bytes()
        self.policy.feedback(self.profile,False)
        self.assertEqual(old,self.path.read_bytes())
        fresh=PlanPolicy(self.path)
        fresh.configure('on')
        self.assertGreater(fresh.value(self.profile),0)
        fresh.configure('reset')
        self.assertFalse(PlanPolicy(self.path).rows)
    def test_corruption(self):
        from Native.controls import PlanPolicy
        self.path.write_text('{')
        fresh=PlanPolicy(self.path)
        self.assertFalse(fresh.enabled)
        with self.assertRaises(Stop):fresh.configure('on')
        fresh.configure('reset')
        self.assertFalse(fresh.warning)
    def test_full_memory(self):
        self.policy.rows={str(i).zfill(32):[8,1] for i in range(512)}
        self.policy.feedback(self.profile,True)
        self.assertEqual(len(self.policy.rows),512)
        self.assertIn('full',self.policy.warning)
    def test_corrected_choice_and_ambiguity(self):
        from Native.controls import compile_outcome,interpret_outcome
        def route(tab):
            return dict(app='Editor',stages=[
              dict(app='Editor',goals=[dict(role='tab',name=tab,id=tab,on=True)]),
              dict(app='Editor',goals=[dict(name='Underline',id='u',on=True)])])
        profiles={'A':route('Main'),'B':route('Style'),'C':dict(app='Graph',goals=[dict(name='Show legend',id='l',on=True)])}
        def plan():
            return compile_outcome('enable Underline and show legend',profiles,{},policy=self.policy)[0]['skill']
        self.assertEqual(plan(),'routine A')
        self.policy.feedback(profiles['A'],False)
        self.assertEqual(plan(),'routine B')
        parsed,items=interpret_outcome('make Underline active and keep legend visible',profiles,{},{},policy=self.policy)
        self.assertEqual(items[0]['skill'],'routine B')
        self.policy.feedback(profiles['B'],True)
        profiles['A']['stages'][1]['goals'][0]['id']='another'
        with self.assertRaisesRegex(Stop,'Multiple possible'):plan()

class AcquisitionTests(TestCase):
    def setUp(self):
        from Native.controls import acquire_skills
        self.fixture=DiscoverTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.path=self.fixture.policy.path.with_name('controls.json')
        self.profiles={}
        self.store=lambda candidates,accept:acquire_skills(self.path,self.profiles,candidates,accept)
    def learn(self):
        from Native.controls import run_plan
        f=self.fixture
        return run_plan(f.v,'main',f.plan(),lambda _:None,lambda _:None)
    def test_split_and_reuse(self):
        import json
        from Native.controls import compose_plan,run_plan
        names=self.store(self.learn(),lambda _:True)
        self.assertEqual(len(names),2)
        self.assertNotIn('Home',self.path.read_text())
        fresh=DiscoverTests()
        fresh.setUp()
        self.addCleanup(fresh.doCleanups)
        saved=json.loads(self.path.read_text())
        plan=compose_plan(fresh.v,'main',saved,'on Show totals',fresh.policy)
        self.assertEqual(run_plan(fresh.v,'main',plan,lambda _:None,lambda _:None),[])
        self.assertEqual(fresh.v.calls,['Data','Show totals'])
        self.assertTrue(fresh.v.values['Show tips'])
    def test_decline(self):
        self.assertEqual(self.store(self.learn(),lambda _:False),[])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.profiles)
    def test_unchanged(self):
        self.fixture.v.values['Show totals']=True
        profiles=self.learn()
        self.assertEqual(len(profiles),1)
        self.assertEqual(profiles[0]['stages'][-1]['goals'][0]['name'],'Show tips')
    def test_duplicate(self):
        routes=self.learn()
        self.store(routes,lambda _:True)
        self.assertFalse(self.store(routes,lambda _:self.fail('Duplicate prompt')))
    def test_interrupted(self):
        v=self.fixture.v
        toggle=v.toggle
        def interrupt(name):
            toggle(name)
            if name=='Show tips':v.focused=False
        v.toggle=interrupt
        with self.assertRaises(Stop):self.store(self.learn(),lambda _:self.fail('Partial result'))
        self.assertTrue(v.values['Show totals'])
        self.assertFalse(self.path.exists())
    def test_stale_library(self):
        self.path.write_text('{"another":1}')
        with self.assertRaisesRegex(Stop,'changed'):self.store(self.learn(),lambda _:True)
        self.assertFalse(self.profiles)
        self.assertEqual(self.path.read_text(),'{"another":1}')
    def test_collision(self):
        from Native.controls import save
        self.profiles['learned ON Show totals']=dict(app='other',goals=[dict(name='Other',on=True,id='1')])
        save(self.path,self.profiles)
        self.assertIn('Learned on Show totals (2)',self.store(self.learn(),lambda _:True))

class TransferTests(TestCase):
    def setUp(self):
        from Native.controls import transfer_source
        self.v=TabView()
        self.saved={'Totals':dict(app='Sheet',goals=[dict(name='Display totals',id='old',on=True)])}
        self.source=transfer_source(self.saved,'totals')
    def plan(self):
        from Native.controls import transfer_plan,scan
        return transfer_plan(self.v,'main','demo',[g for g,_ in scan(self.v,'main')],self.source,lambda _:None)
    def play(self,plan):
        from Native.controls import run_plan
        return run_plan(self.v,'main',plan,lambda _:None,lambda _:None)
    def test_hidden_alias(self):
        p=self.plan()
        self.assertFalse(self.v.values['Show totals'])
        self.assertTrue(self.v.values['Home'])
        acquired=self.play(p)
        self.assertEqual(acquired[0]['app'],'demo')
        self.assertEqual(acquired[0]['stages'][-1]['goals'][0]['id'],'idShow totals')
        self.assertEqual(self.saved['Totals']['goals'][0]['id'],'old')
    def test_exact_off(self):
        self.source=('Sheet','Show totals',False)
        self.v.values['Show totals']=True
        self.play(self.plan())
        self.assertFalse(self.v.values['Show totals'])
    def test_repeated(self):
        self.v.pages.add('Layout')
        with self.assertRaisesRegex(Stop,'Found 2'):self.plan()
        self.assertFalse(self.v.values['Show totals'])
    def test_alias_collision(self):
        self.v=View()
        self.v.values={'Display totals':False,'Show totals':True}
        with self.assertRaisesRegex(Stop,'Found 2'):self.plan()
        self.assertFalse(self.v.calls)
    def test_no_substring(self):
        self.source=('Sheet','Show totals preview',True)
        with self.assertRaisesRegex(Stop,'Found 0'):self.plan()
    def test_changed_id(self):
        p=self.plan()
        key=self.v.key
        self.v.key=lambda x:'other' if x=='Show totals' else key(x)
        with self.assertRaises(Stop):self.play(p)
        self.assertFalse(self.v.values['Show totals'])
    def test_same_app(self):
        self.source=('demo','Show totals',True)
        with self.assertRaises(Stop):self.plan()
        self.assertFalse(self.v.calls)
    def test_multiple_actions(self):
        from Native.controls import transfer_source
        self.saved['Totals']['goals'].append(dict(name='Show tips',on=True,id='2'))
        with self.assertRaises(Stop):transfer_source(self.saved,'Totals')
    def test_ambiguous_source(self):
        from Native.controls import transfer_source
        self.saved['totals']=self.saved['Totals']
        with self.assertRaises(Stop):transfer_source(self.saved,'Totals')

class SemanticTransferTests(TestCase):
    def test_seed_labels(self):
        from Native.control_match import classifier,SEEDS
        for k,row in enumerate(SEEDS[:-1]):
            for label in row:
                with self.subTest(label=label):self.assertEqual(classifier().predict(label)[0],k)
    def test_new_phrasings(self):
        from Native.control_match import classifier,SEEDS
        for k,label in enumerate(('Display the color key','Show map grid','Display contextual hints',
            'Show number lines','Display the side panel','Display status line','Show tools bar',
            'Enable word wrap','Enable night theme','Enable spelling checker')):
            with self.subTest(label=label):
                self.assertNotIn(label.casefold(),SEEDS[k])
                self.assertEqual(classifier().predict(label)[0],k)
    def test_abstain(self):
        from Native.control_match import classifier
        for label in ('hide legend','do not show legend','show grid and legend','map key backup',
                      'night','panel','color','show key','status','strip','show password','disable spell check',
                      'show status bar grid','show private grid','dark grid','turn off dark mode','line'):
            with self.subTest(label=label):self.assertIsNone(classifier().predict(label))
    def plan(self,values,source='Show legend',on=True):
        from Native.controls import transfer_plan,scan
        self.v=View()
        self.v.values=values
        return transfer_plan(self.v,'main','demo',[g for g,_ in scan(self.v,'main')],('Charts',source,on),lambda _:None)
    def test_exact_and_semantic(self):
        with self.assertRaisesRegex(Stop,'Found 2'):
            self.plan({'Show legend':False,'Color key':False})
        self.assertFalse(self.v.calls)
    def test_confusable(self):
        with self.assertRaisesRegex(Stop,'Found 0'):
            self.plan({'Display the side panel':True,'Toolbar':True},'Show status bar')
        self.assertFalse(self.v.calls)
    def test_off(self):
        from Native.controls import run_plan
        p=self.plan({'Display the color key':True,'Show grid':True},on=False)
        self.assertTrue(p['semantic'])
        self.assertFalse(self.v.calls)
        run_plan(self.v,'main',p,lambda _:None,lambda _:None)
        self.assertEqual(self.v.values,{'Display the color key':False,'Show grid':True})
    def test_plain_alias(self):
        self.assertFalse(self.plan({'Display legend':False})['semantic'])
    def test_low_score(self):
        from Native.control_match import classifier
        self.assertIsNone(classifier().predict('Enable color key'))

class CorrectionTests(TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from Native.controls import load_meanings,teach_meaning
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'personal.json'
        self.load=lambda:load_meanings(self.path)
        self.teach=lambda text:teach_meaning(self.path,text,lambda _:True)
        self.example='Scale bar equals Distance ruler'
    def plan(self,label,values):
        from Native.controls import transfer_plan,scan
        self.v=View()
        self.v.values=values
        return transfer_plan(self.v,'main','demo',[g for g,_ in scan(self.v,'main')],
                             ('Charts',label,True),lambda _:None,meanings=self.load())
    def test_persistent_and_independent(self):
        from Native.control_match import classifier,detector,SEEDS
        before=[classifier().predict(x) for row in SEEDS for x in row]
        self.teach(self.example)
        self.teach('Smart guides equals Alignment hints')
        detector.cache_clear()
        m=self.load()
        self.assertTrue(m.decision('Display the distance ruler','Show scale bar'))
        self.assertTrue(m.decision('Smart guides','Alignment hints'))
        self.assertEqual(before,[classifier().predict(x) for row in SEEDS for x in row])
        self.assertIsNone(m.decision('Scale','Distance ruler'))
        self.assertIsNone(m.decision('Scale bar','Hide distance ruler'))
    def test_no_change_until_review(self):
        self.teach(self.example)
        p=self.plan('Show scale bar',{'Display the distance ruler':False})
        self.assertTrue(p['personal'])
        self.assertFalse(self.v.calls)
    def test_negative_override(self):
        self.teach('Legend differs from Color key')
        with self.assertRaisesRegex(Stop,'Found 0'):self.plan('Show legend',{'Display the color key':False})
        self.teach('forget Color key differs from legend')
        self.assertTrue(self.plan('Show legend',{'Display the color key':False})['semantic'])
    def test_duplicate_target(self):
        self.teach(self.example)
        with self.assertRaisesRegex(Stop,'Found 2'):
            self.plan('Show scale bar',{'Show scale bar':False,'Distance ruler':True})
    def test_conflict(self):
        self.teach(self.example)
        for text in ('Scale bar equals Compass','Gridlines equals Legend','Scale bar equals Hide scale','Show scale equals Display scale'):
            with self.assertRaises(ValueError):self.teach(text)
        self.assertEqual(len(self.load().rows),1)
    def test_reverse_and_reset(self):
        self.teach(self.example)
        self.teach('Distance ruler differs from Scale bar')
        self.assertFalse(self.load().decision('Scale bar','Distance ruler'))
        self.teach('reset')
        self.assertFalse(self.load().rows)
    def test_cancel(self):
        from Native.controls import teach_meaning
        self.assertFalse(teach_meaning(self.path,self.example,lambda _:False))
        self.assertFalse(self.path.exists())
    def test_invalid_file(self):
        self.path.write_text('{')
        with self.assertRaises(ValueError):self.teach(self.example)
        self.assertEqual(self.path.read_text(),'{')
        self.teach('reset')
        self.assertFalse(self.load().rows)
    def test_limit(self):
        from Native.control_match import Corrections
        with self.assertRaises(ValueError):Corrections([['One','Two',True]]*33)
