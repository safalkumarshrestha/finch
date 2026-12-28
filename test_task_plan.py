from unittest import TestCase
from unittest.mock import patch
from task_plan import Task,parse

class Planner(TestCase):
    def setUp(self):
        self.rows=[dict(uid=i,role='text_field',name=n,visible=True,enabled=True) for i,n in enumerate(['Title','Notes'],1)]
        self.calls=[]
        self.fault=None
        class Review:
            def __init__(r,s,cmd,*args):
                r.s=s
                r.row=next(row for row in s.controls() if row['name']==cmd.split()[1])
                r.before=(None,r.row,r.row)
            def apply(r,approved,wait):
                if self.fault=='stale':raise ValueError('stale')
                r.s.send_action(r.row)
                return 'verified'
        mock=patch('task_plan.action_loop.Review',Review)
        mock.start()
        self.addCleanup(mock.stop)
    def controls(self):return self.rows
    def send_action(self,row):
        self.calls.append(row['name'])
        if self.fault=='unknown':raise ValueError('unknown')
    def plan(self):return Task(self,'Set Title to Atlas and set Notes to Done')
    def test_defer(self):
        self.rows[0]['enabled']=False
        job=self.plan()
        self.assertIn('Notes',job.prepare())
        job.apply(True)
        self.rows[0]['enabled']=True
        job.prepare()
        job.apply(True)
        self.assertEqual(self.calls,['Notes','Title'])
    def test_order(self):
        self.rows[0]['enabled']=False
        with self.assertRaises(ValueError):Task(self,'set Title to Atlas then set Notes to Done').prepare()
    def test_cancel(self):
        job=self.plan()
        job.prepare()
        with self.assertRaises(ValueError):job.apply(False)
        with self.assertRaises(ValueError):job.prepare()
        self.assertFalse(self.calls)
    def test_replan(self):
        job=self.plan()
        job.prepare()
        job.apply(True)
        job.prepare()
        self.fault='stale'
        job.apply(True)
        self.assertEqual(job.replans,1)
        with self.assertRaises(ValueError):job.apply(True)
        self.fault=None
        job.prepare()
        job.apply(True)
        self.assertEqual(self.calls,['Title','Notes'])
    def test_no_retry(self):
        job=self.plan()
        job.prepare()
        self.fault='unknown'
        with self.assertRaises(ValueError):job.apply(True)
        with self.assertRaises(ValueError):job.prepare()
        self.assertEqual(self.calls,['Title'])
    def test_bound(self):
        job=self.plan()
        self.fault='stale'
        job.prepare()
        job.apply(True)
        job.prepare()
        with self.assertRaises(ValueError):job.apply(True)
        self.assertTrue(job.stopped)
    def test_duplicate(self):
        with self.assertRaises(ValueError):parse('set Title to X then edit title to Y')
    def test_ambiguous(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):self.plan().prepare()
    def test_negation(self):
        with self.assertRaises(ValueError):parse('set Title to X and do not press Apply')
    def test_button_last(self):
        with self.assertRaises(ValueError):parse('press Apply expect Status to Done then set Title to X')
    def test_toggle_role(self):
        with self.assertRaises(ValueError):Task(self,'turn Title on then set Notes to Done').prepare()
