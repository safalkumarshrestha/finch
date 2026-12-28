"""Offline synthetic trainer. NumPy is only needed for retraining."""
import numpy as np
import json
from pathlib import Path

def dataset(seed,n):
    rng=np.random.default_rng(seed)
    y,x=np.mgrid[2:12,2:12].reshape(2,1,100)
    def uniform(a,b):return rng.uniform(a,b,(n,1))
    x=x+uniform(-.7,.7)
    y=y+uniform(-.7,.7)
    width=uniform(.52,1.15)
    def line(a,b,c,d):
        t=np.clip(((x-a)*(c-a)+(y-b)*(d-b))/((c-a)**2+(d-b)**2),0,1)
        dist=np.hypot(x-a-t*(c-a),y-b-t*(d-b))
        return np.clip(width+.5-dist,0,1)
    cx=uniform(5,6.8);cy=uniform(8,10.6)
    tick=np.maximum(line(3,uniform(5,7),cx,cy),line(cx,cy,uniform(9,11),uniform(2.5,4.5)))
    dash=line(3,6.5,10,6.5)
    cross=np.maximum(line(3,3,10,10),line(10,3,3,10))
    dot=np.clip(uniform(1.7,3.6)-np.hypot(x-6.5,y-6.5),0,1)
    cases=[tick*0,tick*0,tick*0,tick,tick,tick,dash,cross,dot,line(3,10,10,3)]
    choices=rng.integers(len(cases),size=n)
    signal=np.stack(cases)[choices,np.arange(n)]
    raw=signal*uniform(.48,1)+rng.normal(size=signal.shape)*uniform(0,.028)
    features=np.abs(raw-np.sort(raw,axis=1)[:,50:51]).clip(0,1)
    return features,np.minimum(choices//3,2)

def train():
    rng=np.random.default_rng(325)
    x,y=dataset(326,6000)
    a=rng.normal(0,.13,(100,12));b=np.zeros(12)
    c=rng.normal(0,.25,(12,3));d=np.zeros(3)
    for _ in range(45):
        for ids in np.array_split(rng.permutation(len(x)),100):
            z=x[ids];h=np.tanh(z@a+b)
            p=np.exp(h@c+d)
            delta=(p/p.sum(1,keepdims=True)-np.eye(3)[y[ids]])/len(ids)
            grad=(delta@c.T)*(1-h*h)
            a-=.16*z.T@grad;b-=.16*grad.sum(0)
            c-=.16*h.T@delta;d-=.16*delta.sum(0)
    params=[w.round(6) for w in (a,b,c,d)]
    Path(__file__).with_name('pixel_weights.json').write_text(json.dumps([w.tolist() for w in params]))
    return params

def evaluate(params):
    a,b,c,d=map(np.asarray,params)
    x,y=dataset(327,2000)
    p=np.exp(np.tanh(x@a+b)@c+d)
    p/=p.sum(1,keepdims=True)
    out=np.where(p.max(1)>=.95,p.argmax(1),2)
    matrix=np.zeros((3,3),int)
    np.add.at(matrix,(y,out),1)
    return dict(parameters=sum(w.size for w in (a,b,c,d)),samples=len(y),
                order=['empty','marked','uncertain'],actual_rows_predicted_columns=matrix.tolist())

if __name__=='__main__':print(json.dumps(evaluate(train()),indent=2))
