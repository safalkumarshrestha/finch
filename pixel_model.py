"""Local checkbox state verifier. Requires a square from the existing locator."""
from functools import lru_cache
from pathlib import Path
import math,json

@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('pixel_weights.json').read_text())

def features(frame,box):
    x,y,d=box['x'],box['y'],box['w']
    if (not 9<=d<=72 or box['h']!=d or min(x,y)<0 or x+d>frame.width or y+d>frame.height
            or len(frame.rgb)!=frame.width*frame.height*3):
        raise ValueError('Invalid checkbox crop.')
    # Sample a centered 10x10 grid inside the border, independent of display scale.
    points=[int((i+2.5)*d/14) for i in range(10)]
    gray=[]
    for dy in points:
        for dx in points:
            k=3*((y+dy)*frame.width+x+dx)
            r,g,b=frame.rgb[k:k+3]
            gray.append((77*r+150*g+29*b)>>8)
    background=sorted(gray)[50]
    return [abs(v-background)/255 for v in gray]

def classify(frame,box):
    x=features(frame,box)
    a,b,c,d=weights()
    def dense(x,w,b):
        return [bias+sum(v*t for v,t in zip(x,col)) for bias,col in zip(b,zip(*w))]
    h=[math.tanh(v) for v in dense(x,a,b)]
    logits=dense(h,c,d)
    k=max(range(3),key=logits.__getitem__)
    score=1/sum(math.exp(v-logits[k]) for v in logits)
    return (('empty','marked','uncertain')[k] if score>=.95 else 'uncertain'),score

def verify(frame,box):
    state,score=classify(frame,box)
    if state=='uncertain' or state!=box['state']:
        raise RuntimeError('Visual checks disagree or are uncertain. Inspect the checkbox manually.')
    return score
