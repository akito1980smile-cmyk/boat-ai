"""Grade statistics from held-out forecasts only; missing values stay unknown."""
GRADES={1:'SG',6:'PG1',2:'G1',3:'G2',4:'G3',5:'一般',None:'不明'}
def features(r):
    g=r.get('grade'); return [int(g==k) for k in GRADES]

def summarize(rs,fs):
    n=len(rs); courses=[[0,0,0,0] for _ in range(6)]; methods=[0]*6; factors={k:[0,0] for k in ('ex','st','motor2')}; win=triple=paid=eligible=0
    for r,f in zip(rs,fs):
        order=r['order']; p,combos=f[:2]; exact=combos[0]['order']==order
        win+=max(range(6),key=lambda i:p[i])+1==order[0]; triple+=exact
        if r.get('payout') is not None: eligible+=1; paid+=r['payout'] if exact else 0
        actual=r.get('actual_course') or []
        if len(actual)==6 and set(actual)==set(range(1,7)):
            for i,c in enumerate(actual):
                a=courses[c-1]; a[0]+=1
                for j in range(1,4): a[j]+=i+1 in order[:j]
        t=r.get('tech')
        if t in range(1,7): methods[t-1]+=1
        for k,a in factors.items():
            vals=[b.get(k) for b in r['boats']]
            if len(vals)!=6 or any(v is None for v in vals) or (k=='st' and min(vals)<0):continue
            best=(max if k=='motor2' else min)(vals)
            if vals.count(best)==1:a[0]+=1;a[1]+=vals.index(best)+1==order[0]
    return dict(n=n,winner=win/n if n else None,triple=triple/n if n else None,roi=paid/(100*eligible) if eligible else None,roi_n=eligible,courses=courses,methods=methods,factors=factors)

def report(rs,fs):
    groups=[]
    for g,label in GRADES.items():
        pairs=[(r,f) for r,f in zip(rs,fs) if r.get('grade')==g]; a=[r for r,f in pairs]; b=[f for r,f in pairs]; row=dict(grade=g,label=label,**summarize(a,b)); row['venues']=[]
        for v in sorted({r['venue'] for r in a}):
            sub=[(r,f) for r,f in pairs if r['venue']==v]; s=summarize([r for r,f in sub],[f for r,f in sub]);row['venues'].append(dict(venue=v,**{k:s[k] for k in ('n','winner','triple','roi','roi_n')}))
        groups.append(row)
    return groups
