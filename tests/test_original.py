import unittest, copy, math, datetime as dt, tempfile, pathlib
from unittest.mock import patch
import original
from test_v6 import sample
from v6 import matrix

class OriginalTests(unittest.TestCase):
    def setUp(self):
        self.r=sample(1)[0];self.r.update(date='2025-01-01',venue=22,race=1,closed_at='2025-01-01 12:00:00',grade=1)
        self.r['boats'][0]['name']='テスト 選手'
        self.at=dt.datetime.fromisoformat('2025-01-01T11:55:00+09:00')
        self.record=dict(date=self.r['date'],venue=22,race=1,boat=1,racer_id=self.r['boats'][0]['id'],captured_at=self.at.isoformat(),lap_time=36.9,turn_time=7.5,straight_time=7.2)
    def test_merge(self):
        wrong=dict(self.record,racer_id=-1,lap_time=33); late=dict(self.record,captured_at='2025-01-01T12:00:00+09:00',lap_time=35)
        original.merge([self.r],[self.record,wrong,late]);self.assertEqual(self.r['boats'][0]['lap_time'],36.9);self.assertIsNone(self.r['boats'][0]['half_lap_time'])
        self.assertNotIn('lap_time',self.r['boats'][1])
    def test_boatcast_mapping(self):
        raw=dict(date=self.r['date'],stadium_number=22,race_number=1,racers={'1':dict(entry_number=1,name='テスト選手',lap_time=36.9,half_lap_time=None,turn_time=7.5,straight_time=7.2)})
        a=original.parse_boatcast(self.r,raw,self.at);self.assertEqual(len(a),1);self.assertEqual(a[0]['racer_id'],self.record['racer_id'])
        self.assertEqual(original.parse_boatcast(self.r,dict(raw,race_number=2),self.at),[])
        self.assertEqual(original.parse_boatcast(self.r,raw,self.at+dt.timedelta(minutes=5)),[])
        raw['racers']['1']['name']='別選手';self.assertEqual(original.parse_boatcast(self.r,raw,self.at),[])
    def test_feature_dimensions_and_missing(self):
        a,_,_=matrix([self.r],original=False);b,_,_=matrix([self.r]);self.assertEqual(b.shape[1]-a.shape[1],16)
        self.assertTrue(math.isnan(original.features(self.r,self.r['boats'][0])[0]))
        for i,b in enumerate(self.r['boats']):b['lap_time']=36+i*.1
        self.assertEqual(original.features(self.r,self.r['boats'][0])[:4],[36,0,1,6])
    def test_report(self):
        self.r['order']=[1,2,3]
        for i,b in enumerate(self.r['boats']):b['lap_time']=36+i*.1
        row=original.report([self.r])[0]['measures'][1];self.assertEqual((row['full'],row['n'],row['winner']),(1,1,1))
        self.r['boats'][1]['lap_time']=36;self.assertEqual(original.report([self.r])[0]['measures'][1]['n'],0)
    def test_csv(self):
        with tempfile.TemporaryDirectory() as t,patch.object(original,'IMPORT',pathlib.Path(t)),patch.object(original,'CACHE',pathlib.Path(t)):
            p=pathlib.Path(t)/'2025-01-01.csv';p.write_text('date,venue,race,boat,racer_id,captured_at,lap_time,half_lap_time,turn_time,straight_time\n'+f"2025-01-01,22,1,1,{self.record['racer_id']},2025-01-01T11:55:00+09:00,36.9,,7.5,7.2\n",encoding='utf-8')
            original.merge([self.r],original.load_day('2025-01-01'));self.assertEqual(self.r['boats'][0]['lap_time'],36.9)
