import unittest,copy,math
import numpy as np
from ml import History,training_matrix,WinnerML,calibration
from source import parse
from test_preview import fixture
from build import Model,evaluate

class V5Tests(unittest.TestCase):
    def rows(self):
        p,d,r=fixture(); a=parse(p,d)[0]; a['date']='2026-01-01';a['actual_course']=list(range(1,7));a['actual_st']=[.1]*6;a['boats'][0]['motor']=42
        b=copy.deepcopy(a);b['race']=2;b['order']=[1,2,3]
        c=copy.deepcopy(b);c['date']='2026-01-02'
        return a,b,c
    def test_day_boundary(self):
        a,b,c=self.rows();x,y,state,ordered=training_matrix([a,b,c]);np.testing.assert_equal(x[:6,6:],x[6:12,6:]);self.assertFalse(np.array_equal(x[:6],x[12:18],equal_nan=True))
    def test_outcome_not_in_vector(self):
        a,b,c=self.rows();h=History();h.update(a);q=copy.deepcopy(c);q.update(order=[6,5,4],actual_st=[.9]*6,actual_course=[6,5,4,3,2,1]);np.testing.assert_equal(h.rows(c),h.rows(q))
    def test_probs_and_marginals(self):
        a,b,c=self.rows();x,y,h,_=training_matrix([a,b]*50);m=WinnerML(x,y,h);p=m.probabilities([c])[0];self.assertAlmostEqual(sum(p),1);self.assertTrue(all(v>0 for v in p));_,t=Model().fit([a,b]).combinations(c,p);self.assertEqual(len(t),120);self.assertAlmostEqual(sum(v['p'] for v in t),1);self.assertTrue(all(abs(sum(v['p'] for v in t if v['order'][0]==i+1)-p[i])<1e-8 for i in range(6)));self.assertEqual(sum(r['n'] for r in calibration([p],[c])),6)
    def test_api_fields(self):
        p,d,r=fixture();r['racers']['1']['motor_number']=42;r['preview']['wave_height']=5;r['result']['racers']['1']['course_number']=2;a=parse(p,d)[0];self.assertEqual(a['boats'][0]['motor'],42);self.assertEqual(a['wave'],5);self.assertEqual(a['actual_course'][0],2)
