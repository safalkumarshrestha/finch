import unittest
from unittest.mock import patch
import skills as s
import desktop
import core
from pathlib import Path
from tempfile import TemporaryDirectory

def button(i): return ['Button',i,i]
goal=['Text','CalculatorResults','Display is 5']
def demo(db,digits):
    return s.learn_demo(db,'add sample','Calculator',[button(a) for a in ['clearButton',*digits]],goal)

class Fake:
    def __init__(self):
        self.events=[]
        self.value=''
    def begin(self,app): self.app=app
    def check(self): pass
    def matches(self,g): return self.value=='5' and g==goal
    def verify(self,g): return self.matches(g)
    def act(self,t,m):
        self.events.append((t,m))
        if t[1]=='clearButton': self.value=''
        elif t[1]=='equalButton':
            self.value=str(sum(map(int,self.value.split('+'))))
        elif t[1]=='plusButton': self.value+='+'
        else: self.value+=t[1][3]

class Skills(unittest.TestCase):
    def setUp(self):
        self.db=demo({},['num2Button','plusButton','num3Button','equalButton'])
        self.env=Fake()
    def test_speech_text(self):
        for text in ['Add sample.','add sample','Add sample']:
            self.assertEqual(s.route(text,self.db),('skill','add sample'))
        self.assertEqual(s.route('Type Hello world',{}),('type','Hello world'))
        self.assertEqual(s.route('type: 100% + {}',{}),('type','100% + {}'))
        self.assertEqual(s.route('Search for Kathmandu',{}),('basic','search web: Kathmandu'))
        self.assertEqual(s.route('Take a note call Sam',{}),('basic','save note: call Sam'))
        with self.assertRaises(ValueError): s.route('type: a\nb',{})
    def test_run(self):
        d,ok,_=s.execute(self.db,'add sample',0,self.env)
        self.assertTrue(ok)
        self.assertEqual(len(self.env.events),5)
        self.assertGreater(d['add sample'][0]['q'],0)
        self.assertEqual(self.db['add sample'][0]['runs'],0)
        with TemporaryDirectory() as folder:
            p=Path(folder)/'p.json'
            core.save(p,dict(core.fresh(),skills=d))
            self.assertEqual(core.load(p)['skills'],d)
    def test_switch(self):
        d=demo(self.db,['num5Button'])
        self.env.verify=lambda _:False
        d,ok,_=s.execute(d,'add sample',0,self.env)
        self.assertFalse(ok)
        self.assertEqual(s.choose(d,'add sample'),1)
        self.assertEqual(s.methods(d['add sample'][0])[-1],'invoke')
    def test_abort(self):
        self.env.value='5'
        with self.assertRaises(s.Halt): s.execute(self.db,'add sample',0,self.env)
        self.env.value=''
        self.env.check=lambda:(_ for _ in ()).throw(s.Halt())
        with self.assertRaises(s.Halt): s.execute(self.db,'add sample',0,self.env)
        self.assertEqual(self.env.events,[])
    def test_demo_limits(self):
        with self.assertRaises(ValueError): demo(self.db,['num2Button','plusButton','num3Button','equalButton'])
        with self.assertRaises(ValueError): demo({},['num1Button']*20)
    def test_inspect_record(self):
        obj=object.__new__(desktop.Desktop)
        obj.begin=lambda app:None
        obj.pause=lambda t:None
        obj.result=lambda:goal
        obj.check=lambda:None
        obj.pressed=lambda key:key==0x78
        self.assertEqual(obj.record(),([],goal))
    def test_missing(self):
        def miss(*a): raise s.Miss('not found')
        self.env.act=miss
        db,ok,_=s.execute(self.db,'add sample',0,self.env)
        self.assertFalse(ok)
        self.assertEqual(db['add sample'][0]['runs'],1)

class Arithmetic(unittest.TestCase):
    def test_commands(self):
        for command,result in [('calculate nine times 10',90),('What is 8 minus 17?',-9),('11+32',43)]:
            kind,request=s.route(command,{})
            self.assertEqual(kind,'math')
            self.assertEqual(request[1],result)
        with self.assertRaises(ValueError): s.route("calculate 4 + 5; exit",{})
    def test_closed_loop(self):
        env=Fake()
        request=s.arithmetic('two plus three')
        env.keymap=lambda:{k:button(k) for k in request[0]}
        env.number_matches=lambda n:env.value==str(n)
        weights,msg=s.calculate({},request,env)
        self.assertEqual(env.value,'5')
        self.assertGreater(weights['plusButton']['click'],0)
        self.assertIn('Verified',msg)
