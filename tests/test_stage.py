import unittest, math
from stage import classify, preview_features, report
from v6 import matrix
from test_v6 import sample
from source import parse
from datetime import date
class StageTests(unittest.TestCase):
    def test_classify(self):
        for a,b in [('準優勝戦','準優勝戦'),('優勝戦','優勝戦'),('予選特賞','予選'),('選抜戦','選抜戦'),('','不明')]:self.assertEqual(classify(a),b)
    def test_source(self):
        d=date(2025,1,1);r=dict(stadium_number=1,race_number=1,date=str(d),closed_at='2025-01-01 12:00:00',subtitle='準優勝戦',day_number=5,distance=1800,racers={str(i):{'number':4000+i} for i in range(1,7)})
        a=parse({'programs':{'stadiums':{'1':{'races':{'1':r}}}}},d)[0];self.assertEqual(a['stage'],'準優勝戦');self.assertEqual(a['day_number'],5)
    def test_feature_no_leak(self):
        r=sample(1)[0]; b=r['boats'][0]; self.assertEqual(str(preview_features(r,b)),str(preview_features(dict(r,order=[6,5,4],actual_course=[6]*6),b)))
    def test_dimensions(self):
        r=sample(6);a,_,_=matrix(r,extended=False);b,_,_=matrix(r,original=False);self.assertEqual(b.shape[1]-a.shape[1],17)
    def test_report(self):
        r=sample(1)[0];r.update(grade=1,stage='予選',order=[2,1,3],payout=400); f=([.1,.5,.1,.1,.1,.1],[{'order':[2,1,3]}]); a=report([r],[f])[0];self.assertEqual(a['winner'],1);self.assertEqual(a['baseline'],0);self.assertEqual(a['stages'][0]['n'],1);self.assertEqual(a['roi'],4)
