"""Venue-specific, shrunken finish distributions from pre-race observations only."""
import math
from collections import defaultdict
import exacta

MIN_GROUP = 40
MIN_TRACK = 300
MIN_CHECK = 60


def conditions(r):
    d,s,t,w = (r.get(k) for k in ('wind','speed','air','wave'))
    def valid(x,low,high):
        return type(x) in (int,float) and low <= x <= high
    speed = valid(s,0,50)
    # Same course-relative direction groups as the preview panel.
    direction = ('無風' if speed and s==0 or d==17 else
                 None if type(d)!=int or not 1<=d<=16 else
                 '追い風' if 3<=d<=7 else '向かい風' if 11<=d<=15 else '横風寄り')
    return [
        direction,
        None if not speed else '風速 2m/s未満' if s<2 else '風速 2〜4m/s未満' if s<4 else '風速 4〜6m/s未満' if s<6 else '風速 6m/s以上',
        None if not valid(t,-20,60) else '気温 10℃未満' if t<10 else '気温 10〜20℃未満' if t<20 else '気温 20〜30℃未満' if t<30 else '気温 30℃以上',
        None if not valid(w,0,100) else '波高 2cm以下' if w<=2 else '波高 2超〜5cm' if w<=5 else '波高 5cm超'
    ]


def fit(rows):
    tracks = {}
    for r in rows:
        order = r.get('order') or []
        if r.get('invalid') or len(order)!=3 or len(set(order))!=3 or not set(order)<=set(range(1,7)):
            continue
        track = tracks.setdefault(str(r['venue']),{})
        for label in ['全条件',*conditions(r)]:
            if label is None:
                continue
            counts = track.setdefault(label,[0]*19)
            counts[0]+=1
            for pos,boat in enumerate(order):
                counts[6*pos+boat]+=1
    return tracks


def signal(track,r):
    base = track.get('全条件',[0]*19)
    effects = [0.]*18
    used = []
    if base[0]>=MIN_TRACK:
        for label in conditions(r):
            counts = track.get(label)
            if not counts or counts[0]<MIN_GROUP:
                continue
            used.append(label)
            for i in range(18):
                normal=(base[i+1]+2)/(base[0]+12)
                rate=(counts[i+1]+200*normal)/(counts[0]+200)
                effects[i]+=max(-.35,min(.35,math.log(rate/normal)))
    # Keep the weight of a single observation small even with missing fields.
    return [x/4 for x in effects],used


def adjust(track,r,forecast,strength):
    effects,used = signal(track,r)
    if not used or not strength:
        return forecast,used
    old,rows,methods=forecast
    result=[]
    joint=[[0.]*6 for _ in range(6)]
    for z in rows:
        a,b,c=z['order']
        factor=math.exp(strength*(effects[a-1]+.7*effects[b+5]+.4*effects[c+11]))
        values=[float(x)*factor for x in z['method_p']]
        result.append(dict(order=z['order'],p=float(z['p'])*factor,method_p=values))
        for i,x in enumerate(values):
            joint[a-1][i]+=x
    total=sum(z['p'] for z in result)
    win=[0.]*6
    for z in result:
        z['p']/=total
        win[z['order'][0]-1]+=z['p']
        z['method_p']=[x/total for x in z['method_p']]
    cond=[[x/sum(row) for x in row] if sum(row)>0 else methods[i] for i,row in enumerate(joint)]
    return (win,sorted(result,key=lambda z:-z['p']),cond),used


def loss(r,forecast):
    p=next(z['p'] for z in forecast[1] if list(z['order'])==list(r['order']))
    return -math.log(max(p,1e-15))


def calibrate(older,check,forecasts):
    if not older or not check:
        return {}
    assert max(r['date'] for r in older)<min(r['date'] for r in check)
    tracks=fit(older)
    scores=defaultdict(lambda:[0,0.])
    for r,f in zip(check,forecasts,strict=True):
        key=str(r['venue'])
        new,used=adjust(tracks.get(key,{}),r,f,.5)
        if used:
            scores[key][0]+=1
            scores[key][1]+=loss(r,f)-loss(r,new)
    return {k:dict(n=n,gain=gain,weight=.5 if n>=MIN_CHECK and gain>0 else 0.) for k,(n,gain) in scores.items()}


def apply(model,r,forecast):
    key=str(r['venue'])
    track=model['tracks'].get(key,{})
    strength=model['gate'].get(key,{}).get('weight',0.)
    new,used=adjust(track,r,forecast,strength)
    detail=dict(used=used,applied=bool(used and strength),before=[float(x) for x in forecast[0]],
                counts={label:track.get(label,[0]*19)[:7] for label in ['全条件',*conditions(r)] if label})
    return new,detail


def validate(model,test,forecasts):
    groups={}
    reports=[]
    adjusted=[]
    for r,old in zip(test,forecasts,strict=True):
        new,detail=apply(model,r,old)
        reports.append(detail)
        adjusted.append(new)
        scores=[]
        for f in (old,new):
            scores.append([int(max(range(6),key=lambda i:f[0][i])+1==r['order'][0]),
                           int(exacta.rank(f[1])[0][:2]==r['order'][:2]),
                           int(f[1][0]['order']==r['order']),loss(r,f)])
        for key in ('all',str(r['venue'])):
            g=groups.setdefault(key,dict(n=0,applied=0,before=[0,0,0,0.],after=[0,0,0,0.]))
            g['n']+=1
            g['applied']+=int(detail['applied'])
            for label,values in zip(('before','after'),scores):
                for i,value in enumerate(values):
                    g[label][i]+=value
    return groups,reports,adjusted
