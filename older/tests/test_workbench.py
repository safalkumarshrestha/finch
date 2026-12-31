from pathlib import Path
import unittest,tempfile
from unittest.mock import patch
from datetime import date
import workbench as w
from tests.test_controls import View
from Native.controls import observe_settings,demonstration,interpret,replay,Stop

class NativeLearning(unittest.TestCase):
    def test_transfer(self):
        view=View();original=observe_settings(view)
        view.values['Show grid']=True
        goal=demonstration(original,observe_settings(view))
        self.assertEqual(len(goal['goals']),1)
        view.values={'Show tips':True,'Show grid':False}
        replay(view,goal,lambda _:None,lambda _:None)
        self.assertTrue(view.values['Show grid'])
        self.assertEqual(view.calls,['Show grid'])
        goal=interpret(observe_settings(view),'turn off tips; on grid')
        replay(view,goal,lambda _:None,lambda _:None)
        self.assertEqual(view.calls,['Show grid','Show tips'])
    def test_identity(self):
        v=View();base=observe_settings(v)
        for command in ('off show','on never grid','off Print','on grid; off grid'):
            with self.assertRaises(Stop):interpret(base,command)
        with self.assertRaises(Stop):demonstration(base,base)
        v.values['Show grid']=True
        with self.assertRaises(Stop):demonstration(base,('other',observe_settings(v)[1]))
        v.duplicate=True
        with self.assertRaises(Stop):observe_settings(v)
        self.assertEqual(v.calls,[])

class Reports(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(w.last_month(date(2026,1,1)),'2025-12')
        with self.assertRaises(ValueError):w.plan(['execute'])
        with self.assertRaises(ValueError):w.plan(['chart'],True)
        self.assertEqual(w.plan(['brief']),['mapping','summary','brief','verify'])
        for amount in ['NaN','1.234','1,000','-','1e4','=A1']:
            with self.assertRaises(ValueError):w.money(amount)
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'in.csv'
            path.write_text('Name,Ref,Day,Fee,Vendor\nTravel,12,2026-11-01,12.30,Acme\nTravel,13,2026-11-03,-1,Acme\n')
            h,r=w.read_table(path);memory={}
            self.assertIn(None,w.infer(h,r,memory))
            w.learn(memory,h,(2,0,3))
            self.assertNotIn('Acme',str(memory))
            self.assertEqual(w.infer(h,r,memory),(2,0,3))
            s=w.summarize((h,r),(2,0,3),'2026-11')
            with patch('workbench.nano_write',side_effect=RuntimeError('interrupted')):
                with self.assertRaises(RuntimeError):w.publish(d,s,['brief'],True)
            self.assertEqual(list(Path(d).iterdir()),[path])
            self.assertIn('11.30',(w.publish(d,s,['brief'])[0]/'report.txt').read_text())
            with self.assertRaises(ValueError):w.summarize((h,r),(2,0,3),'2025-11')
            with self.assertRaises(ValueError):w.summarize((h,r),(2,0,0),'2026-11')
