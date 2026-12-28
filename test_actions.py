from unittest import TestCase
from unittest.mock import patch
import action_loop

class Tests(TestCase):
    def setUp(self):
        try:from PIL import Image
        except ImportError:self.skipTest('Requires Pillow')
        self.img=Image.new('RGB',(200,60),'white')
        self.row=dict(uid=1,name='Name',role='text_field',visible=True,enabled=True,box=[80,10,100,30])
        self.state='Old'
        self.limits=False
        self.calls=0
        self.frozen=False
        self.stuck=False
        def observe(im):
            return (dict(width=200,height=60,controls=[dict(self.row,score=.99)]),
                    [dict(x=5,y=18,w=50,h=15,text='Name',confidence=95,line=1)])
        mock=patch('fusion.observe',observe)
        mock.start()
        self.addCleanup(mock.stop)
    def controls(self):return [self.row.copy()]
    def image(self):return self.img.copy()
    def read(self,target):return self.state,self.limits
    def send_action(self,verb,target,value):
        self.calls+=1
        if not self.stuck:self.state=value
        if not self.frozen:self.img.putpixel((100,20),(0,0,0))
    def review(self):return action_loop.Review(self,'edit Name to New')
    def test_success(self):
        review=self.review()
        review.apply(True,lambda _:None)
        with self.assertRaises(ValueError):review.apply(True)
        self.assertEqual(self.calls,1)
    def test_skip(self):
        self.state='New'
        self.review().apply(True)
        self.assertFalse(self.calls)
    def test_readonly(self):
        self.limits=True
        with self.assertRaises(ValueError):self.review()
    def test_replaced(self):
        r=self.review()
        self.row['uid']=2
        with self.assertRaises(ValueError):r.apply(True)
        self.assertFalse(self.calls)
    def test_cancel(self):
        with self.assertRaises(ValueError):self.review().apply()
        self.assertFalse(self.calls)
    def test_pixels(self):
        self.frozen=True
        with self.assertRaisesRegex(ValueError,'pixels'):self.review().apply(True,lambda _:None)
        self.assertEqual(self.calls,1)
    def test_timeout(self):
        self.stuck=True
        with self.assertRaisesRegex(ValueError,'Timed out'):self.review().apply(True,lambda _:None)
        self.assertEqual(self.calls,1)
    def test_bounds(self):
        self.row['role']='slider'
        self.state,self.limits=3,(0,10)
        with self.assertRaisesRegex(ValueError,'range'):action_loop.Review(self,'adjust Name to 11')
    def test_duplicate(self):
        self.row['role']='dropdown'
        self.limits=('Old','New','New')
        with self.assertRaisesRegex(ValueError,'one exact'):action_loop.Review(self,'select Name to New')
    def test_button_needs_result(self):
        with self.assertRaises(ValueError):action_loop.parse('press Apply')
    def test_unsafe_value(self):
        with self.assertRaises(ValueError):action_loop.parse('edit Name to A\nB')
