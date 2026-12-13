"""Joint method / finishing order model. No observed turn trajectories are available.
Winner probabilities are held fixed to v7; method model uses only pre-race information.
Conditional order likelihood ratios are estimated from completed training races.
"""
import numpy as np
from collections import defaultdict
from v6 import Classifier
from v7 import ConditionalAI

METHODS=6
PAIRS=[[(j,k) for j in range(6) for k in range(6) if j!=i and k!=i and j!=k] for i in range(6)]
PAIR_INDEX=[{p:i for i,p in enumerate(ps)} for ps in PAIRS]
FIELDS=[0,3,4,5,6,7,8,9,10,11,12,20,22,24,26,28,29,30,31,32]

def formation(r):
    """Exhibition only: course order, signed ST (F separate), adjacent gaps."""
    boats=sorted(r['boats'],key=lambda b:b['n'])
    valid=all(b.get('course') in range(1,7) for b in boats) and len({b['course'] for b in boats})==6
    course=sorted(boats,key=lambda b:b['course']) if valid else boats
    st=np.array([b['st'] if b.get('st') is not None else np.nan for b in course],dtype=np.float32)
    # F is a distinct feature, not treated as an exceptionally good legal start.
    legal=np.where(st>=0,st,np.nan); f=np.where(np.isfinite(st),(st<0).astype(float),np.nan)
    ex=np.array([b['ex'] if b.get('ex') is not None else np.nan for b in course],dtype=np.float32)
    gaps=np.diff(legal); inner=legal[:3]; outer=legal[3:]
    contrast=float(np.mean(outer)-np.mean(inner)) if np.isfinite(legal).all() else np.nan
    group=0 if not np.isfinite(contrast) else 1 if contrast>.04 else 2 if contrast<-.04 else 3
    entry=0 if not valid else 1 if [b['n'] for b in course]==list(range(1,7)) else 2
    vec=np.concatenate(([entry,group,contrast],np.array([b['n'] for b in course]),legal,f,ex,gaps)).astype(np.float32)
    return vec,(entry,group)

def method_features(X,races,idx,winners):
    x=X.reshape(-1,6,X.shape[-1]); ix=np.asarray(idx,dtype=int); w=np.asarray(winners,dtype=int)
    form=np.asarray([formation(races[i])[0] for i in ix],dtype=np.float32)
    return np.concatenate((x[ix,w],x[ix][:,:,FIELDS].reshape(len(ix),-1),form),axis=1,dtype=np.float32)

class MethodOrder:
    def __init__(self,races):
        self.counts=defaultdict(lambda:np.zeros((6,20),dtype=np.float64))
        for r in races:
            m=r.get('tech')
            if m not in range(1,7):continue
            i,j,k=(a-1 for a in r['order']); pair=PAIR_INDEX[i][j,k]; group=formation(r)[1]
            for key in ((i,), (i,r['venue']), (i,r['venue'],*group)):
                self.counts[key][m-1,pair]+=1
    def ratios(self,r,i,group=None):
        # Hierarchical shrinkage: method-specific distribution and pooled distribution.
        # Ratios are bounded to avoid overreacting to rare methods or sparse groups.
        zero=np.zeros((6,20)); g=self.counts.get((i,),zero); v=self.counts.get((i,r['venue']),zero)
        l=self.counts.get((i,r['venue'],*(group if group is not None else formation(r)[1])),zero)
        method=(g+2)/(g.sum(axis=1,keepdims=True)+40)
        method=(v+100*method)/(v.sum(axis=1,keepdims=True)+100)
        method=(l+80*method)/(l.sum(axis=1,keepdims=True)+80)
        gp=g.sum(axis=0)+12; gp/=gp.sum(); vp=v.sum(axis=0)+100*gp; vp/=vp.sum(); lp=l.sum(axis=0)+80*vp;lp/=lp.sum()
        return np.clip(method/lp[None,:],.25,4.)

class ScenarioAI:
    def __init__(self,X,state,races,conditional=None):
        self.state=state; self.conditional=conditional if conditional is not None else ConditionalAI(X,state,races)
        self.orders=MethodOrder(races)
        ix=[i for i,r in enumerate(races) if r.get('tech') in range(1,7)]
        self.method=None
        if ix:
            w=[races[i]['order'][0]-1 for i in ix]
            self.method=Classifier(method_features(X,races,ix,w),np.asarray([races[i]['tech']-1 for i in ix]),6)
    def forecasts(self,races,baseline=None):
        if not races:return []
        base=self.conditional.forecasts(races) if baseline is None else baseline
        out=[]
        for start in range(0,len(races),128):
            batch=races[start:start+128]; n=len(batch)
            if self.method is not None:
                X=np.asarray([v for r in batch for v in self.state.rows(r)],dtype=np.float32)
                methods=self.method.predict(method_features(X,batch,np.repeat(np.arange(n),6),np.tile(np.arange(6),n))).reshape(n,6,6)
            for a,r in enumerate(batch):
                p,combos,oldmethods=base[start+a]; m=methods[a] if self.method is not None else np.asarray(oldmethods)
                indexed={tuple(z['order']):z['p'] for z in combos}; rows=[]; group=formation(r)[1]
                for i in range(6):
                    ps=PAIRS[i]; keys=[(i+1,j+1,k+1) for j,k in ps]; prior=np.asarray([indexed[k] for k in keys]); prior/=prior.sum()
                    w=prior[None,:]*self.orders.ratios(r,i,group); w/=w.sum(axis=1,keepdims=True)
                    mass=w*m[i,:,None]*p[i]
                    for j,key in enumerate(keys):
                        rows.append({'order':list(key),'p':float(mass[:,j].sum()),'method_p':mass[:,j].tolist()})
                out.append((p,sorted(rows,key=lambda z:-z['p']),m.tolist()))
        return out

def scenario_metrics(races,forecasts):
    hits=0; loss=0.; method_loss=0.; conditional_loss=0.; n=0
    for r,(p,rows,m) in zip(races,forecasts):
        t=r.get('tech');
        if t not in range(1,7):continue
        n+=1; i=r['order'][0]-1; probs=np.asarray(p)@np.asarray(m); hits+=int(np.argmax(probs)==t-1); method_loss-=np.log(max(1e-12,probs[t-1])); conditional_loss-=np.log(max(1e-12,m[i][t-1]))
        row=next(z for z in rows if z['order']==r['order']); joint=row.get('method_p',[row['p']*q for q in m[i]])[t-1]; loss-=np.log(max(1e-12,joint))
    return dict(n=n,method_acc=hits/n if n else None,method_loss=method_loss/n if n else None,method_given_winner_loss=conditional_loss/n if n else None,joint_method_loss=loss/n if n else None)
