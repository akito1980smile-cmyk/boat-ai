"""Conditional rank model. Outcome prefixes are training labels, never live inputs.
At inference all distinct prefixes are enumerated, using only pre-race features.
"""
import numpy as np
from v6 import Classifier, RankAI, normalize, ORDERS

# n, course, average ST, exhibition time/ST, national/local strength, motor2/3,
# relative exhibition/ST/national/motor fields. Fixed order across six boats.
FIELDS=np.array([0,3,6,7,8,9,10,11,12,20,22,24,26])
PAIRS=np.array([(i,j) for i in range(6) for j in range(6) if i!=j])
TRIPLES=np.array(ORDERS)

def features(x, race, candidate, winner, second=None):
    """x is race x boat x features; indexes can be actual (fit) or hypothetical (predict)."""
    a=x[race,candidate]; w=x[race,winner][:,FIELDS]; c=a[:,FIELDS]
    # All six boats in lane order, including neighbors and cross-lane strength.
    context=x[race[:,None,None],np.arange(6)[None,:,None],FIELDS[None,None,:9]].reshape(len(race),-1)
    blocks=[a,context,w,c-w,(candidate-winner)[:,None],np.abs(candidate-winner)[:,None]]
    if second is not None:
        s=x[race,second][:,FIELDS]
        blocks.extend([s,c-s,w-s,(candidate-second)[:,None],np.abs(candidate-second)[:,None]])
    return np.concatenate(blocks,axis=1,dtype=np.float32)

def fit_rank(x,orders,position):
    # Only candidates not already placed. Actual prefixes specify the conditional target.
    r,c=np.indices((len(x),6)); w=orders[:,0,None]; s=orders[:,1,None]
    mask=c!=w
    if position==2:mask &= c!=s
    rr=r[mask]; cc=c[mask]; ww=orders[rr,0]
    f=features(x,rr,cc,ww,orders[rr,1] if position==2 else None)
    return Classifier(f,(cc==orders[rr,position]).astype(int),2)

class ConditionalAI:
    def __init__(self,X,state,races,base=None):
        self.state=state; self.base=base if base is not None else RankAI(X,state,races)
        x=X.reshape(len(races),6,-1)
        orders=np.asarray([r['order'] for r in races],dtype=int)-1
        self.second=fit_rank(x,orders,1); self.third=fit_rank(x,orders,2)
    def forecasts(self,races,baseline=None):
        if not races:return []
        base=self.base.forecasts(races) if baseline is None else baseline
        out=[]
        for start in range(0,len(races),128):
            batch=races[start:start+128]; n=len(batch)
            x=np.asarray([self.state.rows(r) for r in batch],dtype=np.float32)
            r=np.repeat(np.arange(n),30); pairs=np.tile(PAIRS,(n,1))
            q=self.second.predict(features(x,r,pairs[:,1],pairs[:,0]))[:,1].reshape(n,6,5)
            q=normalize(q).reshape(n,30)
            r=np.repeat(np.arange(n),120); tri=np.tile(TRIPLES,(n,1))
            t=self.third.predict(features(x,r,tri[:,2],tri[:,0],tri[:,1]))[:,1].reshape(n,30,4)
            t=normalize(t).reshape(n,120)
            for k,(p,_,methods) in enumerate(base[start:start+n]):
                p=np.asarray(p); weights=np.repeat(p,20)*np.repeat(q[k],4)*t[k]
                rows=[{'order':(order+1).tolist(),'p':float(z)} for order,z in zip(TRIPLES,weights)]
                out.append((p.tolist(),sorted(rows,key=lambda c:-c['p']),methods))
        return out

def conditional_metrics(races,forecasts):
    """True prefixes used solely to score conditional distributions, not to forecast."""
    hits=[0,0]; losses=[0.,0.]; jointloss=0.; n=len(races)
    for r,f in zip(races,forecasts):
        a,b,c=r['order']; rows=f[1]
        p2=np.array([sum(z['p'] for z in rows if z['order'][:2]==[a,j]) for j in range(1,7)])
        p3=np.array([sum(z['p'] for z in rows if z['order']==[a,b,j]) for j in range(1,7)])
        for i,(p,target) in enumerate(((p2,b),(p3,c))):
            p=p/p.sum();hits[i]+=int(np.argmax(p)+1==target);losses[i]-=np.log(max(1e-12,p[target-1]))
        jointloss-=np.log(max(1e-12,p3[c-1]))
    return {'n':n,'second':hits[0]/n,'third':hits[1]/n,'second_loss':losses[0]/n,'third_loss':losses[1]/n,'joint_loss':jointloss/n} if n else None
