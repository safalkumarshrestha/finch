"""Small supervised sequence predictor constrained to approved, completed histories."""
import hashlib,json,re
from task_plan import parse
from Native.controls import save

def words(text):
    if not isinstance(text,str) or len(text)>80 or not re.fullmatch('[a-zA-Z ]+',text):
        raise ValueError('Use a short English task name.')
    w=text.lower().split()
    if w[:1]==['please']:w=w[1:]
    if not 2<=len(w)<=6 or len(set(w))!=len(w) or set(w)&set('without never not no avoid stop cancel with instead except dont reset forget then and or'.split()):
        raise ValueError('Use two to six distinct positive words.')
    return tuple(sorted(w))

def scope(app):return hashlib.sha256(app.encode()).hexdigest()

def sample(job,cue):
    if job.pending or job.stopped or not job.trace or not any(row[-1] for row in job.trace):
        raise ValueError('Complete a task with a verified change first.')
    words(cue)
    steps=[[group,op,label] for group,op,label,changed in job.trace]
    if any(op=='press' for _,op,_ in steps):raise ValueError('Buttons cannot be learned.')
    return dict(app=scope(job.source.app),cue=cue,steps=steps)

def load(path):
    rows=json.loads(path.read_text(encoding='utf8')) if path.exists() else []
    if not isinstance(rows,list) or len(rows)>32:raise ValueError('Invalid planner history.')
    for row in rows:
        words(row['cue'])
        if not 2<=len(row['steps'])<=5:raise ValueError('Invalid step count.')
        last=-1
        for g,op,label in row['steps']:
            if (type(g)!=int or g not in (last,last+1) or g<0 or op not in ('edit','select','adjust','toggle')
                or not isinstance(label,str) or not label.isprintable() or not 1<=len(label)<=100):
                raise ValueError('Invalid saved step.')
            last=g
    return rows

def remember(path,job,cue,approve):
    row=sample(job,cue)
    rows=load(path)
    if len(rows)>=32:raise ValueError('Task history full.')
    if any(r['app']==row['app'] and words(r['cue'])==words(cue) for r in rows):
        raise ValueError('That task name is already in use.')
    if not approve(row):return False
    if rows!=load(path):raise ValueError('Task history changed.')
    save(path,rows+[row])
    return True

def predict(rows,app,cue):
    import numpy as np
    rows=[r for r in rows if r['app']==scope(app)]
    query=set(words(cue))
    examples=[set(words(r['cue'])) for r in rows]
    exact=[i for i,x in enumerate(examples) if x==query]
    matches=exact or [i for i,x in enumerate(examples) if query<x and len(x-query)==1]
    if len(matches)!=1:raise ValueError('No unique task in this application. Use its full name.')
    # Six categorical heads predict up to five ordered steps and an end token.
    vocab=sorted(set.union(*examples))
    tokens=[None]+sorted({tuple(step) for row in rows for step in row['steps']})
    def encode(x):return [float(w in x) for w in vocab]
    x=np.array([encode(e) for e in examples]+[encode(set())])
    targets=np.zeros((len(x),6,len(tokens)))
    for i,row in enumerate(rows+[dict(steps=[])]):
        ids=[tokens.index(tuple(s)) for s in row['steps']]
        targets[i,np.arange(6),ids+[0]*(6-len(ids))]=1
    rng=np.random.default_rng(333)
    a=rng.normal(0,.2,(len(vocab),24))
    b=rng.normal(0,.15,(24,6*len(tokens)))
    bias=np.zeros(24)
    def forward(data):
        h=np.tanh(data@a+bias)
        scores=(h@b).reshape(-1,6,len(tokens))
        p=np.exp(scores-scores.max(2,keepdims=True))
        return h,p/p.sum(2,keepdims=True)
    for _ in range(360):
        h,p=forward(x)
        d=(p-targets).reshape(len(x),-1)
        grad=(d@b.T)*(1-h*h)
        rate=.12/len(x)**.5
        a-=rate*x.T@grad
        bias-=rate*grad.sum(0)
        b-=rate*h.T@d
    _,p=forward(np.array([encode(query)]))
    decoded=[]
    for scores in p[0]:
        if scores.max()<.80:raise ValueError('Uncertain plan. Use the full task command.')
        step=tokens[int(scores.argmax())]
        if step is None:break
        decoded.append(list(step))
    if decoded!=rows[matches[0]]['steps']:raise ValueError('Prediction conflicts with history.')
    return decoded

def expand(steps,values):
    if len(steps)!=len(values):raise ValueError('Supply a fresh value for each step.')
    text=''
    for i,((group,op,label),value) in enumerate(zip(steps,values)):
        if not value.strip() or not value.isprintable() or re.search(r'\b(and|then|to)\b',value,re.I):
            raise ValueError('Use one plain value for each step.')
        if i:text+=' then ' if group!=steps[i-1][0] else ' and '
        text+=f'turn {label} {value}' if op=='toggle' else f'{op} {label} to {value}'
    actual=parse(text)
    if [[g,verb,label] for g,verb,label,_,_ in actual]!=steps:raise ValueError('Invalid expansion.')
    return text

def compose(rows,app,request):
    """Join named outcomes from this application's successful traces."""
    import fusion
    if not request.isprintable() or len(request)>220:raise ValueError('Use one short request.')
    goals={}
    for group,part in enumerate(re.split(r' +then +',request,flags=re.I)):
        for clause in re.split(r' +and +',part,flags=re.I):
            fields=re.split(r' +to +',clause,flags=re.I)
            if len(fields)!=2 or not all(fields):raise ValueError('Use Label to value for each outcome.')
            label,value=fields
            key=fusion.norm(label)
            if key in goals:raise ValueError('Repeated target: '+label)
            goals[key]=(group,value)
    if not 2<=len(goals)<=5:raise ValueError('Compose two to five different targets.')
    sources={k:[] for k in goals}
    for row in rows:
        if row['app']!=scope(app):continue
        trace=[(g,op,label,fusion.norm(label)) for g,op,label in row['steps']]
        for g,op,label,key in trace:
            if key in goals:
                prior={other for j,_,_,other in trace if j<g}
                sources[key].append((op,label,prior,row['cue']))
    edges={k:{other for other in goals if goals[other][0]<goals[k][0]} for k in goals}
    chosen={}
    for k,options in sources.items():
        if not options:raise ValueError('No learned step for '+k)
        if len({op for op,_,_,_ in options})!=1:raise ValueError('Conflicting control types for '+k)
        compatible=[item for item in options if item[2]<=goals.keys()]
        if not compatible:raise ValueError('Missing earlier goals for '+k+'. Supply their values explicitly.')
        for _,_,prior,_ in compatible:edges[k].update(prior)
        op,label,_,cue=compatible[0]
        if op not in ('adjust','select','edit','toggle'):raise ValueError('Unsupported operation.')
        if op=='toggle' and goals[k][1].lower() not in ('on','off'):raise ValueError('Specify on or off.')
        chosen[k]=(op,label,cue)
    # Successive layers are barriers. Only members of one layer may reorder.
    steps=[];values=[];origins=[];level=0
    remaining=set(goals)
    while remaining:
        ready=[k for k in goals if k in remaining and not edges[k]&remaining]
        if not ready:raise ValueError('Conflicting step order. Review the learned tasks.')
        for k in ready:
            op,label,cue=chosen[k]
            steps.append([level,op,label])
            values.append(goals[k][1])
            origins.append((label,cue))
        remaining.difference_update(ready)
        level+=1
    return expand(steps,values),origins
