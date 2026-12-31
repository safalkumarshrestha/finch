"""Generate synthetic widget crops and fit a compact neural classifier."""
import random,json
import numpy as np
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from widget_model import features,ROLES,predict,weights

def draw(r,k):
    h=r.randint(19,43)
    w=int(h*r.uniform(*[(2.1,6),(3,10),(3,9),(5,19),(1.55,2.35),(1.5,10)][k]))
    im=Image.new('L',(w,h),240)
    d=ImageDraw.Draw(im)
    ink=r.randint(0,82);edge=r.randint(91,201)
    if k in (0,1,2):
        fill=r.randint(215,255) if k else r.choice([r.randint(182,250),r.randint(35,130)])
        if fill<150:ink=255
        d.rounded_rectangle((0,0,w-1,h-1),r.randint(0,5),fill,edge,r.choice([1,1,2]))
        try:font=ImageFont.truetype('DejaVuSans.ttf',int(h*r.uniform(.34,.57)))
        except OSError:font=ImageFont.load_default()
        text=r.choice(['Apply','Save','Open','OK','Back','Cancel']) if not k else r.choice(['Zoom','Blue','Text','UTC','Name','Home','12345','A'])
        if not (k==1 and r.random()<.35):
            d.text((w//2 if not k else r.randint(3,9),h//2),text,fill=ink,font=font,anchor='mm' if not k else 'lm')
        if k==2:
            x=w-r.randint(8,15);y=h//2;t=r.randint(3,6)
            if r.random()<.55:d.line((x-10,2,x-10,h-3),edge)
            d.polygon([(x-t,y-2),(x+t,y-2),(x,y+t-2)],fill=ink)
    elif k==3:
        x=r.randint(0,w-h);t=r.randint(2,max(3,h//5))
        d.rectangle((0,h//2-t,w-1,h//2+t),191,edge)
        d.rectangle((0,h//2-t,x+h//2,h//2+t),r.randint(50,185))
        d.ellipse((x,0,x+h-1,h-1),r.choice([245,ink,145]),edge,width=r.randint(1,2))
    elif k==4:
        d.rounded_rectangle((0,0,w-1,h-1),h//2,r.randint(45,190))
        x=r.choice([0,w-h]);p=r.randint(2,4)
        d.ellipse((x+p,p,x+h-1-p,h-1-p),250)
    else:
        if r.random()<.55:
            for i in range(0,w,6):d.rectangle((i,r.randint(0,h//2),i+2,h-2),ink)
        else:d.rectangle((0,0,w-1,h-1),fill=ink)
    return ImageOps.invert(im) if r.random()<.4 else im

def dataset(seed,n):
    r=random.Random(seed)
    return np.stack([features(draw(r,i%6)) for i in range(n)]),np.arange(n)%6

def train():
    rng=np.random.default_rng(327)
    x,y=dataset(327,4800)
    a=rng.normal(0,.07,(322,24));b=np.zeros(24)
    c=rng.normal(0,.2,(24,6));d=np.zeros(6)
    for epoch in range(55):
        for ids in np.array_split(rng.permutation(len(x)),80):
            z=x[ids];h=np.tanh(z@a+b)
            p=predict(z,(a,b,c,d))
            delta=(p-np.eye(6)[y[ids]])/len(ids)
            grad=(delta@c.T)*(1-h*h)
            a-=.13*z.T@grad;b-=.13*grad.sum(0)
            c-=.13*h.T@delta;d-=.13*delta.sum(0)
    np.savez_compressed(Path(__file__).with_name('widget_weights.npz'),**{k:v.astype('f') for k,v in zip('abcd',(a,b,c,d))})

def evaluate():
    x,y=dataset(328,1200)
    params=weights()
    p=predict(x,params)
    pred=np.where(p.max(1)>=.9,p.argmax(1),5)
    matrix=np.zeros((6,6),int)
    np.add.at(matrix,(y,pred),1)
    return dict(parameters=sum(w.size for w in params),samples=len(y),order=ROLES,actual_rows_predicted_columns=matrix.tolist())

if __name__=='__main__':
    train()
    print(json.dumps(evaluate()))
