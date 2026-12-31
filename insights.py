"""History-only reference tables, venue frequencies and fixed holdout simulation."""
from collections import Counter, defaultdict
import numpy as np
from stage import STAGES, stage

def direction(r):
    w=r.get('wind')
    if w==17 or r.get('speed')==0:return 0
    if w is None:return None
    return 1 if 3<=w<=7 else 2 if 11<=w<=15 else 3

def profile(r):
    boats=r['boats']
    times=[b.get('ex') for b in boats]
    center=sum(times)/6 if None not in times else None
    return [r['race'],r.get('grade'),STAGES.index(stage(r)) if stage(r)!='不明' else None,
            direction(r),r.get('speed'),r.get('wave'),r.get('air')]+[
            b.get(key) for key in ('local','motor2','boat2') for b in boats]+[
            x-center if center is not None else None for x in times]

def archive(rows):
    groups=defaultdict(list)
    seen=set()
    for r in rows:
        key=(r['venue'],r['date'],r['race'])
        if key in seen or r.get('invalid') or 'order' not in r:continue
        seen.add(key)
        groups[str(r['venue'])].append([r['date'],r.get('distance'),profile(r),r['order'],r.get('payout')])
    return dict(groups)

class Neighbors:
    def __init__(self,groups):
        self.groups={}
        for v,items in groups.items():
            if not items:continue
            items=sorted(items,key=lambda x:x[0],reverse=True)
            orders=np.array([x[3] for x in items],int)
            codes=orders @ np.array([100,10,1])
            self.groups[int(v)]=(np.array([x[0] for x in items]),np.array([x[1] for x in items],float),
                                 np.array([x[2] for x in items],float),codes,np.array([x[4] or 0 for x in items]))
    def find(self,r):
        if r['venue'] not in self.groups:return {'n':0}
        dates,lengths,X,codes,payouts=self.groups[r['venue']]
        mask=dates<r['date']
        if r.get('distance') is not None:mask &= lengths==r['distance']
        ix=np.flatnonzero(mask)
        n=len(ix)
        if n<30:return {'n':n}
        # Every eligible race contributes. No national forecasts or top-k cutoff.
        target=np.array(profile(r),float)
        scale=np.array([6,1,1,1,5,6,10]+[2]*6+[20]*12+[.15]*6)
        weight=np.array([1,1,2,1,1,1,1]+[.5]*6+[.25]*12+[.5]*6)
        delta=np.minimum(1,abs(X[ix]-target)/scale)
        active=weight*np.isfinite(target)
        cost=(np.where(np.isnan(delta),1,delta)*active).sum(axis=1)/active.sum()
        weights=np.exp(-6*cost)
        counts=np.bincount(codes[ix])
        freq=np.bincount(codes[ix],weights=weights)/weights.sum()
        best=sorted(np.flatnonzero(counts),key=lambda k:(-freq[k],-counts[k],k))[:5]
        top=[[list(map(int,str(k))),float(freq[k]),int(counts[k])] for k in best]
        paid=payouts[ix]
        return dict(n=n,pool=n,start=str(dates[ix[-1]]),end=str(dates[ix[0]]),
                    paid=int(np.count_nonzero(paid>0)),high=int(np.count_nonzero(paid>=10000)),
                    wins=np.bincount(codes[ix]//100,minlength=7)[1:].tolist(),
                    top=top,weather=bool(np.isfinite(target[3:7]).any()),
                    exhibition=bool(np.isfinite(target[-1])))

def validate(train,test,forecasts,replay):
    engine=Neighbors(archive(train))
    bykey={(r['date'],r['venue'],r['race']):r for r in replay}
    def blank():return {k:[0,0,0] for k in ('AI 1点','場別 1点','AI 5点','場別 5点')}
    scores=blank();venues={}
    eligible=0
    for r,f in zip(test,forecasts):
        near=engine.find(r)
        key=(r['date'],r['venue'],r['race'])
        if key in bykey:bykey[key]['near']=near
        if not near.get('top'):continue
        eligible+=1
        if not r.get('payout'):continue
        ai=[x['order'] for x in sorted(f[1],key=lambda x:-x['p'])[:5]]
        local=venues.setdefault(str(r['venue']),blank())
        mix=[x[0] for x in near['top']]
        for label,s in scores.items():
            size=5 if '5' in label else 1
            hit=r['order'] in (ai if label.startswith('AI') else mix)[:size]
            for row in (s,local[label]):
                row[0]+=int(hit);row[1]+=100*len((ai if label.startswith('AI') else mix)[:size]);row[2]+=r['payout'] if hit else 0
    return dict(total=len(test),eligible=eligible,scores=scores,venues=venues)

def summary(rows):
    venues={}
    players=defaultdict(lambda:[[0,0,0] for _ in range(6)])
    for r in rows:
        v=venues.setdefault(str(r['venue']),dict(n=0,orders=Counter(),conditions={},equipment={},times=[]))
        order=r['order']; v['n']+=1
        v['orders']['-'.join(map(str,order))]+=1
        w=direction(r);speed=r.get('speed'); wave=r.get('wave')
        labels=['全体',('無風','追い風','向かい風','横風')[w] if w is not None else None,
                None if speed is None else '風速 2m/s以下' if speed<=2 else '風速 2超〜5m/s' if speed<=5 else '風速 5m/s超',
                None if wave is None else '波 2cm以下' if wave<=2 else '波 2超〜5cm' if wave<=5 else '波 5cm超',
                str(r['race'])+'R',stage(r)]
        for label in labels:
            if not label:continue
            a=v['conditions'].setdefault(label,[0,0,0,0])
            a[0]+=1;a[1]+=int(order[0]==1)
            if r.get('payout'):a[2]+=1;a[3]+=int(r['payout']>=10000)
        courses=r.get('actual_course') or []
        valid=len(courses)==6 and set(courses)==set(range(1,7))
        for b in r['boats']:
            n=b['n'];win=int(n==order[0]);top=int(n in order)
            if valid:
                a=players[str(b['id'])][courses[n-1]-1]
                a[0]+=1;a[1]+=win;a[2]+=top
            for k,label in [('motor2','モーター'),('boat2','ボート')]:
                rate=b.get(k)
                if rate is None:continue
                band='30%未満' if rate<30 else '30〜40%未満' if rate<40 else '40%以上'
                a=v['equipment'].setdefault(label+' '+band,[0,0,0])
                a[0]+=1;a[1]+=win;a[2]+=top
            if r.get('places') and all(x.get('ex') is not None for x in r['boats']):v['times'].append((b['ex'],r['places'][n-1]))
    for v in venues.values():
        t=v.pop('times');v['time_n']=len(t);v['corr']=None
        if len(t)>=30:
            x,y=np.array(t).T
            if np.ptp(x) and np.ptp(y):v['corr']=float(np.corrcoef(x,y)[0,1])
    return dict(venues=venues,players=dict(players))
