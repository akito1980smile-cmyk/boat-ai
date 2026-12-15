"""Pre-race stage and preview features; held-out descriptive diagnostics."""
import math
import unicodedata
from collections import defaultdict
from grade import GRADES, summarize

STAGES=('予選','準優勝戦','優勝戦','選抜戦','一般戦','特別戦','その他','不明')

def classify(subtitle):
    s=unicodedata.normalize('NFKC',subtitle or '').replace(' ','') if isinstance(subtitle,str) else ''
    if not s:return '不明'
    for terms,label in [(('準優','準決勝'),'準優勝戦'),(('優勝戦','決勝戦'),'優勝戦'),(('選抜','選考'),'選抜戦'),(('予選','予選特賞'),'予選'),(('一般','一般戦'),'一般戦'),(('特別','特賞','ドリーム','特選'),'特別戦')]:
        if any(t in s for t in terms):return label
    return 'その他'

def stage(r):
    s=r.get('stage');return s if s in STAGES else classify(r.get('subtitle'))

def numeric(x):return float(x) if isinstance(x,(int,float)) and math.isfinite(x) else math.nan

def preview_features(r,b):
    """No result or actual-course fields used. F is not a fast legal start."""
    boats=r['boats']; st=numeric(b.get('st')); ex=numeric(b.get('ex'))
    legal=[numeric(q.get('st')) for q in boats]; legal=[x for x in legal if math.isfinite(x) and x>=0]
    times=[numeric(q.get('ex')) for q in boats];times=[x for x in times if math.isfinite(x)]
    courses=[q.get('course') for q in boats]; valid=len(courses)==6 and set(courses)==set(range(1,7))
    inner=[numeric(q.get('st')) for q in boats if valid and q['course']<=3]; outer=[numeric(q.get('st')) for q in boats if valid and q['course']>=4]
    gap=sum(outer)/3-sum(inner)/3 if len(inner)==len(outer)==3 and all(math.isfinite(x) and x>=0 for x in inner+outer) else math.nan
    return [int(stage(r)==s) for s in STAGES]+[numeric(r.get('day_number')),numeric(r.get('distance')),len(legal),len(times),int(valid),float(st<0) if math.isfinite(st) else math.nan,st-min(legal) if legal and st>=0 else math.nan,ex-min(times) if times and math.isfinite(ex) else math.nan,gap]

def completeness(r):
    b=r['boats'];return '展示完備' if len(b)==6 and all(q.get('ex') is not None and q.get('st') is not None for q in b) and {q.get('course') for q in b}==set(range(1,7)) else '展示一部欠損'

def speed_group(v):return '不明' if v is None else '0〜2' if v<3 else '3〜5' if v<6 else '6以上'

def wind_group(r):
    d=r.get('wind');s=r.get('speed')
    return '不明' if d is None or s is None else '無風' if d==17 or s==0 else '追い風' if 3<=d<=7 else '向かい風' if 11<=d<=15 else '横風寄り'

def fastest_group(r,k):
    v=[q.get(k) for q in r['boats']]
    if len(v)!=6 or any(x is None for x in v):return '欠損'
    if k=='st' and min(v)<0:return '展示Fあり'
    if v.count(min(v))!=1:return '同率'
    return '1号艇' if v.index(min(v))==0 else '2〜6号艇'

def stat(pairs):
    rs=[r for r,f in pairs];fs=[f for r,f in pairs];s=summarize(rs,fs); n=len(rs)
    baseline=sum(r['order'][0]==1 for r in rs)/n if n else None
    # Actual course is a descriptive result, not the pre-race baseline.
    return {**{k:s[k] for k in ('n','winner','triple','roi','roi_n','courses','factors','methods')},'baseline':baseline,'upset':1-baseline if n else None,'loss':sum(-math.log(max(1e-12,f[0][r['order'][0]-1])) for r,f in pairs)/n if n else None}

def report(rs,fs):
    groups=defaultdict(list)
    for r,f in zip(rs,fs):
        g=r.get('grade') if r.get('grade') in GRADES else None
        groups[g].append((r,f))
    out=[]
    for g,label in GRADES.items():
        pairs=groups[g]; row=dict(grade=g,label=label,**stat(pairs));
        for name,fn in [('stages',stage),('preview',completeness),('wind',wind_group),('speed',lambda r:speed_group(r.get('speed'))),('wave',lambda r:speed_group(r.get('wave'))),('ex_fast',lambda r:fastest_group(r,'ex')),('st_fast',lambda r:fastest_group(r,'st')),('venues',lambda r:r['venue'])]:
            sub=defaultdict(list)
            for r,f in pairs:sub[fn(r)].append((r,f))
            keys=STAGES if name=='stages' else sorted(sub)
            row[name]=[dict(label=k,**stat(sub[k])) for k in keys]
        out.append(row)
    return out
