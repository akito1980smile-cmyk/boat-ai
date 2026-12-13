import unittest,copy,datetime as dt
import numpy as np
from source import parse
from test_preview import fixture
from v6 import RecentHistory,RankAI,matrix,joint
from build import evaluate,Model

def sample(n=120):
    p,d,r=fixture();a=parse(p,d)[0];a['actual_course']=list(range(1,7));a['actual_st']=[.15]*6
    out=[]
    for i in range(n):
        b=copy.deepcopy(a);b['date']=str(dt.date(2025,1,1)+dt.timedelta(days=i//3));b['race']=i%3+1;b['order']=[i%6+1,(i+1)%6+1,(i+2)%6+1];b['tech']=i%6+1;b['boats'][0]['motor']=12;b['boats'][0]['motor2']=35
        out.append(b)
    return out

class V6Tests(unittest.TestCase):
    def test_joint(self):
        p=np.array([.5,.2,.1,.1,.05,.05]);q=joint(p,np.arange(1,7),np.arange(6,0,-1));self.assertEqual(len(q),120);self.assertAlmostEqual(sum(c['p'] for c in q),1);self.assertEqual(len({tuple(c['order']) for c in q}),120)
        for i in range(6):self.assertAlmostEqual(sum(c['p'] for c in q if c['order'][0]==i+1),p[i])
    def test_leakage(self):
        r=sample(9);a=copy.deepcopy(r);a[0]['order']=[6,5,4];a[0]['actual_st']=[.9]*6;x,_,_=matrix(r);y,_,_=matrix(a);np.testing.assert_equal(x[:18],y[:18]);self.assertFalse(np.array_equal(x[18:],y[18:],equal_nan=True))
    def test_motor_reset_proxy(self):
        r=sample(4);h=RecentHistory();h.update(r[0]);b=r[3]['boats'][0];b['motor2']=0;v=h.vector(r[3],b);self.assertEqual(v[-2],1);self.assertEqual(v[-14],0)
    def test_forecast(self):
        r=sample();x,h,o=matrix(r[:90]);m=RankAI(x,h,o);f=m.forecasts(r[90:]);self.assertEqual(len(f),30)
        for p,c,t in f:
            self.assertAlmostEqual(sum(p),1);self.assertAlmostEqual(sum(z['p'] for z in c),1);self.assertEqual(len(c),120)
            for z in t:self.assertAlmostEqual(sum(z),1)
        e=evaluate(Model(),r[90:],forecasts=f);self.assertEqual(e['n'],30);self.assertTrue(np.isfinite(e['logloss']))
    def test_no_methods_or_upsets(self):
        r=sample(15)
        for a in r:a['order']=[1,2,3];a['tech']=None
        x,h,o=matrix(r);m=RankAI(x,h,o);p,c,t=m.forecasts(r[-1:])[0];self.assertAlmostEqual(sum(p),1);self.assertAlmostEqual(sum(t[0]),1)
