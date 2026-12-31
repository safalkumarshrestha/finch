from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import switch_loop
from Native.controls import TimingPolicy

class SwitchTests(TestCase):
    app='fixture'
    def setUp(self):
        try:from PIL import Image,ImageOps
        except ImportError:self.skipTest('Pillow unavailable')
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.policy=TimingPolicy(Path(tmp.name)/'timing.json')
        self.policy.enabled=True
        self.row=dict(role='toggle',name='Notifications',enabled=True,visible=True,box=[188,236,52,26],state=False,uid='switch1')
        with Image.open(Path(__file__).parents[1]/'example-panel'/'panel.png') as img:self.on=img.convert('RGB')
        self.off=self.on.copy()
        self.off.paste(ImageOps.mirror(self.on.crop((188,236,240,262))),(188,236))
        self.clicks=0
        self.delay=0
        self.focus=True
        self.frozen=False
        self.waits=0
        words=[dict(text='Notifications',x=16,y=245,w=98,h=12,confidence=96,line='1')]
        visual=dict(width=500,height=300,controls=[dict(role='toggle',box=[188,236,52,26],score=.98)])
        mock=patch('fusion.observe',return_value=(visual,words))
        mock.start()
        self.addCleanup(mock.stop)
    def image(self):
        return self.on if self.row['state'] and not self.frozen else self.off
    def controls(self):
        if not self.focus:raise ValueError('Focus lost')
        return [self.row.copy()]
    def send(self,target):
        self.clicks+=1
        if not self.delay:self.row['state']=True
    def wait(self,seconds):
        self.waits+=1
        if self.waits==self.delay:self.row['state']=True
    def review(self,wanted=True):
        return switch_loop.Review(self,'Notifications',wanted,policy=self.policy)
    def test_delayed_success(self):
        self.delay=4
        review=self.review()
        review.apply(True,self.wait)
        self.assertEqual((self.clicks,self.waits),(1,5))
        self.assertEqual(TimingPolicy(self.policy.path).rows,self.policy.rows)
        with self.assertRaisesRegex(ValueError,'consumed'):review.apply(True,self.wait)
    def test_timeout(self):
        self.delay=50
        with self.assertRaisesRegex(ValueError,'No retry'):self.review().apply(True,self.wait)
        self.assertEqual(self.clicks,1)
        self.assertEqual(next(iter(self.policy.rows.values()))[0],[1,2000])
    def test_noop(self):
        self.review(False).apply(True,self.wait)
        self.assertFalse(self.clicks or self.policy.rows)
    def test_decline(self):
        with self.assertRaises(ValueError):self.review().apply(False,self.wait)
        self.assertFalse(self.clicks)
    def test_expired(self):
        review=self.review()
        review.started-=95
        with self.assertRaises(ValueError):review.apply(True,self.wait)
        self.assertFalse(self.clicks)
    def test_target_changed(self):
        review=self.review()
        self.row['uid']='new'
        with self.assertRaises(ValueError):review.apply(True,self.wait)
        self.assertFalse(self.clicks)
    def test_stale(self):
        review=self.review()
        self.off.putpixel((3,3),(255,0,0))
        with self.assertRaises(ValueError):review.apply(True,self.wait)
        self.assertFalse(self.clicks)
    def test_focus(self):
        with self.assertRaisesRegex(ValueError,'Focus lost'):self.review().apply(True,lambda _:setattr(self,'focus',False))
        self.assertEqual(self.clicks,1)
        self.assertFalse(self.policy.rows)
    def test_revert(self):
        def revert(seconds):
            self.wait(seconds)
            if self.waits==2:self.row['state']=False
        with self.assertRaisesRegex(ValueError,'reverted'):self.review().apply(True,revert)
        self.assertEqual(self.clicks,1)
        self.assertFalse(self.policy.rows)
    def test_stale_visual(self):
        self.frozen=True
        with self.assertRaisesRegex(ValueError,'disagree'):self.review().apply(True,self.wait)
        self.assertEqual(self.clicks,1)
        self.assertFalse(self.policy.rows)
    def test_learning_off(self):
        self.policy.enabled=False
        self.review().apply(True,self.wait)
        self.assertFalse(self.policy.path.exists())

    def test_delayed_visual(self):
        self.frozen=True
        def animation(seconds):
            self.wait(seconds)
            if self.waits==4:self.frozen=False
        self.review().apply(True,animation)
        self.assertEqual((self.clicks,self.waits),(1,4))
        self.assertTrue(self.policy.rows)
