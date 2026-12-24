"""Original exhibition: pre-deadline snapshots only, joined by date/venue/race/boat.
Source: BOATCAST via optional boatrace/scraper-boatcast; trusted user CSV imports.
"""
import unicodedata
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

def namekey(s):return ''.join(unicodedata.normalize('NFKC',str(s or '')).split())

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
            for t,x in sorted(candidates,key=lambda z:z[0]):
                for k in FIELDS:
                    v=num(x.get(k))
                    if v is not None:
                        b[k]=v
                        b.setdefault('original_times',{})[k]=t.isoformat()
                    else:b.setdefault(k,None)
                b['original_at']=t.isoformat();b['original_source']=x.get('source','CSV')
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

def expected(v):
    if v==3:return ()
    return (FIELDS[1] if v==1 else FIELDS[0],FIELDS[2])+(() if v==12 else (FIELDS[3],))

def counts(r):
    return [sum(num(b.get(k)) is not None for b in r['boats']) for k in FIELDS]

def complete(r):
    fields=expected(r['venue'])
    return bool(fields) and len(r['boats'])==6 and all(num(b.get(k)) is not None for b in r['boats'] for k in fields)

def mode():
    if os.getenv('ORIGINAL_BOATCAST')!='true':return 'disabled'
    if not (ROOT/'vendor'/'autoload.php').is_file():return 'adapter'
    return 'enabled'

def request(r):
    p=subprocess.run(['php',str(ROOT/'original_boatcast.php'),r['date'],str(r['venue']),str(r['race'])],capture_output=True,text=True,timeout=10,check=True)
    return json.loads(p.stdout)

def save_day(day,records):
    unique={}
    for x in records:
        if not isinstance(x,dict) or x.get('source')!='BOATCAST':continue
        key=tuple(x.get(k) for k in ('date','venue','race','boat','racer_id','captured_at'))
        unique[key]=x
    CACHE.mkdir(exist_ok=True)
    p=CACHE/f'{day}.json'
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(list(unique.values()),ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    tmp.replace(p)

def collect(day,rows):
    records=load_day(day);now=datetime.now(JST);merge(rows,records,now)
    enabled=mode();start=time.monotonic()
    for r in sorted(rows,key=lambda a:a.get('closed_at','')):
        end=deadline(r);now=datetime.now(JST)
        if complete(r):state='complete'
        elif not expected(r['venue']):state='unsupported'
        elif not end or r.get('invalid'):state='invalid'
        elif r.get('finished') or end<=now:state='closed'
        elif enabled!='enabled':state=enabled
        elif day!=now.date() or end>now+timedelta(minutes=35):state='early'
        elif time.monotonic()-start>95:state='budget'
        else:
            try:
                raw=request(r);at=datetime.now(JST)
                new=parse_boatcast(r,raw,at)
                if at>=end:state='late'
                elif new:
                    records.extend(new);save_day(day,records)
                    merge([r],records,at)
                    state='complete' if complete(r) else 'partial'
                elif not isinstance(raw,dict) or (raw.get('date'),raw.get('stadium_number'),raw.get('race_number'))!=(r['date'],r['venue'],r['race']) or not isinstance(raw.get('racers'),dict):state='schema'
                elif any(isinstance(b,dict) and any(num(b.get(k)) for k in FIELDS) for b in raw['racers'].values()):state='identity'
                else:state='empty'
            except subprocess.TimeoutExpired:state='timeout'
            except subprocess.CalledProcessError:state='provider'
            except (ValueError,TypeError):state='schema'
            except OSError as exc:
                if isinstance(exc,FileNotFoundError) and exc.filename=='php':state='adapter'
                else:raise
            r['attempt_at']=datetime.now(JST).isoformat(timespec='seconds')
            print('Original',day,r['venue'],r['race'],state,flush=True)
            time.sleep(1)
        r['original_status']=state
    return rows

def coverage(rows):
    out=[dict(n=0,any=0,full=0,fields=[0]*4,expected=[k in expected(v) for k in FIELDS]) for v in range(1,25)]
    for r in rows:
        a=out[r['venue']-1];a['n']+=1
        ns=counts(r);a['any']+=int(any(ns));a['full']+=int(complete(r))
        for i,n in enumerate(ns):a['fields'][i]+=int(n==6)
    return out

def probe(history,today):
    # Historical samples are diagnostic only. Never invent a pre-deadline timestamp.
    if mode()!='enabled':return []
    byday={}
    for r in history:
        if r['venue'] not in (3,) and all(b.get('name') for b in r['boats']):
            byday.setdefault(r['date'],r)
    out=[]
    for age in (1,7,30,90,180,365,730):
        day=str(today-timedelta(days=age));r=byday.get(day)
        if not r:
            out.append(dict(day=day,state='missing'));continue
        try:
            raw=request(r)
            correct=isinstance(raw,dict) and (raw.get('date'),raw.get('stadium_number'),raw.get('race_number'))==(r['date'],r['venue'],r['race'])
            boats=raw.get('racers') if correct else None
            if not isinstance(boats,dict):state='schema'
            else:
                valid=[b for b in r['boats'] if isinstance(boats.get(str(b['n'])),dict) and namekey(boats[str(b['n'])].get('name'))==namekey(b['name']) and boats[str(b['n'])].get('entry_number')==b['n']]
                if len(valid)!=6:state='identity'
                else:state='found' if any(all(num(boats[str(b['n'])].get(k)) for b in valid) for k in FIELDS) else 'empty'
        except (OSError,ValueError,subprocess.SubprocessError):state='provider'
        out.append(dict(day=day,venue=r['venue'],race=r['race'],state=state))
        time.sleep(1)
    return out
