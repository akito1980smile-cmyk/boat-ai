"""Ordered two-boat finishes from the full 120-order distribution."""
from math import isfinite

SIZES = (1, 3, 5, 10)


def rank(triples):
    seen, mass = set(), {}
    for item in triples:
        order, p = tuple(item['order']), item['p']
        if (len(order) != 3 or len(set(order)) != 3 or order in seen
                or any(type(n) is not int or not 1 <= n <= 6 for n in order)
                or not isfinite(p) or p < 0):
            raise ValueError('Invalid trifecta prediction')
        seen.add(order)
        pair = order[:2]
        mass[pair] = mass.get(pair, 0.) + float(p)
    total = sum(mass.values())
    if len(seen) != 120 or abs(total-1) > 0.001:
        raise ValueError('Incomplete trifecta distribution')
    return [[a,b,mass[a,b]/total] for a,b in sorted(mass,key=lambda k:(-mass[k],k))]


def evaluate(rows, forecasts):
    groups = {}
    for r, f in zip(rows, forecasts, strict=True):
        if r.get('invalid') or len(r.get('order',[])) != 3:
            continue
        ranked = rank(f[1])
        pos = next(i for i, pair in enumerate(ranked, 1) if pair[:2] == list(r['order'][:2]))
        payout = r.get('exacta_paid')
        for key in ('all',str(r['venue'])):
            g = groups.setdefault(key,dict(n=0,paid=0,hits=[0]*4,returns=[0]*4))
            g['n'] += 1
            if payout:
                g['paid'] += 1
            for i,size in enumerate(SIZES):
                if pos <= size:
                    g['hits'][i] += 1
                    g['returns'][i] += payout or 0
    return dict(groups=groups,sizes=list(SIZES))
