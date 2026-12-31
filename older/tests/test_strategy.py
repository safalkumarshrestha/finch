from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import fusion
from strategy import Strategy
from task_plan import Task

class Strategies(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'test.sqlite3'
        self.policy=Strategy(self.path)
        self.policy.configure('on')
        self.options=['adjust','select']
        self.app='secret app'
        self.rows=[dict(uid='A',name='Language',role='dropdown',visible=True,enabled=True),
                   dict(uid='B',name='Volume',role='slider',visible=True,enabled=True)]
        self.sent=[]
        self.timeout=False
        class Review:
            def __init__(r,s,cmd,*args):
                r.s=s
                r.row=next(row for row in s.controls() if row['name']==cmd.split()[1])
                r.before=(None,r.row,r.row)
            def apply(r,approved,wait):
                r.s.send_action(r.row)
                if self.timeout:raise ValueError('No retry') from fusion.StableTimeout()
                return 'verified'
        mock=patch('task_plan.action_loop.Review',Review)
        mock.start()
        self.addCleanup(mock.stop)
    def controls(self):return self.rows
    def send_action(self,row):self.sent.append(row['uid'])
    def task(self):return Task(self,'Set Language to English and set Volume to 40',strategy=self.policy)
    def learn(self):
        t=self.task()
        while t.pending:
            t.prepare()
            t.apply(True)
    def test_transfer(self):
        self.learn()
        self.app='other app'
        self.policy=Strategy(self.path)
        self.rows[0].update(uid=45,name='Units')
        self.rows[1].update(uid=46,name='Zoom')
        t=Task(self,'Set Zoom to 10 and set Units to Metric',strategy=self.policy)
        self.assertIn('select Units',t.prepare())
        self.assertEqual(self.sent,['A','B'])
        t.apply(True)
        self.assertEqual(self.sent[-1],45)
    def test_barrier(self):
        self.learn()
        t=Task(self,'Set Volume to 30 then set Language to French',strategy=self.policy)
        self.assertIn('adjust Volume',t.prepare())
    def test_no_partial(self):
        t=self.task()
        t.prepare()
        t.apply(True)
        t.prepare()
        with self.assertRaises(ValueError):t.apply(False)
        self.assertFalse(self.policy.rows)
    def test_timeout(self):
        t=self.task()
        t.prepare()
        self.timeout=True
        with self.assertRaises(ValueError):t.apply(True)
        self.assertTrue(t.stopped)
        self.assertIn('adjust Volume',self.task().prepare())
        self.assertEqual(self.sent,['A'])
    def test_off_reset(self):
        self.learn()
        self.policy.configure('off')
        self.assertEqual(self.policy.choose(self.app,self.options),(0,None))
        self.policy.configure('on')
        self.assertEqual(self.policy.choose(self.app,self.options)[0],1)
        self.policy.configure('reset')
        self.policy.configure('on')
        self.assertFalse(self.policy.rows)
    def test_no_labels(self):
        self.learn()
        for secret in ('secret app','Volume','English','Language'):
            self.assertNotIn(secret.encode(),self.path.read_bytes())
    def test_local_override(self):
        self.learn()
        _,keys=self.policy.choose('other',self.options)
        self.policy.finish([keys],False)
        self.assertEqual(self.policy.choose('other',self.options)[0],0)
        self.assertEqual(self.policy.choose(self.app,self.options)[0],1)
    def test_noop(self):
        self.policy.finish([None],True)
        self.assertFalse(self.policy.rows)
