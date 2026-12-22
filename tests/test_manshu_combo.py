import unittest
import manshu_combo as m

def race(order=(1,2,3),payout=10000,**kw):
    return dict(venue=1,grade=5,stage='一般戦',order=list(order),payout=payout,**kw)

def triples():
    return [dict(order=list(o),p=1/120) for o in sorted(m.ORDERS)]

class ComboTests(unittest.TestCase):
    def setUp(self):
        self.train=[race(payout=1500) for _ in range(60)]+[race((2,1,3),15000) for _ in range(60)]
        self.model=m.fit(self.train)

    def test_ranking_and_mass(self):
        rows=m.rank(self.model,race(),triples())
        self.assertEqual(len(rows),120)
        self.assertEqual(rows[0]['order'],[2,1,3])
        self.assertEqual(rows[0]['venue_n'],60)
        self.assertAlmostEqual(sum(c['p'] for c in rows),1)
        self.assertTrue(all(0<=c['joint_high']<=c['p'] for c in rows))
        self.assertTrue(all(a['joint_high']>=b['joint_high'] for a,b in zip(rows,rows[1:])))

    def test_no_result_leakage(self):
        a=race(); b=dict(a,order=[6,5,4],payout=999999,actual_st=[0]*6,actual_course=[6,5,4,3,2,1],tech=6)
        self.assertEqual(m.rank(self.model,a,triples()),m.rank(self.model,b,triples()))

    def test_missing_and_bounds(self):
        self.assertEqual(m.label(race(payout=9999)),0)
        self.assertEqual(m.label(race(payout=10000)),1)
        self.assertIsNone(m.label(race(payout=None)))
        self.assertIsNone(m.label(race(invalid=True)))
        self.assertFalse(m.fit(self.train[:20])['ready'])
        self.assertFalse(m.fit(self.train[:60]*2)['ready'])
        self.assertFalse(m.rank(self.model,race(),triples()[:119]))
        corrupted=triples();corrupted[0]['p']=float('nan')
        self.assertFalse(m.rank(self.model,race(),corrupted))
        self.assertFalse(m.rank(None,race(),triples()))

    def test_backoff_and_denominator(self):
        rows=m.rank(self.model,dict(race(),venue=24,grade=1),triples())
        self.assertEqual(rows[0]['venue_n'],0)
        self.assertEqual(rows[0]['context_n'],0)
        self.assertGreater(rows[0]['high_given'],0)
        self.assertLess(rows[0]['high_given'],1)
        test=[race((2,1,3)),race(payout=2000),race(payout=None)]
        report=m.report(self.model,test,[(None,triples())]*3)
        self.assertEqual(report['n'],2)
        self.assertEqual(report['high_n'],1)
        self.assertEqual(report['top'][0]['hits'],1)
        self.assertEqual(report['top'][0]['base_hits'],0)
        self.assertEqual(report['top'][0]['rate'],.5)
        self.assertEqual(report['top'][0]['coverage'],1)
        self.assertEqual(report['train_n'],120)

if __name__=='__main__':unittest.main()
