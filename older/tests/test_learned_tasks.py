from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
import learned_tasks as m

class LearningTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'memory.json'
        self.job=SimpleNamespace(pending=[],stopped=False,source=SimpleNamespace(app='private app'),
            trace=[(0,'select','Language',True),(1,'adjust','Volume',True)])
        self.cue='prepare team meeting'
    def save(self):
        return m.remember(self.path,self.job,self.cue,lambda _:True)
    def test_shortcut(self):
        self.save()
        steps=m.predict(m.load(self.path),'private app','please team meeting')
        self.assertEqual(m.expand(steps,['German','33']),'select Language to German then adjust Volume to 33')
        self.assertNotIn('private app',self.path.read_text())
    def test_wrong_app(self):
        self.save()
        with self.assertRaises(ValueError):m.predict(m.load(self.path),'new app',self.cue)
    def test_ambiguous(self):
        self.save()
        self.cue='schedule team meeting'
        self.save()
        with self.assertRaises(ValueError):m.predict(m.load(self.path),'private app','team meeting')
    def test_cancel(self):
        self.assertFalse(m.remember(self.path,self.job,self.cue,lambda _:False))
        self.assertFalse(self.path.exists())
    def test_missing(self):
        with self.assertRaises(ValueError):m.expand(m.sample(self.job,self.cue)['steps'],['German'])
    def test_injection(self):
        with self.assertRaises(ValueError):m.expand(m.sample(self.job,self.cue)['steps'],['German and turn Alerts off','33'])
    def test_button(self):
        self.job.trace.append((2,'press','Apply',True))
        with self.assertRaises(ValueError):self.save()
    def test_noop(self):
        self.job.trace=[(*step[:3],False) for step in self.job.trace]
        with self.assertRaises(ValueError):self.save()
    def test_partial(self):
        self.job.pending=['unfinished']
        with self.assertRaises(ValueError):self.save()
    def test_duplicate(self):
        self.save()
        self.cue='team meeting prepare'
        with self.assertRaises(ValueError):self.save()
    def test_negative(self):
        with self.assertRaises(ValueError):m.words('do not prepare meeting')

class CompositionTests(TestCase):
    def setUp(self):
        self.rows=[dict(app=m.scope('demo'),cue='team meeting',steps=[
            [0,'select','Language'],[0,'adjust','Volume'],[1,'toggle','Notifications']]),
            dict(app=m.scope('demo'),cue='prepare draft',steps=[
            [0,'edit','Project title'],[0,'adjust','Volume']])]
    def plan(self,text):
        return m.compose(self.rows,'demo',text)
    def test_mixed(self):
        text,origins=self.plan('Project title to Ready then Language to French')
        self.assertEqual(text,'edit Project title to Ready then select Language to French')
        self.assertEqual(origins,[('Project title','prepare draft'),('Language','team meeting')])
    def test_reorder(self):
        text,_=self.plan('Notifications to on and Volume to 45 and Language to Spanish')
        self.assertEqual(text,'adjust Volume to 45 and select Language to Spanish then turn Notifications on')
    def test_conflict(self):
        with self.assertRaisesRegex(ValueError,'order'):
            self.plan('Notifications to on then Volume to 45 and Language to Spanish')
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,'earlier'):self.plan('Notifications to on and Volume to 45')
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'Repeated'):self.plan('Volume to 25 then volume to 55')
    def test_no_other_app(self):
        self.rows[1]['app']=m.scope('other')
        with self.assertRaisesRegex(ValueError,'No learned'):self.plan('Project title to Ready and Language to French')
    def test_ambiguous(self):
        self.rows[1]['steps'][1][1]='edit'
        with self.assertRaisesRegex(ValueError,'types'):self.plan('Language to French and Volume to 22')
    def test_bad_value(self):
        with self.assertRaises(ValueError):self.plan('Volume to loud and Language to English')
    def test_no_extra(self):
        text,_=self.plan('Volume to 20 and Project title to Example')
        self.assertEqual(text,'adjust Volume to 20 and edit Project title to Example')
    def test_invalid_switch(self):
        with self.assertRaises(ValueError):self.plan('Volume to 20 and Language to French and Notifications to maybe')
    def test_cycle(self):
        self.rows[1]['steps']=[[0,'adjust','Volume'],[1,'select','Language']]
        self.rows[0]['steps'][1][0]=1
        with self.assertRaisesRegex(ValueError,'order'):self.plan('Volume to 55 and Language to French')
