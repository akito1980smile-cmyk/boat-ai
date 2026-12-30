"""Unofficial Boatrace Open API v1 adapter; only preview fields enter prediction."""
import json, datetime as dt, math, pathlib, time, urllib.request, urllib.error
from zoneinfo import ZoneInfo
from stage import classify
CACHE=pathlib.Path(__file__).parent/'cache'/'api-v12'
def number(x,lo,hi):
    return x if type(x) in (float,int) and math.isfinite(x) and lo<=x<=hi else None
def integer(x,lo,hi):
    return x if type(x) is int and lo<=x<=hi else None
def parse(payload,day):
    rows=[]
    for vk,venue in (payload.get('programs',{}).get('stadiums') or {}).items():
        for rk,r in (venue.get('races') or {}).items():
            v, rn=integer(r.get('stadium_number'),1,24),integer(r.get('race_number'),1,12)
            if not v or not rn or r.get('date')!=str(day) or not r.get('closed_at'): continue
            racers=r.get('racers') or {}; pre=r.get('preview') or {}; pr=pre.get('racers') or {}; res=r.get('result') or {}; rr=res.get('racers') or {}
            boats=[]
            for n in range(1,7):
                b=racers.get(str(n)) or {}; p=pr.get(str(n)) or {}; rid=integer(b.get('number'),1,99999)
                if not rid: break
                boats.append({'n':n,'id':rid,'name':b.get('name') or '', 'avg_st':number(b.get('average_start_timing'),0,.99), 'ex':number(p.get('exhibition_time'),5,10), 'st':number(p.get('start_timing'),-.99,.99), 'course':integer(p.get('course_number'),1,6), 'national':number(b.get('national_win_rate'),0,10), 'local':number(b.get('local_win_rate'),0,10), 'motor2':number(b.get('motor_top_2_percent'),0,100), 'motor3':number(b.get('motor_top_3_percent'),0,100), 'motor':integer(b.get('motor_number'),1,999), 'national2':number(b.get('national_top_2_percent'),0,100), 'national3':number(b.get('national_top_3_percent'),0,100), 'local2':number(b.get('local_top_2_percent'),0,100), 'local3':number(b.get('local_top_3_percent'),0,100), 'boat2':number(b.get('boat_top_2_percent'),0,100), 'rank':integer(b.get('rank_number'),1,10), 'flying':integer(b.get('flying_count'),0,20)})
            if len(boats)!=6: continue
            row={'subtitle':r.get('subtitle') or '', 'stage':classify(r.get('subtitle')), 'day_number':integer(r.get('day_number'),1,20),'distance':integer(r.get('distance'),500,5000),'grade':integer(r.get('grade_number'),1,6),'venue':v,'race':rn,'date':str(day),'name':r.get('title') or '', 'closed_at':r['closed_at'],'boats':boats,'wind':integer(pre.get('wind_direction_number'),1,17),'speed':number(pre.get('wind_speed'),0,50), 'wave':number(pre.get('wave_height'),0,100), 'air':number(pre.get('air_temperature'),-20,60), 'water':number(pre.get('water_temperature'),-10,60)}
            ranks=[(rr.get(str(n)) or {}).get('place_number') for n in range(1,7)]
            row['finished']=any(type(x) is int and 1<=x<=6 for x in ranks)
            row['invalid']=bool(res.get('refunds')) or '同着' in (res.get('remarks') or '') or any(x in (14,15,16) for x in ranks)
            if sorted(x for x in ranks if type(x) is int and x in (1,2,3))==[1,2,3] and not row['invalid']:
                # Reject mismatch between result and card registration when reported.
                if all((rr.get(str(b['n'])) or {}).get('number') in (None,b['id']) for b in boats):
                    row['order']=[ranks.index(i)+1 for i in (1,2,3)]
                    row['places']=ranks if all(type(x) is int for x in ranks) and sorted(ranks)==list(range(1,7)) else None
                    row['tech']=integer(res.get('technique_number'),1,6)
                    row['actual_course']=[integer((rr.get(str(n)) or {}).get('course_number'),1,6) for n in range(1,7)]
                    row['actual_st']=[number((rr.get(str(n)) or {}).get('start_timing'),-.99,.99) for n in range(1,7)]
                    ps=(res.get('payouts') or {}).get('trifecta') or []
                    if len(ps)==1 and ps[0].get('combination')=='-'.join(map(str,row['order'])) and integer(ps[0].get('amount'),1,100000000): row['payout']=ps[0]['amount']
                    payouts=(res.get('payouts') or {}).get('exacta') or []
                    row['exacta_paid']=None
                    if isinstance(payouts,list) and len(payouts)==1 and isinstance(payouts[0],dict):
                        if payouts[0].get('combination')=='-'.join(map(str,row['order'][:2])):
                            row['exacta_paid']=integer(payouts[0].get('amount'),1,100000000)
            rows.append(row)
    return rows

def fetch_with_status(day,force=False):
    today=dt.datetime.now(ZoneInfo('Asia/Tokyo')).date(); path=CACHE/f'{day}.json'
    cached=None
    if day<today and path.exists():
        try:
            candidate=json.loads(path.read_text(encoding='utf-8'))
            if isinstance(candidate,list) and candidate and all(r.get('finished') or r.get('invalid') for r in candidate):cached=candidate
        except (OSError,ValueError,TypeError,AttributeError):pass
    if cached is not None and not force and all('order' not in r or ('places' in r and ((today-day).days>32 or 'exacta_paid' in r)) for r in cached):return cached,{'state':'cache','count':len(cached)}
    root='api' if day.year>=today.year-1 else 'api-archive'
    url=f'https://boatraceopenapi.github.io/{root}/v1/{day.year}/{day:%Y%m%d}.json'
    error=None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BoatAI-Research/9.0','Cache-Control':'no-cache'}),timeout=15) as f: raw=json.load(f)
            if not isinstance(raw.get('programs',{}).get('stadiums'),dict):raise ValueError('programs.stadiums missing')
            rows=parse(raw,day)
            if not rows and raw['programs']['stadiums']:raise ValueError('programs present but no usable cards')
            now=dt.datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(timespec='seconds')
            if day<today and rows and all(r['finished'] or r['invalid'] for r in rows):
                if cached is not None and len(rows)<len(cached):raise ValueError('historical response has fewer races than cache')
                CACHE.mkdir(parents=True,exist_ok=True)
                tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8');tmp.replace(path)
            elif cached is not None:raise ValueError('historical response not complete')
            return rows,{'state':'ok' if rows else 'empty','count':len(rows),'fetched_at':now}
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
            error=f'{type(e).__name__}: {e}'
            print(f'WARN {day} attempt {attempt+1}: {error}',flush=True)
            if isinstance(e,urllib.error.HTTPError) and e.code in (403,404):break
            if attempt<2:time.sleep(2**attempt)
    if cached is not None:return cached,{'state':'fallback','count':len(cached),'error':error}
    return [],{'state':'error','count':0,'error':error}

def fetch(day):
    return fetch_with_status(day)[0]
