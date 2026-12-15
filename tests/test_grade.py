import unittest
from grade import report,features
from source import parse
from datetime import date
class GradeTests(unittest.TestCase):
    def test_features(self):
        self.assertEqual(features({'grade':6}),[0,1,0,0,0,0,0]); self.assertEqual(features({})[-1],1)
    def test_report(self):
        r=dict(grade=6,venue=1,order=[2,1,3],actual_course=[2,1,3,4,5,6],tech=2,payout=350,boats=[dict(ex=6+i/10,st=.1+i/100,motor2=30+i) for i in range(6)])
        f=([.1,.5,.1,.1,.1,.1],[{'order':[2,1,3]}]); rows=report([r],[f]); pg=rows[1];self.assertEqual(pg['n'],1);self.assertEqual(pg['roi'],3.5);self.assertEqual(pg['courses'][0],[1,1,1,1]);self.assertIsNone(rows[0]['winner']);self.assertEqual(pg['methods'][1],1)
    def test_parse(self):
        d=date(2025,1,1);r=dict(stadium_number=1,race_number=1,date=str(d),closed_at='2025-01-01 12:00:00',grade_number=6,racers={str(i):{'number':4000+i} for i in range(1,7)})
        p={'programs':{'stadiums':{'1':{'races':{'1':r}}}}}; self.assertEqual(parse(p,d)[0]['grade'],6);r['grade_number']=99;self.assertIsNone(parse(p,d)[0]['grade'])
