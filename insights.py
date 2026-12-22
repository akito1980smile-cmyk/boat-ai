"""History-only reference tables, nearest races and fixed holdout simulation."""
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
            direction(r),r.get('speed'),r.get('wave')]+[
            b.get(key) for key in ('national','motor2','boat2') for b in boats]+[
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
            self.groups[int(v)]=(items,np.array([x[0] for x in items]),np.array([x[1] for x in items],float),np.array([x[2] for x in items],float))
    def find(self,r):
        if r['venue'] not in self.groups:return {'n':0}
        items,dates,lengths,X=self.groups[r['venue']]
        mask=dates<r['date']
        if r.get('distance') is not None:mask &= lengths==r['distance']
        ix=np.flatnonzero(mask)
        if len(ix)<30:return {'n':len(ix)}
        target=np.array(profile(r),float)
        scale=np.array([6,1,1,1,5,6]+[2]*6+[20]*12+[.15]*6)
        weight=np.array([1,1,2,1,1,1]+[.5]*6+[.25]*12+[.5]*6)
        delta=np.minimum(1,abs(X[ix]-target)/scale)
        cost=np.nan_to_num(delta,nan=1)@(weight*np.isfinite(target))
        pick=ix[np.argsort(cost,kind='stable')[:150]]
        chosen=[items[i] for i in pick]
        counts=Counter(tuple(a[3]) for a in chosen)
        paid=[a[4] for a in chosen if a[4]]
        n=len(chosen)
        alpha=.25*n/150
        ranked=[]
        for c in r['triples']:
            k=counts[tuple(c['order'])]
            ranked.append([c['order'],(1-alpha)*c['p']+alpha*k/n,k])
        ranked.sort(key=lambda x:-x[1])
        return dict(n=n,pool=len(ix),paid=len(paid),high=sum(x>=10000 for x in paid),
                    wins=[sum(x[3][0]==i for x in chosen) for i in range(1,7)],
                    top=ranked[:5],alpha=alpha,weather=bool(np.isfinite(target[3:6]).any()),
                    exhibition=bool(np.isfinite(target[-1])),examples=[[x[0],x[2][0],x[3],x[4]] for x in chosen[:3]])

def validate(train,test,forecasts,replay):
    engine=Neighbors(archive(train))
    bykey={(r['date'],r['venue'],r['race']):r for r in replay}
    scores={k:[0,0,0] for k in ('AI 1点','類似併用 1点','AI 5点','類似併用 5点')}
    eligible=0
    for r,f in zip(test,forecasts):
        near=engine.find(dict(r,triples=f[1]))
        key=(r['date'],r['venue'],r['race'])
        if key in bykey:bykey[key]['near']=near
        if not near.get('top'):continue
        eligible+=1
        if not r.get('payout'):continue
        ai=[x['order'] for x in sorted(f[1],key=lambda x:-x['p'])[:5]]
        mix=[x[0] for x in near['top']]
        for label,s in scores.items():
            size=5 if '5' in label else 1
            hit=r['order'] in (ai if label.startswith('AI') else mix)[:size]
            s[0]+=int(hit);s[1]+=100*size;s[2]+=r['payout'] if hit else 0
    return dict(total=len(test),eligible=eligible,scores=scores)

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
