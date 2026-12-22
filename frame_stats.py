"""Descriptive historical rates, not prediction features."""
def report(history):
    venues=[dict(venue=v,n=0,course_n=0,frames=[[0]*4 for _ in range(6)],courses=[[0]*4 for _ in range(6)]) for v in range(1,25)]
    seen=set()
    for r in history:
        v=r.get('venue'); order=r.get('order') or []; key=(r.get('date'),v,r.get('race'))
        if type(v) is not int or not 1<=v<=24 or len(order)!=3 or len(set(order))!=3 or not all(type(x) is int and 1<=x<=6 for x in order) or r.get('invalid') or key in seen: continue
        if sorted(b.get('n',0) for b in r.get('boats',[]))!=list(range(1,7)):continue
        seen.add(key); row=venues[v-1]; row['n']+=1
        actual=r.get('actual_course') or []
        valid=len(actual)==6 and all(type(c) is int for c in actual) and set(actual)==set(range(1,7))
        row['course_n']+=int(valid)
        for n in range(1,7):
            for a in [row['frames'][n-1]]+([row['courses'][actual[n-1]-1]] if valid else []):
                a[0]+=1
                for k in range(1,4): a[k]+=int(n in order[:k])
    return venues

def results_csv(history):
    lines = ['date,venue,race,first,second,third,payout']
    seen = set()
    for r in history:
        key = (r['date'], r['venue'], r['race'])
        order = r.get('order', [])
        if key in seen or r.get('invalid') or len(order)!=3 or len(set(order))!=3 or not set(order)<=set(range(1,7)):
            continue
        seen.add(key)
        lines.append(','.join(map(str, (*key, *order, r.get('payout') or ''))))
    return '\n'.join(lines)+'\n'
