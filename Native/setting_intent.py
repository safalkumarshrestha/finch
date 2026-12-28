"""Small binary setting classifier. No execution permissions or online service."""
import hashlib
import math
import re

WIDTH=512
SEEDS={
    1:('turn on','switch on','check','enable','activate','show','make visible','keep active',
       'please display','make enabled','leave checked','keep showing','want visible','reveal','on','visible'),
    0:('turn off','switch off','uncheck','disable','deactivate','hide','make hidden','keep inactive',
       'please conceal','make disabled','leave unchecked','keep hidden','want invisible','suppress','off','hidden')
}
FILLER=set('i the a an my please would could can you to be it like want need make keep leave set have should prefer now always turn switch'.split())
BLOCK=set('not no never without unless except if stop cancel avoid toggle or neither nor instead before after only maybe either dont cannot and then but remove delete reset'.split())

def tokens(text):
    if not isinstance(text,str) or len(text)>240 or not re.fullmatch(r'[\w ]+',text):
        raise ValueError('Use plain words and simple setting labels.')
    words=text.casefold().split()
    if not words or BLOCK.intersection(words):raise ValueError('Unsupported or ambiguous wording.')
    return words

def split_request(text,labels):
    if len(text)>240 or not text.isprintable():raise ValueError('Use one short request.')
    parts=re.split(r' (and|then) ',' '.join(text.strip().rstrip('.?').split()),flags=re.I)
    joins={x.casefold() for x in parts[1::2]}
    if len(joins)>1 or len(parts)>7:raise ValueError('Use one connector and up to four settings.')
    parsed=[]
    for clause in parts[::2]:
        words=tokens(clause)
        matches=[]
        for label in sorted(set(labels)):
            name=label.casefold().split()
            if not name:continue
            for alias in [name]+([name[1:]] if name[0]=='show' and len(name)>1 else []):
                positions=[i for i in range(len(words)-len(alias)+1) if words[i:i+len(alias)]==alias]
                if positions:
                    if len(positions)!=1:raise ValueError('Repeated label.')
                    i=positions[0]
                    remaining=words[:i]+words[i+len(alias):]
                    if alias==name and name[0]=='show' and set(remaining)<=FILLER:
                        remaining.append('show')
                    matches.append((label,' '.join(remaining)))
                    break
        if len(matches)!=1:raise ValueError('Use one unambiguous saved checkbox label per clause.')
        label,phrase=matches[0]
        if not phrase or any(k.casefold()==label.casefold() for k,_ in parsed):raise ValueError('Missing action or repeated setting.')
        parsed.append((label,phrase))
    return parsed,'then' in joins

def features(words):
    terms=words+[' '.join(p) for p in zip(words,words[1:])]
    vec={}
    for t in terms:
        i=int.from_bytes(hashlib.blake2s(t.encode(),digest_size=4).digest(),'big')%WIDTH
        vec[i]=vec.get(i,0)+(0.4 if ' ' in t else 1)
    length=math.sqrt(sum(v*v for v in vec.values()))
    return {i:v/length for i,v in vec.items()}

class Model:
    def __init__(self,examples=None):
        self.weights=[0.0]*WIDTH
        self.examples=dict(examples or {})
        if len(self.examples)>64:raise ValueError('Too many custom phrases.')
        self.polarity={}
        rows=[]
        for state,phrases in SEEDS.items():
            for phrase in phrases:
                words=tokens(phrase)
                for word in set(words)-FILLER:
                    self.polarity[word]=state
                rows.append((features(words),state))
        self.base=set(self.polarity)
        for phrase,state in self.examples.items():
            if type(state)!=bool or len(phrase)>80:raise ValueError('Invalid custom phrase.')
            words=tokens(phrase)
            known={self.polarity[t] for t in words if t in self.polarity}
            if known and known!={int(state)}:raise ValueError('Custom phrase conflicts with known action words.')
            for word in set(words)-FILLER:self.polarity[word]=int(state)
            rows.append((features(words),int(state)))
        for _ in range(24):
            for x,y in rows:
                delta=.52*(y-self.score(x))
                for i,v in x.items():self.weights[i]+=delta*v
    def score(self,x):
        return 1/(1+math.exp(-sum(self.weights[i]*v for i,v in x.items())))
    def predict(self,phrase):
        words=tokens(phrase)
        if len(words)>12 or set(words)-FILLER-self.polarity.keys():return None
        if set(words)-FILLER-self.base:
            core=[w for w in words if w not in FILLER]
            if not any(core==[w for w in tokens(t) if w not in FILLER] for t in self.examples):return None
        signs={self.polarity[w] for w in words if w in self.polarity}
        if len(signs)!=1:return None
        p=self.score(features(words))
        if abs(p-.5)<.18 or int(p>=.5) not in signs:return None
        return p>=.5
