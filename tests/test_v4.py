import unittest, copy, json, tempfile, pathlib, sys, contextlib, io
from unittest.mock import patch
from source import parse
from build import Model, feature_keys, evaluate
from test_preview import fixture
import build

class V4Tests(unittest.TestCase):
    def test_new_fields(self):
        p,d,r=fixture(); r['racers']['1'].update(national_win_rate=6.5,local_win_rate=5.5,motor_top_2_percent=37.2,motor_top_3_percent=51.1)
        row=parse(p,d)[0]; b=row['boats'][0]
        self.assertEqual((b['national'],b['local'],b['motor2'],b['motor3']),(6.5,5.5,37.2,51.1))
        self.assertIn(('motor2',1,3),feature_keys(row,b));self.assertNotIn(('motor2',1,3),Model(False).keys(row,b))
        self.assertIsNone(row['boats'][1]['motor2'])
    def test_stats_change_prediction(self):
        p,d,r=fixture(); a=parse(p,d)[0]; b=copy.deepcopy(a)
        a['boats'][0]['national']=8.; b['boats'][0]['national']=3.;a['order']=[1,2,3];b['order']=[2,1,3]
        m=Model().fit([a]*200+[b]*200); p1,_=m.predict(a); p2,_=m.predict(b)
        self.assertGreater(p1[0],p2[0]);self.assertEqual(Model(False).fit([a]*200+[b]*200).predict(a),Model(False).fit([a]*200+[b]*200).predict(b))
    def test_baseline_groups(self):
        p,d,r=fixture(); a=parse(p,d)[0]; b=copy.deepcopy(a);b['order']=[1,2,3]
        m=evaluate(Model().fit([a,b]*20),[a,b]);self.assertEqual(m['baseline'],.5);self.assertEqual(len(m['groups']),3);self.assertTrue(all(g['n']==2 for g in m['groups']))
    def test_build_replay_no_live(self):
        p,d,r=fixture(); template=parse(p,d)[0]
        def fetch(day):
            today=build.dt.datetime.now(build.ZoneInfo('Asia/Tokyo')).date()
            if day>=today:return []
            return [dict(copy.deepcopy(template),date=str(day),race=i+1) for i in range(12)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(build,'SITE',pathlib.Path(tmp)),patch('source.fetch',fetch),patch.object(sys,'argv',['build.py','--days','14']),contextlib.redirect_stdout(io.StringIO()):
            build.main(); data=json.loads((pathlib.Path(tmp)/'data.json').read_text())
        self.assertEqual(data['cards'],[]);self.assertEqual(len(data['replay']),36);self.assertEqual(data['status'],'ready')
        self.assertTrue(all(r['date']>=data['test_from'] and r['replay'] and len(r['triples'])==120 for r in data['replay']))
        self.assertTrue(all('order' not in r and 'actual_st' not in r and r['actual_order']==[2,1,3] for r in data['replay']))
        self.assertIn('stats_compare',data['metrics'])
    def test_failed_build_preserves_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build,'SITE',pathlib.Path(tmp)),patch('source.fetch',lambda d:[]),patch.object(sys,'argv',['build.py','--days','14']),contextlib.redirect_stdout(io.StringIO()):
            path=pathlib.Path(tmp)/'data.json';path.write_text('existing')
            with self.assertRaises(RuntimeError):build.main()
            self.assertEqual(path.read_text(),'existing')
