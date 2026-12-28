from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import fusion
from Native.control_match import Corrections

class FusionTests(TestCase):
    def setUp(self):
        self.visual=dict(width=400,height=200,controls=[dict(box=[160,20,60,30],role='toggle',score=.98)])
        self.controls=[dict(name='Notifications',role='toggle',visible=True,enabled=True,box=[160,20,60,30])]
        self.words=[dict(line='a',text='Notifications',x=10,y=25,w=100,h=18,confidence=91)]
        self.personal=Corrections([['Alerts','Notifications',True]])
    def run_it(self):
        return fusion.propose('toggle Alerts',self.visual,self.words,self.controls,self.personal)
    def test_correction(self):
        self.assertEqual(self.run_it()['label_match'],'personal correction')
        self.assertTrue(self.run_it()['read_only'])
    def test_no_correction(self):
        with self.assertRaises(ValueError):fusion.propose('toggle Alerts',self.visual,self.words,self.controls)
    def test_block(self):
        self.personal=Corrections([['Alerts','Notifications',False]])
        with self.assertRaises(ValueError):self.run_it()
    def test_changed_text(self):
        self.words[0]['text']='Alerts'
        with self.assertRaisesRegex(ValueError,'disagree'):self.run_it()
    def test_low_text(self):
        self.words[0]['confidence']=74
        with self.assertRaises(ValueError):self.run_it()
    def test_low_visual(self):
        self.visual['controls'][0]['score']=.81
        with self.assertRaises(ValueError):self.run_it()
    def test_wrong_role(self):
        self.visual['controls'][0]['role']='button'
        with self.assertRaises(ValueError):self.run_it()
    def test_wrong_position(self):
        self.controls[0]['box'][1]=80
        with self.assertRaises(ValueError):self.run_it()
    def test_disabled(self):
        self.controls[0]['enabled']=False
        with self.assertRaises(ValueError):self.run_it()
    def test_hidden(self):
        self.controls[0]['visible']=False
        with self.assertRaises(ValueError):self.run_it()
    def test_duplicate(self):
        self.controls.append(dict(self.controls[0],name='Alerts',box=[160,80,60,30]))
        with self.assertRaises(ValueError):self.run_it()
    def test_overlap(self):
        self.controls.append(dict(self.controls[0],name='Other'))
        with self.assertRaises(ValueError):self.run_it()
    def test_duplicate_ocr(self):
        self.words.append(dict(self.words[0],line='b'))
        with self.assertRaises(ValueError):self.run_it()
    def test_foreign_snapshot(self):
        image=SimpleNamespace(size=(400,200),tobytes=lambda:b'other')
        with self.assertRaisesRegex(ValueError,'snapshot'):
            fusion.inspect_file(image,dict(size=[400,200],rgb_sha256='bad'),'toggle Alerts')
    def test_invalid_position(self):
        self.controls[0]['box'][0]=-1
        with self.assertRaises(ValueError):self.run_it()
    def test_no_value_exposure(self):
        self.words.append(dict(self.words[0],line='b',x=163,w=45,text='secret'))
        self.controls[0]['role']=self.visual['controls'][0]['role']='text_field'
        self.assertNotIn('secret',str(fusion.propose('edit Notifications',self.visual,self.words,self.controls)))
    def test_live_drift(self):
        try:import PIL
        except ImportError:self.skipTest('Install Pillow')
        from vision import Frame
        first=Frame((),400,200,bytes(240000))
        second=Frame((),400,200,bytes([1])*240000)
        frames=iter([first,second])
        with patch.object(fusion,'inventory',return_value=self.controls),patch.object(fusion,'observe',return_value=(self.visual,self.words)):
            with self.assertRaisesRegex(ValueError,'changed'):
                fusion.live(SimpleNamespace(frame=lambda:next(frames)),None,'toggle Alerts',self.personal)
    def test_password(self):
        root=SimpleNamespace(element_info=SimpleNamespace(element=SimpleNamespace(CurrentIsPassword=True)))
        with self.assertRaisesRegex(ValueError,'Password'):
            fusion.inventory(SimpleNamespace(focus=lambda:root,h=1),SimpleNamespace(h=1,geometry=lambda:(0,0,400,200),origin=(0,0,400,200)))
