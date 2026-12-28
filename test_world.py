from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from world import World,Monitor,key

class WorldTests(TestCase):
    app='test-panel'
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.model=World(Path(tmp.name)/'test.db')
        self.model.configure('on')
        self.rows=[dict(uid=i,enabled=True,visible=True,role='slider',name=n) for i,n in enumerate(['Alpha','Beta','Gamma'])]
        self.ready=[(None,row,'adjust') for row in self.rows]
        self.values=[10,20,30]
        self.monitor=Monitor(self.model,self)
        for row in self.rows:self.monitor.track(row)
    def controls(self):return self.rows
    def read(self,row):return self.values[row['uid']],(0,100)
    def order(self):return self.model.order(self.app,self.ready,0)[0]
    def test_retain(self):
        self.monitor.begin()
        self.values=[2,45,30]
        self.monitor.end(self.rows[1],True,45)
        self.model=World(self.model.path)
        self.assertEqual(self.order(),1)
        self.assertNotIn(b'Alpha',self.model.path.read_bytes())
    def test_chain(self):
        a,b,c=self.rows
        self.model.record([(key(self.app,c,b),1),(key(self.app,b,a),1)])
        self.assertEqual(self.order(),2)
    def test_isolation(self):
        self.model.record([(key('other',self.rows[2],self.rows[0]),1)])
        self.assertEqual(self.order(),0)
    def test_reset(self):
        self.model.record([(key(self.app,self.rows[2],self.rows[0]),1)])
        self.model.configure('reset')
        self.model.configure('on')
        self.assertFalse(self.model.rows)
    def test_noop(self):
        self.monitor.begin()
        self.monitor.end(self.rows[0],False,10)
        self.assertFalse(self.model.rows)
    def test_detect_loss(self):
        self.monitor.begin()
        self.monitor.end(self.rows[0],False,10)
        self.monitor.begin()
        self.values=[1,2,30]
        with self.assertRaisesRegex(ValueError,'Earlier goal changed'):self.monitor.end(self.rows[1],True,2)
        self.assertEqual(self.order(),1)
    def test_drift(self):
        self.monitor.begin()
        self.monitor.end(self.rows[0],False,10)
        self.values[0]=9
        with self.assertRaisesRegex(ValueError,'Earlier goal changed'):self.monitor.begin()
        self.assertFalse(self.model.rows)
    def test_off(self):
        self.model.configure('off')
        self.model.record([(key(self.app,self.rows[2],self.rows[0]),1)])
        self.assertFalse(self.model.rows)
    def test_barrier(self):
        self.model.record([(key(self.app,self.rows[2],self.rows[0]),1)])
        self.assertEqual(self.model.order(self.app,self.ready[:1],0),(0,''))
