import unittest,copy
import numpy as np
from v6 import matrix
from v8 import ScenarioAI,formation,scenario_metrics
from test_v6 import sample
class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=sample(180);x,h,o=matrix(cls.r[:150]);cls.model=ScenarioAI(x,h,o)
    def test_joint(self):
        for p,rows,m in self.model.forecasts(self.r[150:153]):
            self.assertEqual(len(rows),120);self.assertAlmostEqual(sum(z['p'] for z in rows),1)
            for z in rows:self.assertAlmostEqual(sum(z['method_p']),z['p'])
            for i in range(6):
                got=np.sum([z['method_p'] for z in rows if z['order'][0]==i+1],axis=0)
                np.testing.assert_allclose(got,np.array(m[i])*p[i])
    def test_no_outcome_input(self):
        r=copy.deepcopy(self.r[150:153]);f=self.model.forecasts(r)
        for a in r:a.update(order=[6,5,4],tech=5,actual_st=[.9]*6,actual_course=[6,5,4,3,2,1])
        self.assertEqual(f,self.model.forecasts(r))
    def test_formation(self):
        r=copy.deepcopy(self.r[0]);a,g=formation(r);r['boats'][0]['st']=-.1;b,h=formation(r);self.assertFalse(np.array_equal(a,b,equal_nan=True));self.assertEqual(h[1],0)
    def test_metrics(self):
        r=self.r[150:];m=scenario_metrics(r,self.model.forecasts(r));self.assertEqual(m['n'],30);self.assertTrue(np.isfinite(m['joint_method_loss']))
