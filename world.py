"""Empirical transition model for observable side effects in a single panel."""
from itertools import permutations
import hashlib,json
from strategy import Strategy

def identity(row):
    return row['role'],row['name'].casefold()

def key(app,actor,other):
    return hashlib.blake2s(json.dumps([app,identity(actor),identity(other)]).encode(),digest_size=16).hexdigest()

class World(Strategy):
    def order(self,app,ready,preferred):
        if not self.enabled or len(ready)<2:return preferred,''
        rows=[item[1] for item in ready]
        risk={}
        for i,a in enumerate(rows):
            for j,b in enumerate(rows):
                n,q=self.rows.get(key(app,a,b),(0,0))
                risk[i,j]=max(0,q)*n/(n+2)
        def cost(path):
            # Probability that each finished control will change at least once.
            loss=0.
            for k,i in enumerate(path):
                intact=1.
                for j in path[k+1:]:intact*=1-risk[j,i]
                loss+=1-intact
            return round(loss,8),path[0]!=preferred
        path=min(permutations(range(len(rows))),key=cost)
        if not any(risk.values()):return preferred,''
        return path[0],'Predicted order: '+' → '.join(rows[i]['name'] for i in path)

class Monitor:
    def __init__(self,model,source):
        self.model=model
        self.source=source
        self.controls={}
        self.verified={}
    def track(self,row):
        if row['role'] in ('slider','dropdown','toggle') and row['enabled'] and row['visible']:
            self.controls[row['uid']]=row
    def snapshot(self):
        rows=self.source.controls()
        state={}
        for row in rows:
            uid=row.get('uid')
            if uid not in self.controls:continue
            if (identity(row)!=identity(self.controls[uid]) or not row['enabled'] or not row['visible']
                    or uid in state):raise ValueError('Tracked control changed.')
            value=row.get('state') if row['role']=='toggle' else self.source.read(row)[0]
            if value is None:raise ValueError('Unavailable control value.')
            state[uid]=value
        if state.keys()!=self.controls.keys():raise ValueError('Lost a tracked control.')
        return state
    def check(self,state):
        if any(state.get(uid)!=value for uid,value in self.verified.items()):
            raise ValueError('Earlier goal changed. Inspect the panel before continuing.')
    def begin(self):
        self.before=self.snapshot()
        self.check(self.before)
    def end(self,actor,attempted,wanted):
        after=self.snapshot()
        uid=actor['uid']
        if uid in self.controls:
            if after[uid]!=wanted:raise ValueError('Verified control changed again.')
            if attempted and self.before[uid]!=after[uid]:
                self.model.record([(key(self.source.app,actor,self.controls[k]),float(value!=self.before[k]))
                                   for k,value in after.items() if k!=uid])
            self.verified[uid]=wanted
        self.check(after)
