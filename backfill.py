"""Post-event BOATCAST measurements. No outcome fields in the collection plan."""
import datetime as dt
import gzip,json,os,pathlib,subprocess,time
from collections import Counter
import original as o

ROOT=pathlib.Path(__file__).parent
PLAN=ROOT/'history-plan'/'races.json.gz'
STORE=ROOT/'history-store'
DB=STORE/'observations.json.gz'
REPORT=STORE/'progress.json'
MAX_TRIES=3

def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    with (gzip.open(tmp,'wt',encoding='utf8',compresslevel=3) if path.suffix=='.gz' else tmp.open('w',encoding='utf8')) as f:
        json.dump(value,f,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    tmp.replace(path)

def read(path):
    if not path.exists():return {}
    with (gzip.open(path,'rt',encoding='utf8') if path.suffix=='.gz' else path.open(encoding='utf8')) as f:
        v=json.load(f)
    if not isinstance(v,dict):raise ValueError('Invalid history file')
    return v

def key(r):
    return f"{r['date']}/{r['venue']:02d}/{r['race']:02d}"

def make_plan(rows,today,days):
    targets={}
    for r in rows:
        if not o.expected(r['venue']) or r.get('invalid') or len(r.get('order',[]))!=3:continue
        if not 1<=(today-dt.date.fromisoformat(r['date'])).days<=days:continue
        boats=sorted(r['boats'],key=lambda b:b['n'])
        if [b['n'] for b in boats]!=[1,2,3,4,5,6]:continue
        targets[key(r)]=[[b['id'],o.namekey(b.get('name'))] for b in boats]
    return dict(asof=str(today),days=days,targets=targets)

def parse(k,boats,raw):
    date,v,r=k.split('/')
    if not isinstance(raw,dict) or (raw.get('date'),raw.get('stadium_number'),raw.get('race_number'))!=(date,int(v),int(r)):
        return {},'schema'
    racers=raw.get('racers')
    if not isinstance(racers,dict):return {},'schema'
    records=[racers.get(str(i)) for i in range(1,7)]
    if not all(isinstance(b,dict) and b.get('entry_number')==i and name and o.namekey(b.get('name'))==name for i,(b,(_,name)) in enumerate(zip(records,boats),1)):
        return {},'identity'
    fields={}
    for field in o.expected(int(v)):
        values=[o.num(b.get(field)) for b in records]
        if None not in values:fields[field]=values
    return fields,'ok' if fields else 'empty'

def same(entry,boats):
    return entry.get('ids')==[b[0] for b in boats]

def queue(plan,db,now):
    recent=[];older=[];retry=[]
    cutoff=dt.date.fromisoformat(plan['asof'])-dt.timedelta(days=30)
    for k,boats in plan['targets'].items():
        e=db.get(k,{})
        if same(e,boats):
            if e.get('state')=='done' or e['tries']>=MAX_TRIES or e['next']>now:continue
            retry.append((e['next'],k))
        else:
            (recent if dt.date.fromisoformat(k[:10])>=cutoff else older).append(k)
    # Spread the first batches across dates, venues and race numbers.
    import hashlib
    for pool in (recent,older):pool.sort(key=lambda k:hashlib.sha256(k.encode()).digest())
    retry=[k for t,k in sorted(retry,reverse=True)]
    while recent or older or retry:
        for pool in (retry,recent,older,older,older,older):
            if pool:yield pool.pop()

def progress(plan,db,now,run):
    venues=[dict(n=0,done=0,usable=0,tried=0,failed=0) for _ in range(24)]
    errors=Counter();counts=Counter()
    for k,boats in plan['targets'].items():
        row=venues[int(k.split('/')[1])-1];row['n']+=1
        e=db.get(k,{})
        if not same(e,boats):continue
        row['tried']+=1
        if e['fields']:row['usable']+=1
        for f in e['fields']:counts[f]+=1
        if e['state']=='done':row['done']+=1
        else:
            errors[e['state']]+=1
            if e['tries']>=MAX_TRIES:row['failed']+=1
    return dict(asof=plan['asof'],days=plan['days'],updated=now,venues=venues,errors=dict(errors),counts=dict(counts),run=run)

def batch(plan,db,limit=90,fetch=o.request,clock=time.time,sleep=time.sleep,save=True):
    start=clock();run=dict(attempts=0,new=0,stopped=False);consecutive=0
    for k in queue(plan,db,start):
        if run['attempts']>=limit or clock()-start>480:break
        boats=plan['targets'][k];date,v,r=k.split('/')
        prior=db.get(k,{})
        if not same(prior,boats):prior={}
        fields=prior.get('fields',{}).copy()
        try:
            raw=fetch(dict(date=date,venue=int(v),race=int(r)))
            vals,reason=parse(k,boats,raw)
        except (subprocess.SubprocessError,OSError,ValueError):
            vals,reason={},'provider'
        consecutive=consecutive+1 if reason in ('provider','schema','identity') else 0
        if vals and not fields:run['new']+=1
        stamp=clock();times=prior.get('times',{}).copy()
        for name,values in vals.items():
            if name not in fields:fields[name]=values;times[name]=stamp
        done=all(f in fields for f in o.expected(int(v)))
        tries=prior.get('tries',0)+1
        db[k]=dict(ids=[b[0] for b in boats],fields=fields,times=times,tries=tries,
                   state='done' if done else 'partial' if fields else reason,
                   next=stamp+(1800 if tries==1 else 21600),checked=stamp)
        run['attempts']+=1
        if consecutive>=5:run['stopped']=True;break
        sleep(2)
    report=progress(plan,db,clock(),run)
    if save:
        if run['attempts']:dump(DB,db)
        dump(REPORT,report)
    return report

def attach(rows,db):
    # Only the auxiliary training pass receives these fields. Never edit a live snapshot.
    changed=set();counts=Counter()
    for r in rows:
        e=db.get(key(r),{})
        if e.get('ids')!=[b['id'] for b in r['boats']]:continue
        for field,vals in e['fields'].items():
            if field not in o.FIELDS or len(vals)!=6 or not all(o.num(x) for x in vals):continue
            if any(o.num(b.get(field)) is not None for b in r['boats']):continue
            for b,x in zip(r['boats'],vals):b[field]=float(x)
            counts[field]+=1;changed.add(key(r))
    return changed,dict(counts)

def train_extra(history,train,test,forecasts,db):
    import selection
    changed,fields=attach(history,db)
    nt=sum(key(r) in changed for r in train)
    nv=sum(key(r) in changed for r in test)
    result=dict(train=nt,test=nv,fields=fields,groups={})
    if not nt or not nv:return result
    on=selection.fit(train);off=selection.fit(train,False)
    off['state']=on['state']
    result['counts']=on['meta']['counts']
    from itertools import groupby
    for _,group in groupby(sorted(zip(test,forecasts),key=lambda x:x[0]['date']),key=lambda x:x[0]['date']):
        items=list(group)
        for r,f in items:
            if key(r) not in changed or not r.get('payout'):continue
            for label,model in [('on',on),('off',off)]:
                predicted=selection.predict(model,r,f[1])
                selection.score(result['groups'],label,r,[x[0] for x in predicted['top']])
        for r,_ in items:selection.update(on['state'],r)
    return result

if __name__=='__main__':
    plan=read(PLAN)
    if not plan.get('targets'):print('Waiting for the first training plan.')
    else:
        if o.mode()!='enabled':raise RuntimeError('BOATCAST adapter unavailable')
        db=read(DB)
        import capture
        capture.merge_post(db,plan)
        if db:dump(DB,db)
        summary=batch(plan,db,min(180,max(1,int(os.getenv('BATCH_SIZE','90')))))
        print(summary['run'],summary['errors'],flush=True)
