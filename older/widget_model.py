"""Read-only candidates from local image pixels. No UI access."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

ROLES=('button','text_field','dropdown','slider','toggle','other')
def features(im):
    gray=np.asarray(im.convert('L'),dtype=np.float32)
    height,width=gray.shape
    mid=np.median(gray[height//5:-height//5,width//5:-width//5])
    def shrink(a):
        return np.asarray(Image.fromarray(a).resize((20,8),Image.Resampling.BOX)).ravel()
    delta=np.abs(gray-mid)
    edge=ndimage.maximum_filter(gray,3)-ndimage.minimum_filter(gray,3)
    return np.r_[shrink(np.minimum(delta/100,1)),shrink(np.minimum(edge/120,1)),
                 min(width/height,15)/5, min(height,60)/30]

def candidates(im):
    data=np.asarray(im.convert('L'))
    # Link the two sides of abrupt transitions, including narrow slider tracks.
    edges=np.zeros_like(data,bool)
    for axis in (0,1):
        hit=np.abs(np.diff(data.astype(np.int16),axis=axis))>=18
        if axis==0:
            edges[1:]|=hit;edges[:-1]|=hit
        else:
            edges[:,1:]|=hit;edges[:,:-1]|=hit
    labels,n=ndimage.label(edges,np.ones((3,3)))
    if n>30000:raise ValueError('Too many edges. Crop to a smaller panel.')
    boxes=[]
    for sy,sx in ndimage.find_objects(labels):
        x,y=sx.start+1,sy.start+1
        w,h=sx.stop-x-1,sy.stop-y-1
        if 10<=h<=150 and 24<=w<=1000 and 1.4<=w/h<=32:
            boxes.append((x,y,w,h))
            if len(boxes)>600:raise ValueError('Too many candidates. Crop to a smaller panel.')
    # Suppress text and icons enclosed by a control-sized boundary.
    kept=[]
    for x,y,w,h in sorted(boxes,key=lambda r:-r[2]*r[3]):
        if any(x>=a-2 and y>=b-2 and x+w<=a+u+2 and y+h<=b+v+2
               and h>=v*.25 for a,b,u,v in kept):continue
        kept.append((x,y,w,h))
    return sorted(kept,key=lambda b:(b[1],b[0]))

def weights():
    with np.load(Path(__file__).with_name('widget_weights.npz'),allow_pickle=False) as z:
        return [z[k] for k in ('a','b','c','d')]

def predict(x,params):
    a,b,c,d=params
    logits=np.tanh(x@a+b)@c+d
    p=np.exp(logits-logits.max(axis=-1,keepdims=True))
    return p/p.sum(axis=-1,keepdims=True)

def track_present(im,box):
    # A horizontal slider needs a long, nearly continuous track edge.
    x,y,w,h=box
    if w<4*h:return False
    patch=np.asarray(im.crop((x,y,x+w,y+h)).convert('L'),dtype=np.int16)
    edges=np.abs(np.diff(patch,axis=0))>=14
    for row in edges[edges.mean(axis=1)>=.55]:
        # Require a contiguous segment on at least one side of the thumb.
        transitions=np.flatnonzero(np.diff(np.r_[False,row,False]))
        if np.max(transitions[1::2]-transitions[::2])>=.3*w:return True
    return False

def inspect_controls(im):
    if max(im.size)>4096 or im.width*im.height>4000000:raise ValueError('Image too large.')
    boxes=candidates(im)
    result=dict(read_only=True,width=im.width,height=im.height,controls=[],skipped=0)
    if not boxes:return result
    features_batch=np.array([features(im.crop((x,y,x+w,y+h))) for x,y,w,h in boxes])
    for box,p in zip(boxes,predict(features_batch,weights())):
        k=int(p.argmax())
        if k==5 or p[k]<.90 or (k==3 and not track_present(im,box)):
            result['skipped']+=1
            continue
        result['controls'].append(dict(role=ROLES[k],box=list(box),score=round(float(p[k]),4)))
    return result
