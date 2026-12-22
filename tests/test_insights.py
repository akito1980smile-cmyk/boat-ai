import unittest,json
from test_v6 import sample
from insights import Neighbors, archive, summary,validate

class Insights(unittest.TestCase):
    def setUp(self):
        self.rows=sample(151)
        self.target=dict(self.rows[-1],date='2026-01-01',distance=1800,triples=[dict(order=[1,2,3],p=.7),dict(order=[3,1,2],p=.3)])
        for r in self.rows:
            r.update(distance=1800,order=[1,2,3],places=list(range(1,7)),payout=10000)
    def test_history(self):
        bad=[dict(self.rows[0],venue=2),dict(self.rows[1],date='2026-01-01'),dict(self.rows[2],distance=1200),dict(self.rows[3],date='2027-01-01')]
        near=Neighbors(json.loads(json.dumps(archive(self.rows+bad+self.rows)))).find(self.target)
        self.assertEqual((near['pool'],near['n'],near['wins'][0]),(151,150,150))
        self.assertAlmostEqual(near['top'][0][1],.775)
        self.assertEqual(near['high'],150)
    def test_small(self):
        self.assertNotIn('top',Neighbors(archive(self.rows[:29])).find(self.target))
    def test_course(self):
        self.rows[0]['actual_course']=[2,1,3,4,5,6]
        stats=summary(self.rows)
        self.assertEqual(stats['players']['101'][1],[1,1,1])
        self.assertAlmostEqual(stats['venues']['1']['corr'],1)
        self.assertEqual(stats['venues']['1']['conditions']['全体'],[151,151,151,151])
    def test_return(self):
        one=dict(self.target,order=[1,2,3],payout=900)
        two=dict(self.target,order=[6,1,3],payout=500)
        other=dict(self.target,order=[1,2,3],payout=None)
        test=[one,two,other]
        f=[(None,self.target['triples'])]*3
        s=validate(self.rows,test,f,[])
        self.assertEqual(s['scores']['AI 1点'],[1,200,900])
        self.assertEqual(s['scores']['類似併用 5点'],[1,1000,900])
