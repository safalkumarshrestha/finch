"""Optional Monte Carlo policy over independent, currently available subgoals."""
import hashlib
import sqlite3
from contextlib import closing

class Strategy:
    def __init__(self,path):
        self.path=path
        self.enabled=False
        self.warning=''
        self.rows={}
        if path.exists():
            with closing(sqlite3.connect(path)) as db:
                self.enabled=db.execute('PRAGMA user_version').fetchone()[0]==1
                if self.enabled:
                    for key,n,q in db.execute('SELECT key,n,q FROM scores LIMIT 513'):
                        if len(self.rows)>=512 or not (1<=n<=32 and -1<=q<=1):raise ValueError('Invalid strategy history.')
                        self.rows[key]=(n,q)
    def configure(self,mode):
        if mode not in ('on','off','reset'):raise ValueError('Use strategy on, off or reset.')
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS scores(key TEXT PRIMARY KEY,n INTEGER,q REAL)')
            if mode=='reset':db.execute('DELETE FROM scores')
            db.execute('PRAGMA user_version='+('1' if mode=='on' else '0'))
        self.__init__(self.path)
    @staticmethod
    def keys(app,options,op):
        context=','.join(sorted(options))+'|'+op
        return tuple(hashlib.blake2s((scope+'\0'+context).encode(),digest_size=16).hexdigest()
                     for scope in ('app:'+app,'shared'))
    def choose(self,app,options):
        if not self.enabled or len(set(options))<2:return 0,None
        pairs=[self.keys(app,options,op) for op in options]
        def score(pair):
            local,shared=pair
            if local in self.rows:
                n,q=self.rows[local]
                return q*n/(n+1)
            n,q=self.rows.get(shared,(0,0))
            return .35*q*n/(n+3)
        i=max(range(len(options)),key=lambda j:score(pairs[j]))
        return i,pairs[i]
    def finish(self,episode,success):
        if not self.enabled or not any(episode):return
        reward=1. if success else -1.
        samples=[]
        for pair in reversed(episode):
            samples.extend((key,reward) for key in pair or ())
            reward*=.9
        self.record(samples)
    def record(self,samples):
        if not self.enabled or not samples:return
        try:
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('PRAGMA user_version').fetchone()[0]!=1:
                    self.enabled=False
                    return
                count=db.execute('SELECT count(*) FROM scores').fetchone()[0]
                updates={}
                for key,reward in samples:
                    row=db.execute('SELECT n,q FROM scores WHERE key=?',(key,)).fetchone()
                    if not row:
                        if count>=512:
                            self.warning='Strategy history full. New contexts skipped.'
                            continue
                        count+=1
                    n,q=row or (0,0.)
                    n=min(n+1,32)
                    q+=(reward-q)/n
                    db.execute('INSERT OR REPLACE INTO scores VALUES(?,?,?)',(key,n,q))
                    updates[key]=(n,q)
            self.rows.update(updates)
        except sqlite3.Error:
            self.enabled=False
            self.warning='Strategy update failed. Learning paused.'
