"""Chronological course and motor features, regularized venue models and race screening."""
import datetime as dt
from itertools import groupby
import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax, logsumexp
import original

SIZES=(1,3,5,10)
LABELS='SABCD'
CUTS=(.55,.45,.35,.25)
def grade(p):
    return next((l for l,c in zip(LABELS,CUTS) if p>=c),'D')

def empty():
    return dict(course={},motor={},entry={})

def daynum(r):
    return dt.date.fromisoformat(r['date']).toordinal()

def update(state,r):
    day=daynum(r); order=r['order']
    courses=r.get('actual_course') or []
    sts=r.get('actual_st') or []
    valid=len(courses)==6 and set(courses)==set(range(1,7))
    for b in r['boats']:
        n=b['n']
        if valid:
            c=courses[n-1]
            state["entry"].setdefault(str(b["id"])+"-"+str(n),[0]*6)[c-1]+=1
            a=state['course'].setdefault(str(b['id'])+'-'+str(c),[0,0,0.,0,0])
            a[0]+=1;a[1]+=int(n==c);a[4]+=int(order[0]==n)
            s=sts[n-1] if len(sts)==6 else None
            if s is not None and s>=0:a[2]+=s;a[3]+=1
        if b.get('motor'):
            key=str(r['venue'])+'-'+str(b['motor'])
            arr=state['motor'].setdefault(key,[])
            arr.append([day,int(n==order[0]),int(n in order[:2]),int(n in order)])
            while arr and arr[0][0]<day-30:arr.pop(0)

def features(state,r):
    day=daynum(r); x=[]; details=[]
    for b in r['boats']:
        n=b['n']; c=b.get('course') or n
        a=state['course'].get(str(b['id'])+'-'+str(c),[0,0,0.,0,0])
        key=str(r['venue'])+'-'+str(b.get('motor'))
        m=[t for t in state['motor'].get(key,[]) if day-30<=t[0]<day]
        w,t,h=[sum(y[j] for y in m) for j in (1,2,3)]
        avg=a[2]/a[3] if a[3] else None
        details.append([c,a[0],a[3],avg,a[4],len(m),w,t,h,state["entry"].get(str(b["id"])+"-"+str(n),[0]*6)])
        row=[float(i==n) for i in range(1,7)]
        for k,base,scale in [('national',5,2),('local',5,2),('motor2',33,15),('boat2',33,15),('avg_st',.17,.05),('ex',6.8,.2),('st',.15,.12)]:
            v=b.get(k);row.append(0 if v is None else max(-3,min(3,(v-base)/scale)))
        row.extend([(c-n)/2,(a[2]-.17*a[3])/(a[3]+15)/.05,(a[4]-a[0]/6)/(a[0]+30)*4,(t-len(m)/3)/(len(m)+12)*4])
        row.extend([b.get(k) for k in original.FIELDS])
        x.append(row)
    for j in range(-4,0):
        col=[row[j] for row in x]
        if None in col or max(col)==min(col):
            for row in x:row[j]=0
        else:
            mean=sum(col)/6
            for row in x:row[j]=max(-3,min(3,(row[j]-mean)/.15))
    return x,details

def solve(x,y,prior,penalty):
    def loss(w):
        z=np.einsum('ijk,k->ij',x,w)
        p=softmax(z,axis=1)
        i=np.arange(len(y))
        diff=w-prior
        value=(logsumexp(z,axis=1)-z[i,y]).sum()+penalty*(diff@diff)/2
        p[i,y]-=1
        return value,np.einsum('ij,ijk->k',p,x)+penalty*diff
    result=minimize(loss,prior,jac=True,method='L-BFGS-B',options={'maxiter':60})
    if not np.isfinite(result.x).all():raise ValueError('venue model error')
    return result.x

def fit(rows,original_enabled=True):
    state=empty();rows=sorted(rows,key=lambda r:r['date'])
    x=np.empty((len(rows),6,21),dtype=np.float32)
    i=0
    for _,items in groupby(rows,key=lambda r:r['date']):
        batch=list(items)
        for r in batch:
            x[i]=features(state,r)[0];i+=1
        for r in batch:update(state,r)
    venues=np.array([r['venue'] for r in rows])
    y=np.array([r['order'][0]-1 for r in rows])
    counts=np.any(x[:,:,-4:]!=0,axis=1).sum(axis=0)
    x[:,:, -4:][:,:,counts<100]=0
    if not original_enabled:x[:,:,-4:]=0
    global_w=solve(x,y,np.zeros(x.shape[2]),30)
    local={}
    for v in np.unique(venues):
        mask=venues==v
        if mask.sum()<300:continue
        weights=solve(x[mask,:,:-4],y[mask],global_w[:-4],140)
        local[str(v)]=weights.tolist()+global_w[-4:].tolist()
    meta=dict(counts=counts.tolist(),weights=global_w[-4:].tolist(),venues={str(v):int((venues==v).sum()) for v in np.unique(venues)})
    return dict(state=state,global_w=global_w.tolist(),local=local,meta=meta)

def predict(model,r,triples):
    x,detail=features(model['state'],r)
    v=str(r['venue'])
    weights=model['local'].get(v,model['global_w'])
    win=softmax(np.asarray(x)@weights)
    base=np.zeros(6)
    for z in triples:base[z['order'][0]-1]+=z['p']
    # Preserve the existing conditional order and method distributions.
    factor=.75+.25*win/np.maximum(base,1e-12)
    ranked=[];methods=np.zeros(6);total=0
    for z in triples:
        f=factor[z['order'][0]-1]
        p=float(z['p']*f);total+=p
        ranked.append([z['order'],p])
        if 'method_p' in z:methods+=np.asarray(z['method_p'])*f
    ranked.sort(key=lambda z:-z[1])
    top=[[o,float(p/total)] for o,p in ranked[:10]]
    mass=sum(z[1] for z in top[:5])
    label=grade(mass)
    ready=all(b.get('ex') is not None for b in r['boats'])
    return dict(top=top,mass=mass,grade=label,ready=ready,pick=ready and label in 'SA',
                local=v in model['local'],details=detail,methods=(methods/total).tolist())

def score(groups,key,r,orders):
    # All hit rates use paid races only, identical scope for both models.
    a=groups.setdefault(key,[0]+[[0,0] for _ in SIZES]);a[0]+=1
    for i,k in enumerate(SIZES,1):
        if r['order'] in orders[:k]:
            a[i][0]+=1;a[i][1]+=r['payout']

def evaluate(train,test,forecasts,replay=(),without_original=None):
    model=fit(train)
    control=fit(train,False) if without_original else None
    if control:control["state"]=model["state"]
    bykey={(r['date'],r['venue'],r['race']):r for r in replay}
    groups={};paid=0
    assert max(r['date'] for r in train)<min(r['date'] for r in test)
    assert len(test)==len(forecasts)
    pairs=sorted(zip(test,forecasts),key=lambda pair:pair[0]['date'])
    for _,items in groupby(pairs,key=lambda pair:pair[0]['date']):
        batch=list(items)
        for r,f in batch:
            p=predict(model,r,f[1])
            key=(r['date'],r['venue'],r['race'])
            if key in bykey:bykey[key]['screen']=p
            if not r.get('payout'):continue
            paid+=1;v=str(r['venue'])
            base=[z['order'] for z in sorted(f[1],key=lambda z:-z['p'])[:10]]
            orders=[z[0] for z in p['top']]
            if control and id(r) in without_original:
                other=predict(control,r,without_original[id(r)])
                score(groups,'without',r,[z[0] for z in other['top']])
                score(groups,'with',r,orders)
            for group in ('base','base'+v):score(groups,group,r,base)
            for group in ('all','all'+v,p['grade'] if p['ready'] else 'waiting'):
                score(groups,group,r,orders)
            if p['pick']:
                for group in ('pick','pick'+v):score(groups,group,r,orders)
        for r,f in batch:update(model['state'],r)
    return dict(start=pairs[0][0]['date'],end=pairs[-1][0]['date'],total=len(test),paid=paid,groups=groups,local=list(model['local']))
