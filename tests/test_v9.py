import unittest, tempfile, pathlib, datetime as dt, copy, json, urllib.error
from unittest.mock import patch
import numpy as np
import build,source,model_store,manshu_combo
from v6 import matrix
from v8 import ScenarioAI
from test_v6 import sample

class V9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=sample(120);x,h,o=matrix(cls.r[:90]);cls.model=ScenarioAI(x,h,o)
        cls.model.manshu_combos=manshu_combo.fit([dict(r,payout=15000 if i%3==0 else 2000) for i,r in enumerate(cls.r)])
    def test_cache_roundtrip(self):
        day=dt.date(2026,12,13);p={'version':18,'status':'ready','metrics':{'n':30}}
        with tempfile.TemporaryDirectory() as t:
            path=pathlib.Path(t)/'m.gz';model_store.save(path,day,730,self.model,{42:[2,.3]},p)
            m,st,meta=model_store.load(path,day,730);self.assertEqual(st,{42:[2,.3]});self.assertEqual(meta,p)
            a=self.model.forecasts(self.r[90:93]);b=m.forecasts(self.r[90:93]);np.testing.assert_allclose([x[0] for x in a],[x[0] for x in b]);
            for x,y in zip(a,b):
                self.assertEqual([z['order'] for z in x[1]],[z['order'] for z in y[1]]);np.testing.assert_allclose([z['p'] for z in x[1]],[z['p'] for z in y[1]])
            with self.assertRaises(ValueError):model_store.load(path,day,90)
            with self.assertRaises(ValueError):model_store.load(path,day+dt.timedelta(days=1),730)
    def test_source_retry_fallback(self):
        day=dt.date(2025,1,1);r=self.r[:3]
        with tempfile.TemporaryDirectory() as t,patch.object(source,'CACHE',pathlib.Path(t)),patch('source.urllib.request.urlopen',side_effect=OSError('network')),patch('source.time.sleep'):
            (pathlib.Path(t)/f'{day}.json').write_text(json.dumps(r));a,b=source.fetch_with_status(day,force=True);self.assertEqual(a,r);self.assertEqual(b['state'],'fallback')
    def test_live_error_preserves(self):
        with tempfile.TemporaryDirectory() as t,patch.object(build,'SITE',pathlib.Path(t)):
            p=pathlib.Path(t)/'data.json';p.write_text('previous');day=dt.datetime.now(build.ZoneInfo('Asia/Tokyo')).date()
            with self.assertRaises(RuntimeError):build.publish_live(day,self.model,{}, {},lambda d:([],{'state':'error','error':'network'}),strict=True)
            self.assertEqual(p.read_text(),'previous')
    def test_live_refresh(self):
        day=dt.datetime.now(build.ZoneInfo('Asia/Tokyo')).date();r=copy.deepcopy(self.r[0]);r.update(date=str(day),closed_at='2099-01-01 12:00:00',finished=False,invalid=False)
        with tempfile.TemporaryDirectory() as t,patch.object(build,'SITE',pathlib.Path(t)):
            p={'history_n':90,'trained_at':'old','version':18};build.publish_live(day,self.model,{},p,lambda d:([r],{'state':'ok','count':1,'fetched_at':'now'}) if d==day else ([],{'state':'empty','count':0}),strict=True,mode='reused')
            result=json.loads((pathlib.Path(t)/'data.json').read_text());self.assertEqual(result['trained_at'],'old');self.assertEqual(result['update_mode'],'reused');self.assertEqual(len(result['cards'][0]['triples']),120);self.assertNotIn('order',result['cards'][0]);self.assertIn('preview_counts',result['cards'][0]);self.assertEqual(len(result['cards'][0]['manshu_combos']),120)
