"""Offline, narrow-vocabulary classifier for proposing checkbox transfers."""
import math
import random
from functools import lru_cache

# One row per meaning. The last row supplies hard negatives.
SEEDS=(
    ('show legend','chart legend','map legend','color key','display symbol key','colour key'),
    ('show grid','grid lines','chart grid','display gridlines','map grid','gridlines'),
    ('show tips','display tooltips','tool tips','show hints','contextual hints','help tips'),
    ('line numbers','show line numbering','number lines','display line numbers'),
    ('show sidebar','side panel','display side bar','sidebar','show side panel'),
    ('show status bar','status line','display status strip','status bar'),
    ('show toolbar','tool bar','display toolbar','tools bar'),
    ('word wrap','wrap lines','wrap text','line wrapping','text wrapping'),
    ('dark mode','use dark theme','dark appearance','enable night mode','night theme'),
    ('spell check','check spelling','spell checking','enable spellcheck','spelling checker'),
    ('chart','map','color','symbol','key','bar','tool','lines','status','text','side',
     'show','display','use','enable','line','numbers','check','mode','theme','help')
)
WIDTH=12
WORDS=sorted({w for row in SEEDS for text in row for w in text.split()})
INDEX={w:i for i,w in enumerate(WORDS)}
PARAMETERS=WIDTH*(len(WORDS)+len(SEEDS))
PAIRS={pair for row in SEEDS for text in row
       for pair in zip(text.split(),text.split()[1:])}

class Classifier:
    def __init__(self):
        rng=random.Random(324)
        def matrix(n):
            return [[rng.uniform(-.3,.3) for _ in range(WIDTH)] for _ in range(n)]
        self.embedding=matrix(len(WORDS))
        self.output=matrix(len(SEEDS))
        rows=[([INDEX[w] for w in text.split()],k) for k,row in enumerate(SEEDS) for text in row]
        for ids,k in rows[:]:
            if len(ids)>1 and ids[0] in (INDEX['show'],INDEX['display']):
                rows.append(([INDEX['show'] if ids[0]==INDEX['display'] else INDEX['display']]+ids[1:],k))
                rows.append((ids[1:],k))
        for epoch in range(60):
            rng.shuffle(rows)
            for ids,k in rows:
                hidden,p=self.forward(ids)
                p[k]-=1
                for j,h in enumerate(hidden):
                    grad=sum(d*r[j] for d,r in zip(p,self.output))*(1-h*h)
                    for i in ids:self.embedding[i][j]-=.14*grad
                    for d,r in zip(p,self.output):r[j]-=.14*d*h
    def forward(self,ids):
        hidden=[math.tanh(sum(self.embedding[i][j] for i in ids)) for j in range(WIDTH)]
        logits=[sum(w*h for w,h in zip(row,hidden)) for row in self.output]
        peak=max(logits)
        values=[math.exp(x-peak) for x in logits]
        total=sum(values)
        return hidden,[v/total for v in values]
    @lru_cache(maxsize=256)
    def predict(self,label):
        words=label.casefold().split()
        if not 1<=len(words)<=5 or any(w not in INDEX and w!='the' for w in words):return None
        core=words[:]
        if core[0] in ('show','display','use','enable'):
            core.pop(0)
            if core[:1]==['the']:core.pop(0)
        if not 1<=len(core)<=2 or any(w in ('the','show','display','use','enable') for w in core):return None
        if len(core)==1 and core[0] not in {'legend','grid','gridlines','tips','hints','tooltips','sidebar','toolbar','spellcheck'}:return None
        if any(pair not in PAIRS for pair in zip(core,core[1:])):return None
        if words[0] in ('show','display'):
            # Use both display verbs so their equivalent spellings cannot
            # receive different decisions while scanning for duplicates.
            variants=[self.forward([INDEX[v]]+[INDEX[w] for w in core])[1] for v in ('show','display')]
            scores=[(a+b)/2 for a,b in zip(*variants)]
        else:_,scores=self.forward([INDEX[w] for w in words if w!='the'])
        winner=max(range(len(scores)),key=scores.__getitem__)
        if winner==len(SEEDS)-1 or scores[winner]<.90:return None
        return winner,scores[winner]

@lru_cache(maxsize=1)
def classifier():
    return Classifier()

# Train one independent detector per reviewed pair. No shared weights change.
def core_words(label):
    import re
    if not isinstance(label,str) or len(label)>80 or not re.fullmatch(r'[A-Za-z ]+',label):
        return ()
    words=label.lower().split()
    if words[:1] in (['show'],['display'],['enable'],['use']):
        words=words[1:]
        if words[:1]==['the']:words=words[1:]
    blocked=set('no not never hide hidden disable disabled off without remove delete stop dont do except or and then show display enable use the equals differs from'.split())
    if not 1<=len(words)<=4 or blocked.intersection(words):return ()
    return tuple(words)

class Detector:
    """Small binary MLP trained on both labels and incomplete fragments."""
    def __init__(self,pair):
        rng=random.Random(325)
        self.pair=pair
        self.inputs={w:[rng.uniform(-.3,.3) for _ in range(6)]
                     for w in sorted({w for seq in pair for w in seq})}
        self.out=[rng.uniform(-.3,.3) for _ in range(6)]
        self.bias=0.
        fragments={()}
        for seq in pair:
            for i in range(len(seq)):fragments.add(seq[:i]+seq[i+1:])
        rows=[(x,0) for x in sorted(fragments-set(pair))]+[(x,1) for x in pair]*2
        for _ in range(100):
            rng.shuffle(rows)
            for seq,y in rows:
                hidden,p=self.forward(seq)
                delta=.22*(y-p)
                for i,h in enumerate(hidden):
                    step=delta*self.out[i]*(1-h*h)
                    for w in seq:self.inputs[w][i]+=step
                    self.out[i]+=delta*h
                self.bias+=delta
    def forward(self,seq):
        h=[math.tanh(sum(self.inputs[w][i] for w in seq)) for i in range(6)]
        z=self.bias+sum(a*b for a,b in zip(h,self.out))
        return h,1/(1+math.exp(-z))
    def accepts(self,words):
        # Only approve taught word order, including supported wrapper variants.
        return words in self.pair and self.forward(words)[1]>=.90

@lru_cache(maxsize=32)
def detector(pair):
    return Detector(pair)

class Corrections:
    def __init__(self,rows):
        if not isinstance(rows,list) or len(rows)>32:raise ValueError('Use at most 32 meaning corrections.')
        self.rows=[]
        self.rules={}
        for row in rows:
            if not isinstance(row,list) or len(row)!=3 or type(row[2])!=bool:
                raise ValueError('Invalid meaning data.')
            a,b,positive=row
            pair=tuple(sorted((core_words(a),core_words(b))))
            if not pair[0] or pair[0]==pair[1] or pair in self.rules:
                raise ValueError('Use two different short positive English labels.')
            if positive:
                if any(rule and set(pair).intersection(keys) for keys,rule in self.rules.items()):
                    raise ValueError('A label already belongs to another learned pair. Forget it first.')
                left,right=classifier().predict(a),classifier().predict(b)
                if left and right and left[0]!=right[0]:
                    raise ValueError('These labels have different built-in meanings.')
                model=detector(pair)
                if not all(model.accepts(x) for x in pair):
                    raise ValueError('Could not learn this pair confidently. Try clearer labels.')
                self.rules[pair]=model
            else:self.rules[pair]=False
            self.rows.append([a,b,positive])
    def decision(self,a,b):
        left,right=core_words(a),core_words(b)
        if not left or not right:return None
        pair=tuple(sorted((left,right)))
        rule=self.rules.get(pair)
        if rule is False:return False
        if rule:return rule.accepts(left) and rule.accepts(right)
        if left==right:
            return any(model and model.accepts(left) for model in self.rules.values()) or None
        return None
    def edit(self,text):
        import re
        forget=text.casefold().startswith('forget ')
        if forget:text=text[7:].strip()
        fields=re.split(r' +(equals|differs from) +',text,flags=re.I)
        if len(fields)!=3:raise ValueError('Try meaning Auto save equals Save automatically.')
        a,mode,b=fields
        mode=mode.casefold()
        key=sorted((core_words(a),core_words(b)))
        rows=[r for r in self.rows if sorted((core_words(r[0]),core_words(r[1])))!=key]
        if forget:
            if len(rows)==len(self.rows):raise ValueError('No such correction.')
            action='Forget this pair'
        else:
            rows.append([a,b,mode=='equals'])
            action='Learn as equivalent' if mode=='equals' else 'Block this suggested match'
        return Corrections(rows),action+' across applications?\n'+a+' ↔ '+b
