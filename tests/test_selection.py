import unittest,copy,itertools
from test_v6 import sample
import selection as s
from build import wind_group

class Selection(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual([s.grade(x) for x in (.55,.45,.35,.25,.249)],list('SABCD'))
        self.assertEqual(wind_group(dict(wind=17,speed=1))[0],'calm')
    def test_30_days(self):
        a=sample(1)[0];state=s.empty()
        for day in ('2024-12-31','2025-01-01','2025-01-30','2025-01-31'):
            s.update(state,dict(a,date=day))
        x,d=s.features(state,dict(a,date='2025-01-31'))
        self.assertEqual(d[0][5],2)
        self.assertEqual(s.features(state,dict(a,date='2025-01-31',venue=2))[1][0][5],0)
    def test_course(self):
        r=sample(1)[0];state=s.empty();r['actual_course']=[2,1,3,4,5,6]
        r['actual_st'][0]=-.1;s.update(state,r)
        r['boats'][0]['course']=2
        d=s.features(state,r)[1][0]
        self.assertEqual(d[:4],[2,1,0,None])
        self.assertEqual(d[9],[0,1,0,0,0,0])
    def test_training(self):
        rows=sample(310)
        for r in rows:
            for b in r['boats']:b['lap_time']=36 if b['n']==r['order'][0] else 36.2
        m=s.fit(rows)
        self.assertIn('1',m['local'])
        self.assertLess(m['meta']['weights'][0],0)
        self.assertEqual(m['meta']['counts'],[310,0,0,0])
        self.assertEqual(s.fit(rows[:90])['meta']['weights'],[0]*4)
    def test_screen(self):
        rows=sample(60)
        m=s.fit(rows[:45])
        combos=[dict(order=list(o),p=.95 if j==0 else .05/119) for j,o in enumerate(itertools.permutations(range(1,7),3))]
        r=rows[48]
        pred=s.predict(m,r,combos)
        self.assertTrue(pred['pick'])
        r['boats'][0]['ex']=None
        self.assertFalse(s.predict(m,r,combos)['pick'])
        self.assertFalse(s.predict(m,rows[49],[dict(c,p=1/120) for c in combos])['pick'])
        rows[50]['payout']=None
        q=s.evaluate(rows[:45],rows[48:51],[(None,combos)]*3)
        self.assertEqual(q['paid'],2)
        self.assertEqual(q['groups']['pick'][0],1)
        self.assertEqual(q['groups']['waiting'][0],1)
        with self.assertRaises(AssertionError):s.evaluate(rows,rows[48:51],[(None,combos)]*3)
    def test_stakes(self):
        groups={};orders=[list(o) for o in itertools.permutations(range(1,7),3)]
        s.score(groups,'A',dict(order=orders[3],payout=980),orders)
        self.assertEqual(groups['A'],[1,[0,0],[0,0],[1,980],[1,980]])
