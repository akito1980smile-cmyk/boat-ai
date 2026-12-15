"""Original exhibition: pre-deadline snapshots only, joined by date/venue/race/boat.
Source: BOATCAST via optional boatrace/scraper-boatcast; trusted user CSV imports.
"""
import csv, json, math, os, pathlib, subprocess, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).parent
CACHE=ROOT/'original-cache'
IMPORT=ROOT/'original-data'
JST=ZoneInfo('Asia/Tokyo')
FIELDS=('lap_time','half_lap_time','turn_time','straight_time')
LABELS=('一周','半周','回り足','直線')

def num(v):
    try:
        if isinstance(v,bool):return None
        x=float(v)
        return x if math.isfinite(x) and 0<x<120 else None
    except (TypeError,ValueError):return None

def timestamp(v):
    try:
        x=datetime.fromisoformat(v)
        return x.astimezone(JST) if x.tzinfo is not None else None
    except (ValueError,TypeError):return None

def deadline(r):
    try:
        x=datetime.fromisoformat(r['closed_at']);return x.replace(tzinfo=JST) if x.tzinfo is None else x.astimezone(JST)
    except (ValueError,TypeError,KeyError):return None

def namekey(s):return ''.join(str(s or '').split())

def load_day(day):
    records=[]
    p=CACHE/f'{day}.json'
    if p.exists():
        try:records=json.loads(p.read_text(encoding='utf-8'))
        except (ValueError,OSError):pass
    if not isinstance(records,list):records=[]
    p=IMPORT/f'{day}.csv'
    if p.exists():
        try:
            with p.open(encoding='utf-8-sig',newline='') as f:
                for x in csv.DictReader(f):
                    try:
                        records.append(dict(date=x['date'],venue=int(x['venue']),race=int(x['race']),boat=int(x['boat']),racer_id=int(x['racer_id']),captured_at=x['captured_at'],source='CSV',**{k:num(x.get(k)) for k in FIELDS}))
                    except (KeyError,ValueError,TypeError):continue
        except (OSError,UnicodeError,csv.Error):pass
    return records if isinstance(records,list) else []

def merge(rows,records,now=None):
    idx={}
    for x in records:
        if not isinstance(x,dict) or not any(num(x.get(k)) is not None for k in FIELDS):continue
        t=timestamp(x.get('captured_at'))
        if t is None or (now is not None and t>now):continue
        idx.setdefault((x.get('date'),x.get('venue'),x.get('race'),x.get('boat')),[]).append((t,x))
    for r in rows:
        end=deadline(r)
        if end is None:continue
        for b in r['boats']:
            candidates=[(t,x) for t,x in idx.get((r['date'],r['venue'],r['race'],b['n']),[]) if t.date().isoformat()==r['date'] and t<end and x.get('racer_id')==b['id']]
            if not candidates:continue
            t,x=max(candidates,key=lambda z:z[0]);b.update({k:num(x.get(k)) for k in FIELDS});b['original_at']=t.isoformat();b['original_source']=x.get('source','CSV')
    return rows

def parse_boatcast(r,raw,at):
    if not isinstance(raw,dict) or raw.get('date')!=r['date'] or raw.get('stadium_number')!=r['venue'] or raw.get('race_number')!=r['race']:return []
    if deadline(r) is None or at>=deadline(r):return []
    racers=raw.get('racers');out=[]
    if not isinstance(racers,dict):return []
    for b in r['boats']:
        x=racers.get(str(b['n']))
        if not isinstance(x,dict) or x.get('entry_number')!=b['n'] or not namekey(b.get('name')) or namekey(x.get('name'))!=namekey(b.get('name')):continue
        vals={k:num(x.get(k)) for k in FIELDS}
        if any(v is not None for v in vals.values()):out.append(dict(date=r['date'],venue=r['venue'],race=r['race'],boat=b['n'],racer_id=b['id'],captured_at=at.isoformat(),source='BOATCAST',**vals))
    return out

def collect(day,rows):
    records=load_day(day);now=datetime.now(JST);merge(rows,records,now)
    if os.environ.get('ORIGINAL_BOATCAST')!='true' or not (ROOT/'vendor'/'autoload.php').exists() or day!=now.date():return rows
    start=time.monotonic();new=[]
    # Only upcoming races within 35 minutes, not completed, and not already fully captured.
    for r in sorted(rows,key=lambda x:x.get('closed_at','')):
        end=deadline(r); now=datetime.now(JST)
        if time.monotonic()-start>100:break
        if not end or not now<end<=now+timedelta(minutes=35) or r.get('finished') or r.get('invalid') or r['venue']==3:continue
        if all(b.get('original_at') for b in r['boats']):continue
        if not any(b.get('ex') is not None for b in r['boats']):continue
        try:
            p=subprocess.run(['php',str(ROOT/'original_boatcast.php'),str(day),str(r['venue']),str(r['race'])],capture_output=True,text=True,timeout=12,check=True)
            new.extend(parse_boatcast(r,json.loads(p.stdout),datetime.now(JST)))
        except (OSError,ValueError,subprocess.SubprocessError) as e:print(f'WARN original {day} {r["venue"]}/{r["race"]}: {type(e).__name__}',flush=True)
        time.sleep(1)
    if new:
        CACHE.mkdir(exist_ok=True);p=CACHE/f'{day}.json';tmp=p.with_suffix('.tmp')
        # Save only BOATCAST observations; imported CSVs remain in their own directory.
        kept=[x for x in records if isinstance(x,dict) and x.get('source')=='BOATCAST']+new
        tmp.write_text(json.dumps(kept,ensure_ascii=False),encoding='utf-8');tmp.replace(p)
        merge(rows,new,datetime.now(JST))
    return rows

def features(r,b):
    out=[]
    for k in FIELDS:
        x=num(b.get(k));a=[num(q.get(k)) for q in r['boats']];a=[v for v in a if v is not None]
        full=len(a)==6 and x is not None
        out.extend([x if x is not None else math.nan, x-min(a) if full else math.nan, sum(y<x for y in a)+1 if full else math.nan,len(a)])
    return out

def report(rs,fs=None):
    from grade import GRADES
    groups=[('全体',rs)]+[(label,[r for r in rs if r.get('grade')==g]) for g,label in GRADES.items()]
    out=[]
    for label,rows in groups:
        measures=[]
        for k,title in zip(('ex',)+FIELDS,('展示タイム',)+LABELS):
            full=unique=wins=top2=top3=present=0
            for r in rows:
                a=[num(b.get(k)) for b in r['boats']];present+=sum(x is not None for x in a)
                if len(a)!=6 or any(x is None for x in a):continue
                full+=1
                if a.count(min(a))!=1:continue
                unique+=1;n=r['boats'][a.index(min(a))]['n'];wins+=n==r['order'][0];top2+=n in r['order'][:2];top3+=n in r['order'][:3]
            measures.append(dict(label=title,present=present,full=full,n=unique,winner=wins/unique if unique else None,top2=top2/unique if unique else None,top3=top3/unique if unique else None))
        out.append(dict(label=label,n=len(rows),measures=measures))
    return out

def has_original(r):return any(num(b.get(k)) is not None for b in r['boats'] for k in FIELDS)
