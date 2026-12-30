import itertools
import unittest
import venue_weather as w
import exacta


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(venue=1,date='2026-01-01',order=[1,2,3],air=6,wind=5,speed=5,wave=6)]*200
        self.rows+= [dict(venue=1,date='2026-01-01',order=[2,1,3],air=30,wind=12,speed=2,wave=1)]*200
        self.model=dict(tracks=w.fit(self.rows),gate={'1':dict(weight=.5)})
        self.f=([1/6]*6,[dict(order=list(o),p=1/120,method_p=[1/720]*6)
                         for o in itertools.permutations(range(1,7),3)],[[1/6]*6]*6)

    def test_separate_venues_and_missing(self):
        for r in [dict(venue=2,air=6),dict(venue=1),dict(venue=1,air=-90,speed=100,wave=-1)]:
            self.assertIs(w.apply(self.model,r,self.f)[0],self.f)
        for key in ('wind','speed','air','wave'):
            r=dict(venue=1);r[key]=self.rows[0][key]
            new,d=w.apply(self.model,r,self.f)
            self.assertTrue(d['applied'])
            self.assertGreater(new[0][0],new[0][1])
        self.assertFalse(w.signal(w.fit(self.rows[:39])['1'],self.rows[0])[1])

    def test_joint(self):
        (win,rows,methods),d=w.apply(self.model,self.rows[0],self.f)
        self.assertAlmostEqual(sum(win),1)
        self.assertEqual(len(exacta.rank(rows)),30)
        for row in rows:self.assertAlmostEqual(row['p'],sum(row['method_p']))
        for i in range(6):
            for j in range(6):
                self.assertAlmostEqual(win[i]*methods[i][j],sum(z['method_p'][j] for z in rows if z['order'][0]==i+1))

    def test_no_result_inputs(self):
        r=self.rows[0]
        self.assertEqual(w.apply(self.model,r,self.f),w.apply(self.model,dict(r,order=[5,4,1],payout=80000),self.f))
        with self.assertRaises(AssertionError):w.calibrate(self.rows,[r],[self.f])

    def test_gate(self):
        r=dict(self.rows[0],date='2026-01-02')
        for n,order,active in [(59,[1,2,3],False),(60,[1,2,3],True),(60,[2,1,3],False)]:
            check=[dict(r,order=order)]*n
            gate=w.calibrate(self.rows,check,[self.f]*n)
            self.assertEqual(bool(gate['1']['weight']),active)
            groups,notes,updated=w.validate(dict(self.model,gate=gate),check,[self.f]*n)
            self.assertEqual(groups['all']['applied'],n if active else 0)
