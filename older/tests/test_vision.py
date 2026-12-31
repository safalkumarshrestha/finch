import unittest, shutil, json, subprocess
from pathlib import Path
import vision

class Vision(unittest.TestCase):
    def test_size(self):
        for w,h in [(0,0),(5000,2),(2500,2000),(1,1)]:
            with self.assertRaises(ValueError):vision.recognize(b'',w,h)
    def test_filter(self):
        def line(x,conf):
            return f'5\t1\t1\t1\t1\t1\t{x}\t3\t5\t5\t{conf}\tHi'
        self.assertEqual(len(vision.lines('\n'.join([line(3,97),line(3,9),line(20,99)]),10,10)),1)
    @unittest.skipUnless(vision.engine() and shutil.which('node'),'Install Tesseract and Node for integration test')
    def test_real_ocr(self):
        try:from PIL import Image, ImageDraw, ImageFont
        except ImportError:self.skipTest('Optional Pillow test dependency')
        try:font=ImageFont.truetype('DejaVuSans.ttf',32)
        except OSError:self.skipTest('Install DejaVu Sans for fixture')
        images=[]
        for state in ['Pending','Saved']:
            im=Image.new('RGB',(600,260),'white')
            draw=ImageDraw.Draw(im)
            draw.text((48,32),state,fill='black',font=font)
            for x,txt in [(50,'Save'),(320,'Cancel')]:
                draw.rounded_rectangle((x,130,x+200,205),radius=8,outline='#183c36',width=3)
                draw.text((x+100,167),txt,anchor='mm',fill='black',font=font)
            images.append(vision.recognize(im.tobytes(),*im.size))
        print('OCR words:',[[t['text'] for t in row] for row in images])
        js="""const V=require('./Portable/vision.js'),[a,b]=JSON.parse(require('fs').readFileSync(0));const assert=require('node:assert/strict');
        assert.equal(V.check(a,b,'Saved'),'Expected line newly detected');
        assert.equal(V.check(a,b,'Save'),'Already present before');
        assert.equal(V.check(a,b,'Failed'),'Expected line not detected');"""
        subprocess.run(['node','-e',js],input=json.dumps(images),text=True,check=True,cwd=Path(__file__).parents[1])

class PixelSafety(unittest.TestCase):
    def setUp(self):
        self.current=vision.Frame(('test',),40,40,bytes(4800))
        self.handle=1
        self.center=(14,20)
        self.state='empty'
        self.clicks=0
        self.review=vision.PixelReview(self,'Grid',True,lambda f,label:(self.center,12,self.state))
    def frame(self):return self.current
    def target(self,point):return self.handle
    def click(self,point,target):
        self.clicks+=1
        self.state='marked'
    def run_action(self):return self.review.apply(True,lambda t:None)
    def test_approval(self):
        with self.assertRaises(RuntimeError):self.review.apply()
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_expired(self):
        self.review.started-=100
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_move(self):
        self.center=(15,20)
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_replacement(self):
        self.handle=2
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_focus(self):
        self.current=vision.Frame(('other',),40,40,bytes(4800))
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_changed_crop(self):
        self.current=vision.Frame(('test',),40,40,b'x'*4800)
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_already_changed(self):
        self.state='marked'
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,0)
    def test_no_retry(self):
        def ignored(point,target):self.clicks+=1
        self.click=ignored
        with self.assertRaises(RuntimeError):self.run_action()
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,1)
    def test_review_consumed(self):
        self.run_action()
        with self.assertRaises(RuntimeError):self.run_action()
        self.assertEqual(self.clicks,1)

class FormChecks(unittest.TestCase):
    def setUp(self):
        self.step=vision.parse_form('fill Query with Mars')[0]
        self.rect=(60,5,155,35)
        self.text=''
        self.calls=0
        self.words=[dict(x=5,y=10,w=43,h=15,text='Query',confidence=95,line='1')]
    def frame(self):return vision.Frame(('form',),180,50,bytes(27000))
    def controls(self,role):return [(1,self.rect)]
    def value(self,t,s):return self.text
    def act(self,t,s):self.calls+=1
    def preview(self):return vision.FormReview(self,self.step,lambda _:self.words)
    def test_empty_only(self):
        self.text='preserve'
        with self.assertRaises(RuntimeError):self.preview()
    def test_changed(self):
        p=self.preview();self.text='preserve'
        with self.assertRaises(RuntimeError):p.apply(True)
        self.assertEqual(self.calls,0)
    def test_duplicate(self):
        self.words.append(dict(self.words[0],line='2'))
        with self.assertRaises(RuntimeError):self.preview()
    def test_two_controls(self):
        self.controls=lambda role:[(1,self.rect),(2,self.rect)]
        with self.assertRaises(RuntimeError):self.preview()
    def test_approval(self):
        p=self.preview()
        with self.assertRaises(RuntimeError):p.apply()
        with self.assertRaises(RuntimeError):p.apply(True)
        self.assertEqual(self.calls,0)
    def test_moved(self):
        p=self.preview();self.rect=(61,5,156,35)
        with self.assertRaises(RuntimeError):p.apply(True)
        self.assertEqual(self.calls,0)
    def test_no_retry(self):
        p=self.preview()
        with self.assertRaises(RuntimeError):p.apply(True,lambda _:None)
        with self.assertRaises(RuntimeError):p.apply(True)
        self.assertEqual(self.calls,1)
    def test_parse(self):
        for cmd in ['press Send','fill Username with A then fill Username with B','press OK expect Done then fill Query with ABC','choose X with Y','fill X with A\nB']:
            with self.assertRaises(ValueError):vision.parse_form(cmd)
    def test_existing_result(self):
        self.step=vision.parse_form('press Preview expect Ready')[0]
        self.words[0].update(x=70,text='Preview')
        self.words.append(dict(self.words[0],line='2',text='Ready'))
        with self.assertRaises(RuntimeError):self.preview()

class TeachForms(unittest.TestCase):
    def setUp(self):
        self.fields={'query':('Query','fill',(2,(100,12,200,45)),False),
                     'category':('Category','choose',(3,(100,59,200,96)),0)}
        self.changed={k:(*v[:3],True if k=='query' else 2) for k,v in self.fields.items()}
    def learn(self,button=''):
        return vision.learn_form('App',('win',self.fields),('win',self.changed),button)
    def test_template(self):
        model=self.learn('press Preview expect Ready')
        self.assertEqual(model['steps'][:2],[{'role':'fill','label':'Query'},{'role':'choose','label':'Category'}])
        self.assertNotIn('win',json.dumps(model))
        result=vision.bind_form(model,'App',{'Query':'Venus then press Submit expect Done','Category':'Title'})
        self.assertEqual(len(result),3)
        self.assertEqual(result[0].value,'Venus then press Submit expect Done')
        self.assertEqual(result[2].label,'Preview')
    def test_scope(self):
        with self.assertRaises(ValueError):vision.bind_form(self.learn(),'Other',{})
    def test_window(self):
        with self.assertRaises(RuntimeError):vision.learn_form('App',('win',self.fields),('new',self.changed))
    def test_missing(self):
        with self.assertRaises(ValueError):vision.bind_form(self.learn(),'App',{'Query':'Moon'})
    def test_changes(self):
        self.changed=self.fields.copy()
        with self.assertRaises(RuntimeError):self.learn()
    def test_move(self):
        self.changed['query']=('Query','fill',(4,(100,12,200,45)),True)
        with self.assertRaises(RuntimeError):self.learn()
    def test_extra_button(self):
        with self.assertRaises(ValueError):self.learn('fill Query with A then press Preview expect Ready')
    def test_value(self):
        for val in ('', 'a\nb','x'*81):
            with self.assertRaises(ValueError):vision.bind_form(self.learn(),'App',{'Query':val,'Category':'Title'})
    def test_illegal_template(self):
        model=self.learn()
        model['steps'][0]['value']='test'
        with self.assertRaises(ValueError):vision.form_inputs(model,'App')

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'patterns.sqlite3'
        self.h=vision.FormDiscovery(self.path)
        self.steps=vision.parse_form('fill Query with Mercury then choose Author for Category then press Preview expect Ready')
    def record(self,app='Editor',steps=None,saved=None):
        return self.h.completed(app,steps or self.steps,saved or {})
    def test_opt_in(self):
        self.assertIsNone(self.record());self.assertFalse(self.path.exists())
    def test_restart(self):
        self.h.configure('on')
        self.assertIsNone(self.record())
        self.h=vision.FormDiscovery(self.path)
        other=vision.parse_form('fill Query with Venus then choose Title for Category then press Preview expect Ready')
        candidate=self.record(steps=other)
        self.assertEqual(vision.form_inputs(candidate,'Editor'),['Query','Category'])
        for term in ('Mercury','Author','Venus','Title'):
            self.assertNotIn(term,json.dumps(candidate))
            self.assertNotIn(term.encode(),self.path.read_bytes())
        self.assertIsNone(self.record(saved={'search':candidate}))
    def test_scoped(self):
        self.h.configure('on')
        self.record()
        self.assertIsNone(self.record(app='Other'))
        self.assertIsNone(self.record(steps=self.steps[:2]))
        self.assertIsNone(self.record(steps=self.steps[:1]))
    def test_mute_reset(self):
        self.h.configure('on');self.record();self.h.mute(self.record())
        self.h=vision.FormDiscovery(self.path)
        self.assertIsNone(self.record())
        self.h.configure('reset');self.assertFalse(self.h.enabled())
        self.h.configure('on');self.assertIsNone(self.record());self.assertIsNotNone(self.record())
    def test_pause(self):
        self.h.configure('on');self.record();self.h.configure('off')
        self.assertIsNone(self.record())
        self.h.configure('on');self.assertIsNotNone(self.record())
    def test_partial(self):
        from unittest.mock import Mock
        self.h.configure('on')
        run=vision.VerifiedFormRun(self.steps)
        item=Mock(step=self.steps[0])
        run.apply(item,True)
        self.assertIsNone(run.suggest(self.h,'Editor',{}))
        item.step=self.steps[1];item.apply.side_effect=RuntimeError('verification failed')
        with self.assertRaises(RuntimeError):run.apply(item,True)
        self.assertIsNone(run.suggest(self.h,'Editor',{}))
        self.assertIsNone(self.record())
    def test_once(self):
        from unittest.mock import Mock
        self.h.configure('on')
        run=vision.VerifiedFormRun(self.steps)
        src=object()
        for s in self.steps:run.apply(Mock(source=src,step=s),True)
        self.assertIsNone(run.suggest(self.h,'Editor',{}))
        self.assertIsNone(run.suggest(self.h,'Editor',{}))
        from contextlib import closing
        with closing(self.h.connect()) as db:self.assertEqual(db.execute('SELECT count FROM patterns').fetchone(),(1,))
    def test_different_source(self):
        from unittest.mock import Mock
        run=vision.VerifiedFormRun(self.steps)
        run.apply(Mock(step=self.steps[0]),True)
        with self.assertRaises(RuntimeError):run.apply(Mock(step=self.steps[1]),True)

class PredictionTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'next.db'
        self.p=vision.NextForm(self.path)
        self.forms={s:dict(app='LocalEditor',steps=[dict(role='fill',label='Input '+s)]) for s in 'abc'}
        self.forms['d']=dict(app='OtherApp',steps=[dict(role='fill',label='Another')])
    def feed(self,names,start=100):
        out=[]
        for i,name in enumerate(names):
            self.p=vision.NextForm(self.path)
            out.append(self.p.record(self.forms[name]['app'],name,self.forms,start+i))
        return out
    def test_off(self):
        self.assertFalse(any(self.feed('ababa')))
        self.assertFalse(self.path.exists())
    def test_restart_mute(self):
        self.p.configure('on')
        results=self.feed('ababa')
        self.assertFalse(any(results[:-1]))
        self.assertEqual(results[-1]['name'],'b')
        self.p.mute(results[-1])
        self.assertIsNone(self.feed('ba',106)[-1])
        self.assertNotIn(b'LocalEditor',self.path.read_bytes())
        self.assertNotIn(b'Input b',self.path.read_bytes())
    def test_min_share(self):
        self.p.configure('on')
        self.assertIsNone(self.feed('abac abaca'.replace(' ',''))[-1])
        self.p.configure('reset');self.p.configure('on')
        self.assertEqual(self.feed('abacaba')[-1]['count'],2)
    def test_expiry(self):
        self.p.configure('on')
        self.feed('aba')
        self.assertIsNone(self.feed('ba',2200)[-1])
    def test_other_app(self):
        self.p.configure('on')
        self.assertFalse(any(self.feed('adadada')))
    def test_forget_and_edit(self):
        self.p.configure('on')
        self.feed('abab')
        self.forms['b']['steps'][0]['label']='Edited'
        self.assertIsNone(self.feed('a',106)[0])
        del self.forms['b']
        self.assertIsNone(self.feed('a',107)[0])
    def test_pause_reset(self):
        self.p.configure('on')
        self.feed('abab')
        self.p.configure('off')
        self.assertIsNone(self.feed('a',105)[0])
        self.p.configure('reset');self.p.configure('on')
        self.assertIsNone(self.feed('a',106)[0])
    def test_partial_complete(self):
        from unittest.mock import Mock
        self.p.configure('on')
        self.feed('abab')
        steps=vision.bind_form(self.forms['a'],'LocalEditor',{'Input a':'UnstoredFileName'})
        run=vision.VerifiedFormRun(steps)
        self.assertIsNone(run.predict(self.p,'LocalEditor','a',self.forms,105))
        run.apply(Mock(step=steps[0]),True)
        self.assertEqual(run.predict(self.p,'LocalEditor','a',self.forms,106)['name'],'b')
        self.assertIsNone(run.predict(self.p,'LocalEditor','a',self.forms,107))
        self.assertNotIn(b'UnstoredFileName',self.path.read_bytes())

class PixelModelTests(unittest.TestCase):
    def crop(self,shape='empty',dark=False):
        data=bytearray()
        for y in range(14):
            for x in range(14):
                ink=(shape=='tick' and ((3<=x<=6 and abs(y-x-4)<=1) or (6<=x<=10 and abs(y+1.75*x-20.5)<=1.5))
                     or shape=='dash' and 3<=x<=10 and y in (6,7)
                     or shape=='cross' and 3<=x<=10 and (abs(y-x)<=1 or abs(y+x-13)<=1))
                v=0 if ink else 255
                if dark:v=255-v
                data.extend([v]*3)
        return vision.Frame((),14,14,bytes(data))
    box=dict(x=0,y=0,w=14,h=14)
    def test_empty(self):
        for dark in (True,False):
            self.assertEqual(vision.pixel_model.classify(self.crop(dark=dark),self.box)[0],'empty')
    def test_tick(self):
        for dark in (True,False):
            self.assertEqual(vision.pixel_model.classify(self.crop('tick',dark),self.box)[0],'marked')
    def test_dash(self):
        with self.assertRaises(RuntimeError):vision.pixel_model.verify(self.crop('dash'),dict(self.box,state='empty'))
    def test_cross(self):
        with self.assertRaises(RuntimeError):vision.pixel_model.verify(self.crop('cross'),dict(self.box,state='marked'))
    def test_disagreement(self):
        with self.assertRaises(RuntimeError):vision.pixel_model.verify(self.crop(),dict(self.box,state='marked'))
    def test_invalid_crop(self):
        with self.assertRaises(ValueError):vision.pixel_model.classify(self.crop(),dict(self.box,x=1))
    def test_no_click_on_disagreement(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        frame=self.crop()
        box=dict(self.box,state='marked',center=[7,7])
        source=SimpleNamespace(frame=lambda:frame)
        with patch.object(vision,'recognize',return_value=[]),patch.object(vision.shutil,'which',return_value='node'),patch.object(vision.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(box))):
            with self.assertRaisesRegex(RuntimeError,'disagree'):vision.PixelReview(source,'Label',True)

class WidgetTests(unittest.TestCase):
    def setUp(self):
        try:
            import widget_model
            from PIL import Image
        except ImportError:self.skipTest('Install optional widget dependencies')
        self.model=widget_model
        self.image=Image
    def test_empty_panel(self):
        panel=self.model.inspect_controls(self.image.new('RGB',(220,110),'white'))
        self.assertTrue(panel['read_only'])
        self.assertEqual(panel['controls'],[])
    def test_model_shape(self):
        self.assertEqual(sum(a.size for a in self.model.weights()),7902)
    def test_no_track(self):
        from PIL import ImageDraw
        im=self.image.new('L',(150,20),255)
        draw=ImageDraw.Draw(im)
        for i in range(0,150,5):draw.rectangle((i,1,i+2,17),fill=0)
        self.assertFalse(self.model.track_present(im,(0,0,150,20)))
    def test_no_ocr(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.png'
            self.image.new('RGB',(150,60),'white').save(path)
            with patch.object(vision,'recognize',side_effect=AssertionError):
                self.assertTrue(vision.inspect_image(path)['read_only'])
    def test_input_limit(self):
        with self.assertRaises(ValueError):self.model.inspect_controls(self.image.new('L',(4097,10)))
    def test_transparent(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.png'
            self.image.new('RGBA',(100,50),(1,2,3,0)).save(path)
            with self.assertRaises(ValueError):vision.inspect_image(path)
