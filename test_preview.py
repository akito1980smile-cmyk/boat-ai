import unittest, datetime as dt, copy
from source import parse
from build import Model, feature_keys, wind_group

def fixture():
    day='2026-12-01'; racers={str(i):{'number':100+i,'name':str(i),'average_start_timing':.16} for i in range(1,7)}
    preview={'wind_speed':5,'wind_direction_number':13,'racers':{str(i):{'exhibition_time':6.5+i*.05,'start_timing':.03*i,'course_number':i} for i in range(1,7)}}
    result={'wind_speed':9,'wind_direction_number':5,'technique_number':2,'racers':{str(i):{'number':100+i,'place_number':[2,1,3,4,5,6][i-1],'start_timing':.15} for i in range(1,7)},'payouts':{'trifecta':[{'combination':'2-1-3','amount':1000}]}}
    r={'date':day,'stadium_number':1,'race_number':1,'closed_at':day+' 12:00:00','racers':racers,'preview':preview,'result':result}
    return {'programs':{'stadiums':{'1':{'races':{'1':r}}}}},day,r
class PreviewTests(unittest.TestCase):
    def test_schema(self):
        p,d,r=fixture(); row=parse(p,dt.date.fromisoformat(d))[0];self.assertEqual(row['order'],[2,1,3]);self.assertEqual(row['tech'],2);self.assertEqual(row['payout'],1000);self.assertEqual(row['speed'],5);self.assertEqual(row['boats'][0]['st'],.03);self.assertEqual(row['actual_st'][0],.15);self.assertEqual(wind_group(row),('head',1))
    def test_preview_not_result(self):
        p,d,r=fixture(); a=parse(p,d)[0]; r['result']['wind_speed']=0;r['result']['racers']['1']['start_timing']=.8; b=parse(p,d)[0];self.assertEqual(feature_keys(a,a['boats'][0]),feature_keys(b,b['boats'][0]));m=Model().fit([a]*100);self.assertEqual(m.predict(a),m.predict(b))
    def test_effect_and_methods(self):
        p,d,r=fixture(); a=parse(p,d)[0]; b=copy.deepcopy(a); b['wind']=5;b['order']=[1,2,3];b['tech']=1
        m=Model().fit([a]*400+[b]*400);pa,cs=m.predict(a);pb,_=m.predict(b);self.assertGreater(pa[1],pb[1]);self.assertAlmostEqual(sum(pa),1);self.assertAlmostEqual(sum(x['p'] for x in cs),1);t=m.technique(a,a['boats'][1]);self.assertAlmostEqual(sum(t),1);self.assertGreater(t[1],.8)
    def test_missing_and_flying(self):
        p,d,r=fixture();r['preview']['racers']['1']['start_timing']=-.03;a=parse(p,d)[0];self.assertIn(('st',1,'F'),feature_keys(a,a['boats'][0]));r['preview']={};a=parse(p,d)[0];self.assertIsNone(a['wind']);self.assertIsNone(a['boats'][0]['ex']);self.assertAlmostEqual(sum(Model().fit([a]*100).predict(a)[0]),1)
    def test_refund_and_deadheat(self):
        p,d,r=fixture();r['result']['refunds']=[6];self.assertNotIn('order',parse(p,d)[0]);r['result']['refunds']=[];r['result']['remarks']='同着あり';self.assertNotIn('order',parse(p,d)[0])
