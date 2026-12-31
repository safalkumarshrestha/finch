"""Optional image-based benchmark with real font rendering and the Portable detector."""
from pathlib import Path
import subprocess,unittest,shutil

class VisualTargets(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_rendered(self):
        try:
            from PIL import Image,ImageDraw,ImageFont
            ImageFont.truetype('DejaVuSans.ttf',34)
        except (ImportError,OSError):
            self.skipTest('Optional Pillow and DejaVu Sans required')
        frames=[]
        for scale in (1,.9,1.15):
            for dark in (False,True):
                for swap in (False,True):
                    fg,bg=('white','black') if dark else ('black','white')
                    img=Image.new('RGBA',(720,300),bg)
                    d=ImageDraw.Draw(img)
                    font=ImageFont.truetype('DejaVuSans.ttf',round(36*scale))
                    w,h=round(230*scale),round(84*scale)
                    for i,x in enumerate([46,390]):
                        d.rectangle((x,150,x+w,150+h),outline=fg,width=3)
                        d.text((x+w/2,204),('Save','Cancel')[i^swap],anchor='ms',font=font,fill=fg)
                    frames.append(img.tobytes())
        js="""const V=require('./Portable/vision'),mem=V.targetMemory(),data=require('fs').readFileSync(0);
        let correct=0;
        for(let i=0;i<12;i++){
          const size=720*300*4,img={width:720,height:300,data:data.subarray(i*size,(i+1)*size)};
          const items=V.fuse(V.frames(img),[],[]),f=items.map(b=>V.describe(img,b));
          if(!i){mem.teach(f[0],true);continue}
          const r=mem.rank(items,f);
          if(r.pick===(i%2))correct++;
          else console.log(i,r);
          if(r.pick!==null&&r.pick!==i%2)throw Error("Wrong match");
        }
        console.log('Rendered target matches',correct,'/ 11');
        if(correct<9)throw Error("Too many missed matches");"""
        subprocess.run(['node','-e',js],cwd=Path(__file__).parents[1],input=b''.join(frames),check=True)
