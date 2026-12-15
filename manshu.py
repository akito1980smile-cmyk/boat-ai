"""Race-level 10,000-yen trifecta payout classifier; no outcome fields in inputs."""
import csv, math
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np
from v6 import Classifier
from grade import GRADES, features as grade_features
from stage import STAGES, stage
from original import FIELDS, has_original, timestamp, deadline, JST

THRESHOLD=10000
ROOT=Path(__file__).parent
ODDS=ROOT/'odds-data'
BASE=('ex','st','course','avg_st','national','local','motor2','motor3','national2','national3','local2','local3','boat2','rank','flying')

def value(x):
    return float(x) if type(x) in (float,int) and math.isfinite(x) else np.nan

def label(r):
    p=r.get('payout')
    return int(p>=THRESHOLD) if type(p) is int and 0<p<=100000000 and not r.get('invalid') else None

def vector(r, original=True):
    a=[value(r.get(k)) for k in ('venue','race','day_number','distance','wind','speed','wave','air','water')]+grade_features(r)
    a.extend(int(stage(r)==s) for s in STAGES)
    fields=BASE+(FIELDS if original else ())
    boats=sorted(r['boats'],key=lambda b:b['n'])
    if [b['n'] for b in boats]!=list(range(1,7)):raise ValueError('invalid boats')
    for b in boats:a.extend(value(b.get(k)) for k in fields)
    for k in ('ex','st','national','motor2')+(FIELDS if original else ()):
        vals=[value(b.get(k)) for b in boats];valid=[v for v in vals if math.isfinite(v)]
        a.extend([len(valid),max(valid)-min(valid) if valid else np.nan, vals[0]-min(valid) if valid and math.isfinite(vals[0]) else np.nan])
    return a

def fit(rs, original=True):
    pairs=[(r,label(r)) for r in rs if label(r) is not None]; n=len(pairs)
    positive=sum(y for _,y in pairs)
    # A single class or too few examples cannot establish a useful classifier.
    obj={'n':n,'positive':positive,'prior':positive/n if n else None,'original':original,'classifier':None}
    if n>=100 and min(positive,n-positive)>=10:
        obj['classifier']=Classifier(np.asarray([vector(r,original) for r,_ in pairs],dtype=np.float32),np.asarray([y for _,y in pairs],dtype=int),2)
    return obj

def predict(model,rs):
    if not model or model['classifier'] is None:return [None]*len(rs)
    if not rs:return []
    x=np.asarray([vector(r,model['original']) for r in rs],dtype=np.float32)
    return [float(v) for v in model['classifier'].predict(x)[:,1]]

def scores(pairs):
    n=len(pairs)
    if not n:return dict(n=0,actual=None,pred=None,brier=None,loss=None,accuracy=None)
    return dict(n=n,actual=sum(y for p,y in pairs)/n,pred=sum(p for p,y in pairs)/n,brier=sum((p-y)**2 for p,y in pairs)/n,loss=-sum(y*math.log(max(p,1e-12))+(1-y)*math.log(max(1-p,1e-12)) for p,y in pairs)/n,accuracy=sum((p>=.5)==bool(y) for p,y in pairs)/n)

def report(model,train,test,probs,forecasts):
    usable=[(r,p,label(r),f) for r,p,f in zip(test,probs,forecasts) if label(r) is not None]
    pairs=[(p,y) for r,p,y,f in usable if p is not None]
    prior=model['prior'];groups=defaultdict(list);bins=defaultdict(list)
    for r,p,y,f in usable:
        if p is None:continue
        bins[min(9,int(p*10))].append((p,y))
        for kind,key in [('場',r['venue']),('グレード',GRADES.get(r.get('grade'),'不明')),('レース区分',r.get('stage') or '不明')]:groups[kind,key].append((p,y))
    original_train=[r for r in train if has_original(r) and label(r) is not None]
    original_test=[(r,p,y) for r,p,y,f in usable if has_original(r) and p is not None]
    compare=[]
    if original_train and original_test:
        without=fit(train,False); old=predict(without,[r for r,p,y in original_test])
        if all(p is not None for p in old):compare=[dict(label='独自展示なし',**scores([(p,z[2]) for p,z in zip(old,original_test)])),dict(label='独自展示あり',**scores([(p,y) for r,p,y in original_test]))]
    # Diagnostic only: rank-model top combination coincided with a historical high-payout result.
    actual_high=sum(y for r,p,y,f in usable); hits=sum(y and f[1][0]['order']==r['order'] for r,p,y,f in usable if f[1]); n=len(usable)
    flagged=[(r,y,f) for r,p,y,f in usable if p is not None and p>=.5 and f[1]]
    flag_hits=[(r,y) for r,y,f in flagged if f[1][0]['order']==r['order']]
    diagnostic=dict(n=len(flagged),hits=len(flag_hits),high_hits=sum(y for r,y in flag_hits),hit_rate=len(flag_hits)/len(flagged) if flagged else None,roi=sum(r['payout'] for r,y in flag_hits)/(100*len(flagged)) if flagged else None)
    return dict(flagged_diagnostic=diagnostic,train_n=model['n'],train_positive=model['positive'],train_prior=prior,train_total=len(train),test_total=len(test),test_labeled=n,test_positive=actual_high,model=scores(pairs),baseline=scores([(prior,y) for p,y in pairs]) if prior is not None else scores([]),bins=[dict(label=f'{i*10}〜{(i+1)*10}%',**scores(v)) for i,v in sorted(bins.items())],groups=[dict(kind=k,key=v,**scores(a)) for (k,v),a in sorted(groups.items(),key=lambda x:(x[0][0],str(x[0][1])))],original_train_n=len(original_train),original_test_n=len(original_test),original_compare=compare,top_combo_high_hits=hits,top_combo_high_rate=hits/n if n else None)

def load_odds(day,rows,now=None):
    """Optional locally supplied pre-close odds snapshots; no invented or final payout odds."""
    now=now or datetime.now(JST); idx={(r['venue'],r['race']):r for r in rows}; best={}
    p=ODDS/f'{day}.csv'
    if not p.exists():return {}
    try:
        with p.open(encoding='utf-8-sig',newline='') as f:
            for x in csv.DictReader(f):
                try:
                    if x['date']!=str(day):continue
                    k=(int(x['venue']),int(x['race']));r=idx.get(k)
                    if not r or r.get('finished') or r.get('invalid'):continue
                    t=timestamp(x['captured_at']);end=deadline(r)
                    if t is None or end is None or t.date()!=day or not t<end or not t<=now or now-t>timedelta(minutes=10):continue
                    order=tuple(int(i) for i in x['combination'].split('-')); o=float(x['odds'])
                    if len(order)!=3 or len(set(order))!=3 or not set(order)<=set(range(1,7)) or not math.isfinite(o) or o<1 or o>1000000:continue
                    j=(k,t);best.setdefault(j,{})[order]=o
                except (KeyError,ValueError,TypeError,OverflowError):continue
    except (OSError,UnicodeError,csv.Error):return {}
    out={}
    for (k,t),items in sorted(best.items(),key=lambda v:v[0][1]):
        out[k]={'captured_at':t.isoformat(),'odds':{'-'.join(map(str,key)):o for key,o in items.items()},'coverage':len(items)}
    return out
