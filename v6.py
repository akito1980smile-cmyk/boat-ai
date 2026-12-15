"""Rank-specific LightGBM, chronological history and fixed-weight ensembles."""
from collections import defaultdict, deque
from datetime import date,timedelta
from itertools import groupby, permutations
import numpy as np
from lightgbm import LGBMClassifier
from ml import History, key, val

class RecentHistory(History):
    def __init__(self, extended=True, original=True):
        super().__init__(extended=extended, original=original); self.recent=defaultdict(deque); self.motor_last={}
    def vector(self,r,b):
        f=super().vector(r,b); day=date.fromisoformat(r['date']); hist=self.recent.get(b['id'],())
        for w in (7,30,90):
            rows=[x for x in hist if 0<(day-x[0]).days<=w]; n=len(rows)
            f.extend([n,(sum(x[1] for x in rows)+1)/(n+6),(sum(x[2] for x in rows)+3)/(n+6)])
        # Conservative proxy only: a gap or publicly reported rate resetting to zero.
        m=(r['venue'],b.get('motor')); prior=self.motor_last.get(m); rate=b.get('motor2')
        reset=bool(prior and (day-prior[0]).days>0 and ( (day-prior[0]).days>30 or (rate==0 and prior[1] is not None and prior[1]>=15)))
        if reset: f[-12:-9]=[0,1/6,np.nan] # three v5 motor-history columns before nine recent columns
        f.extend([int(reset),val((day-prior[0]).days if prior else None)])
        return f
    def update(self,r):
        day=date.fromisoformat(r['date']); order=r['order']
        for b in r['boats']:
            q=self.recent[b['id']]
            while q and (day-q[0][0]).days>90:q.popleft()
            q.append((day,int(b['n']==order[0]),int(b['n'] in order)))
            if b.get('motor') is not None:
                m=(r['venue'],b['motor']); prior=self.motor_last.get(m); rate=b.get('motor2')
                if prior and (day-prior[0]).days>0 and ((day-prior[0]).days>30 or (rate==0 and prior[1] is not None and prior[1]>=15)):
                    self.motor[m].clear()
                self.motor_last[m]=(day,rate)
        super().update(r)

def matrix(races, extended=True, original=True):
    state=RecentHistory(extended=extended, original=original); ordered=sorted(races,key=key); x=None; pos=0
    for _,g in groupby(ordered,key=lambda r:r['date']):
        batch=list(g); a=np.asarray([v for r in batch for v in state.rows(r)],dtype=np.float32)
        if x is None:x=np.empty((len(ordered)*6,a.shape[1]),dtype=np.float32)
        x[pos:pos+len(a)]=a;pos+=len(a)
        for r in batch:state.update(r)
    return x,state,ordered

class Classifier:
    def __init__(self,x,y,classes):
        self.classes=classes; self.est=None; y=np.asarray(y); counts=np.bincount(y,minlength=classes)
        self.prior=(counts+1)/(len(y)+classes)
        if len(np.unique(y))>1:
            self.est=LGBMClassifier(n_estimators=100,num_leaves=31,learning_rate=.06,min_child_samples=50,reg_lambda=2,random_state=42,n_jobs=2,verbosity=-1);self.est.fit(x,y)
    def predict(self,x):
        if self.est is None:return np.tile(self.prior,(len(x),1))
        a=np.full((len(x),self.classes),1e-7); p=self.est.booster_.predict(x,num_threads=2);p=np.column_stack((1-p,p)) if p.ndim==1 else p;a[:,self.est.classes_.astype(int)]=p;return a/a.sum(axis=1,keepdims=True)

def normalize(a):
    a=np.maximum(a,1e-9);return a/a.sum(axis=-1,keepdims=True)

ORDERS=list(permutations(range(6),3))
def joint(p,s,t):
    rows=[]
    for i in range(6):
        ss=normalize(np.asarray([s[j] for j in range(6) if j!=i]));js=[j for j in range(6) if j!=i]
        for j,q in zip(js,ss):
            ks=[k for k in js if k!=j];tt=normalize(np.asarray([t[k] for k in ks]))
            rows.extend({'order':[i+1,j+1,k+1],'p':float(p[i]*q*z)} for k,z in zip(ks,tt))
    return sorted(rows,key=lambda c:-c['p'])

class RankAI:
    def __init__(self,X,state,races):
        self.state=state; self.windows=[]; ranks=np.zeros((len(races),6),dtype=np.int8)
        for i,r in enumerate(races):
            for j,n in enumerate(r['order']):ranks[i,n-1]=j+1
        y=ranks.reshape(-1); end=date.fromisoformat(races[-1]['date'])+timedelta(days=1)
        starts={}
        for w in (90,180,365,730):
            cutoff=str(end-timedelta(days=w));start=next(i for i,r in enumerate(races) if r['date']>=cutoff)*6
            if start not in starts:starts[start]=Classifier(X[start:],(y[start:]==1).astype(int),2)
            self.windows.append(starts[start])
        self.second=Classifier(X[y!=1],(y[y!=1]==2).astype(int),2)
        mask=(y!=1)&(y!=2);self.third=Classifier(X[mask],(y[mask]==3).astype(int),2)
        upset=ranks[:,0]!=1;self.upset=Classifier(X[::6],upset.astype(int),2)
        mask=np.repeat(upset,6)&(np.tile(np.arange(6),len(races))!=0)
        self.other=Classifier(X[mask],(y[mask]==1).astype(int),2)
        ix=[i*6+r['order'][0]-1 for i,r in enumerate(races) if r.get('tech') in range(1,7)]
        self.method=Classifier(X[ix],np.array([races[i//6]['tech']-1 for i in ix],dtype=int),6)
    def forecasts(self,races):
        if not races:return []
        X=np.asarray([v for r in races for v in self.state.rows(r)],dtype=np.float32)
        p=np.mean([normalize(m.predict(X)[:,1].reshape(-1,6)) for m in self.windows],axis=0)
        q=(1-p[:,0]+self.upset.predict(X[::6])[:,1])/2
        alt=normalize(self.other.predict(X)[:,1].reshape(-1,6)[:,1:]);alt=(alt+normalize(p[:,1:]))/2
        p[:,0]=1-q;p[:,1:]=q[:,None]*alt
        s=self.second.predict(X)[:,1].reshape(-1,6);t=self.third.predict(X)[:,1].reshape(-1,6);methods=self.method.predict(X).reshape(-1,6,6)
        return [(a.tolist(),joint(a,b,c),d.tolist()) for a,b,c,d in zip(p,s,t,methods)]
