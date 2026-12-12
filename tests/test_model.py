import unittest
from build import Model,evaluate

def race():
    return {'venue':1,'boats':[{'n':i,'id':100+i} for i in range(1,7)],'order':[1,2,3],'payout':1000}
class ModelTests(unittest.TestCase):
    def test_probabilities(self):
        r=race(); model=Model().fit([r]*200); p,c=model.predict(r)
        self.assertAlmostEqual(sum(p),1); self.assertEqual(len(c),120); self.assertAlmostEqual(sum(x['p'] for x in c),1)
        self.assertEqual(p.index(max(p)),0); self.assertEqual(len(set(tuple(x['order']) for x in c)),120)
    def test_evaluation(self):
        r=race(); m=evaluate(Model().fit([r]*100),[r]); self.assertEqual(m['n'],1); self.assertEqual(m['winner'],1); self.assertEqual(m['roi_n'],1)
    def test_empty(self): self.assertIsNone(evaluate(Model(),[])['winner'])
    def test_upset_marginals(self):
        r=race(); history=[dict(r,order=[2,3,1]) for _ in range(100)]+[dict(r,order=[3,1,2]) for _ in range(30)]
        p,cs=Model().fit(history).predict(r)
        self.assertAlmostEqual(sum(c['p'] for c in cs),1)
        for n in range(1,7):
            self.assertAlmostEqual(sum(c['p'] for c in cs if c['order'][0]==n),p[n-1])
        non=[c for c in cs if c['order'][0]!=1]; q=sum(c['p'] for c in non)
        self.assertEqual(len(non),100); self.assertAlmostEqual(q,1-p[0]); self.assertTrue(all(c['p']>0 for c in cs))
        self.assertGreater(sum(c['p'] for c in cs if c['order'][0]==2 and c['order'][2]==1)/p[1],.6)
    def test_upset_metrics(self):
        r=race(); r2=dict(r,order=[2,3,1]); model=Model().fit([r2]*200)
        m=evaluate(model,[r,r2])['upset']; self.assertEqual(m['n'],1); self.assertEqual(m['observed'],.5); self.assertEqual(m['winner'],1); self.assertEqual(m['one_rank'],1); self.assertTrue(0<=m['brier']<=1)
        self.assertIsNone(evaluate(model,[r])['upset']['winner'])
