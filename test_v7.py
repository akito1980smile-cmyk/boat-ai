import unittest,copy
import numpy as np
from v6 import matrix
from v7 import ConditionalAI,conditional_metrics,features
from test_v6 import sample

class ConditionalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=sample(180);x,h,o=matrix(cls.r[:150]);cls.model=ConditionalAI(x,h,o);cls.x=x.reshape(150,6,-1)
    def test_joint(self):
        for p,c,t in self.model.forecasts(self.r[150:]):
            self.assertEqual(len({tuple(z['order']) for z in c}),120)
            self.assertAlmostEqual(sum(z['p'] for z in c),1)
            for i in range(6):
                self.assertAlmostEqual(sum(z['p'] for z in c if z['order'][0]==i+1),p[i])
            self.assertTrue(all(z['p']>0 for z in c))
    def test_prefix_features(self):
        a=features(self.x,np.array([0]),np.array([2]),np.array([0]));b=features(self.x,np.array([0]),np.array([2]),np.array([1]));self.assertFalse(np.array_equal(a,b,equal_nan=True))
    def test_no_outcome_input(self):
        r=copy.deepcopy(self.r[150:153]);f=self.model.forecasts(r)
        for a in r:a.update(order=[6,4,3],tech=2,actual_st=[.9]*6,actual_course=[6,5,4,3,2,1])
        self.assertEqual(f,self.model.forecasts(r))
    def test_metrics(self):
        r=self.r[150:];m=conditional_metrics(r,self.model.forecasts(r));self.assertEqual(m['n'],30);self.assertTrue(np.isfinite(m['joint_loss']));self.assertGreaterEqual(m['joint_loss'],m['third_loss'])
    def test_all_boats_context(self):
        x=self.x.copy();a=features(x,np.array([0]),np.array([2]),np.array([0]));x[0,5,7]=9.;b=features(x,np.array([0]),np.array([2]),np.array([0]));self.assertFalse(np.array_equal(a,b,equal_nan=True))
