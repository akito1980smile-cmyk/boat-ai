"""Combination-specific high-payout estimates from completed training races.

P(order and payout >= 10,000) = P(order) * conditional historical estimate.
No current final odds, payout, or actual order are used at inference.
"""
import math
from itertools import permutations
from grade import GRADES
from stage import stage

ORDERS=set(permutations(range(1,7),3))
THRESHOLD=10000
TOP=(1,3,5,10)

def label(r):
    p=r.get('payout')
    return int(p>=THRESHOLD) if type(p) is int and 0<p<=100000000 and not r.get('invalid') else None

def keys(r,order):
    g=r.get('grade') if r.get('grade') in GRADES else None
    v=r.get('venue')
    return (order,(v,order),(v,g,stage(r),order))

def fit(races):
    counts={}; n=positive=0
    for r in races:
        y=label(r); order=tuple(r.get('order') or ())
        if y is None or order not in ORDERS:continue
        n+=1;positive+=y
        for key in keys(r,order):
            a=counts.setdefault(key,[0,0]);a[0]+=1;a[1]+=y
    return {'n':n,'positive':positive,'counts':counts,'ready':n>=100 and min(positive,n-positive)>=10}

def estimate(model,r,order):
    if not model or not model['ready']:return None
    q=model['positive']/model['n'];ns=[]
    for key,weight in zip(keys(r,tuple(order)),(20,30,30)):
        n,h=model['counts'].get(key,(0,0)); ns.append(n)
        q=(h+weight*q)/(n+weight)
    return q,ns

def rank(model,r,triples):
    """Return all 120 probabilities ranked by joint event, or no estimate."""
    if not model or not model['ready'] or not triples:return []
    try:
        orders=[tuple(c['order']) for c in triples]
        probs=[float(c['p']) for c in triples]
        if len(orders)!=120 or set(orders)!=ORDERS or any(not math.isfinite(p) or p<0 or p>1 for p in probs) or abs(sum(probs)-1)>1e-6:return []
    except (KeyError,TypeError,ValueError):return []
    out=[]
    for order,p in zip(orders,probs):
        q,ns=estimate(model,r,order)
        out.append(dict(order=list(order),p=p,high_given=q,joint_high=p*q,history_n=ns[0],venue_n=ns[1],context_n=ns[2]))
    return sorted(out,key=lambda c:(-c['joint_high'],c['order']))

def report(model,races,forecasts):
    n=high=0; hits=[0]*len(TOP); base_hits=[0]*len(TOP); ordinary_hits=[0]*len(TOP)
    event_brier=conditional_brier=avg=0
    for r,f in zip(races,forecasts):
        y=label(r); order=r.get('order')
        if y is None or tuple(order or ()) not in ORDERS:continue
        rows=rank(model,r,f[1])
        if not rows:continue
        n+=1;high+=y
        q=sum(row['joint_high'] for row in rows);avg+=q
        event_brier+=(q-y)**2
        conditional_brier+=(estimate(model,r,order)[0]-y)**2
        base=sorted(f[1],key=lambda c:(-c['p'],c['order']))
        for i,k in enumerate(TOP):
            matched=any(row['order']==list(order) for row in rows[:k])
            ordinary_hits[i]+=matched
            hits[i]+=bool(y and matched)
            base_hits[i]+=bool(y and any(row['order']==list(order) for row in base[:k]))
    return dict(train_n=model['n'],train_positive=model['positive'],n=n,high_n=high,
                actual=high/n if n else None,pred=avg/n if n else None,
                event_brier=event_brier/n if n else None,conditional_brier=conditional_brier/n if n else None,
                top=[dict(k=k,hits=h,base_hits=b,ordinary_hits=o,rate=h/n if n else None,coverage=h/high if high else None) for k,h,b,o in zip(TOP,hits,base_hits,ordinary_hits)])
