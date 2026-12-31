import unittest
from Native.inspect_app import capture
class Fake:
    platform='Windows'
    def focus(self):return 0
    def current(self,w):return True
    def children(self,w):return [1,2,3,4,5] if w==0 else []
    def role(self,w):return ['Window','Button','Edit','Document','CheckBox','Button'][w]
    def visible(self,w):return w!=5
    def enabled(self,w):return w!=4
    def key(self,w):return str(w)
    def label(self,w):return {1:'Choose',4:'Preview'}[w]
class NativeTest(unittest.TestCase):
    def test_access(self):
        result=capture(Fake())
        self.assertEqual([c['name'] for c in result['controls']],['Choose','Preview'])
        self.assertFalse(result['controls'][1]['enabled'])
    def test_switch(self):
        f=Fake()
        f.current=lambda w:False
        with self.assertRaises(RuntimeError):capture(f)
    def test_empty(self):
        f=Fake()
        f.visible=lambda w:False
        with self.assertRaises(RuntimeError):capture(f)
    def test_bound(self):
        f=Fake()
        f.children=lambda w:[1,1]
        self.assertEqual(len(capture(f)['controls']),150)
