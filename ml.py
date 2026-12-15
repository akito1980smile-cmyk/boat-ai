"""Chronological LightGBM features: current outcomes are never model inputs."""
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
import math
from grade import features as grade_features
from stage import preview_features
from original import features as original_features
import numpy as np
from lightgbm import LGBMClassifier

def key(r): return r['date'],r['venue'],r['race']
def val(x): return float(x) if x is not None else np.nan
class History:
    def __init__(self, extended=True, original=True):
        self.extended=extended
        self.original=original
        self.c=defaultdict(lambda:[0,0,0,0.,0.]); self.motor=defaultdict(deque)
    def vector(self,r,b):
        n=b['n']; course=b.get('course') or n; day=date.fromisoformat(r['date']); motor=b.get('motor')
        f=[n,r['venue'],r['race'],course,int(course!=n),int(b.get('course') is not None)]
        f.extend(val(b.get(k)) for k in ('avg_st','ex','st','national','local','motor2','motor3','national2','national3','local2','local3','boat2','rank','flying'))
        for k in ('ex','st','national','motor2'):
            x=b.get(k); a=[q[k] for q in r['boats'] if q.get(k) is not None]
            f.extend([x-sum(a)/len(a) if x is not None and a else np.nan,sum(y<x for y in a)+1 if x is not None else np.nan])
        f.extend(val(r.get(k)) for k in ('wind','speed','wave','air','water'))
        for k in [('racer',b['id']),('course',b['id'],course),('venue',r['venue'],course),('entry',b['id'],n)]:
            count,w,ns,s,ss=self.c.get(k,[0,0,0,0.,0.]); f.extend([count,(w+2)/(count+12),s/ns if ns else np.nan,math.sqrt(max(0,ss/ns-(s/ns)**2)) if ns>1 else np.nan])
        f.extend(grade_features(r))
        if self.extended: f.extend(preview_features(r,b))
        if self.extended and self.original: f.extend(original_features(r,b))
        hist=self.motor.get((r['venue'],motor),()) if motor is not None else ()
        recent=[x for x in hist if 0<(day-x[0]).days<=30]
        f.extend([len(recent),(sum(x[1] for x in recent)+1)/(len(recent)+6),sum(x[2] for x in recent)/len(recent) if recent else np.nan]); return f
    def rows(self,r): return [self.vector(r,b) for b in r['boats']]
    def update(self,r):
        day=date.fromisoformat(r['date']); order=r['order']; courses=r.get('actual_course') or [None]*6; sts=r.get('actual_st') or [None]*6
        for b in r['boats']:
            n=b['n']; st=sts[n-1]; c=courses[n-1]; win=int(order[0]==n)
            keys=[('racer',b['id']),('entry',b['id'],n)]
            if c is not None: keys += [('course',b['id'],c),('venue',r['venue'],c)]
            for k in keys:
                a=self.c[k]; a[0]+=1; a[1]+=win
                if st is not None and st>=0: a[2]+=1; a[3]+=st; a[4]+=st*st
            if b.get('motor') is not None:
                q=self.motor[(r['venue'],b['motor'])]
                while q and (day-q[0][0]).days>30:q.popleft()
                q.append((day,win,int(n in order[:2])))

def training_matrix(races):
    state=History(); xs=[]; ys=[]; ordered=sorted(races,key=key)
    for _,dayrows in groupby(ordered,key=lambda r:r['date']):
        batch=list(dayrows)
        for r in batch:
            xs.extend(state.rows(r)); ys.extend(int(b['n']==r['order'][0]) for b in r['boats'])
        for r in batch: state.update(r)
    return np.asarray(xs,dtype=np.float32),np.asarray(ys,dtype=np.int8),state,ordered

class WinnerML:
    def __init__(self,X,y,state):
        self.state=state; self.est=LGBMClassifier(n_estimators=120,num_leaves=31,learning_rate=.05,min_child_samples=50,reg_lambda=2,random_state=42,n_jobs=2,verbosity=-1); self.est.fit(X,y)
    def probabilities(self,races):
        if not races:return []
        x=np.asarray([v for r in races for v in self.state.rows(r)],dtype=np.float32)
        a=self.est.booster_.predict(x,num_threads=2).reshape(-1,6); a=np.clip(a,1e-6,1); a/=a.sum(axis=1,keepdims=True); return a.tolist()

def calibration(probs,races):
    bins=[[0,0.,0] for _ in range(10)]
    for p,r in zip(probs,races):
        for i,x in enumerate(p):
            a=bins[min(9,int(x*10))]; a[0]+=1;a[1]+=x;a[2]+=int(r['order'][0]==i+1)
    return [{'label':f'{i*10}〜{(i+1)*10}%','n':n,'pred':s/n,'actual':w/n} for i,(n,s,w) in enumerate(bins) if n]
