import unittest, copy, tempfile, datetime as dt
from pathlib import Path
from unittest.mock import patch
import numpy as np
import manshu, manshu_combo, model_store
from test_v6 import sample
from v6 import matrix
from v8 import ScenarioAI

class ManshuTests(unittest.TestCase):
    def fixture(self,n=150):
        rs=sample(n)
        for i,r in enumerate(rs):
            r['payout']=15000 if i%3==0 else 2500
            r['boats'][0]['ex']=6.9 if i%3==0 else 6.6
        return rs
    def test_label_and_leakage(self):
        r=self.fixture(1)[0];a=copy.deepcopy(r)
        self.assertEqual(manshu.label(r),1);a['payout']=9999;self.assertEqual(manshu.label(a),0);a['payout']=10000;self.assertEqual(manshu.label(a),1)
        a.pop('payout');self.assertIsNone(manshu.label(a));a['order']=[6,5,4];a['actual_st']=[.9]*6;a['actual_course']=[6,5,4,3,2,1];a['tech']=6
        np.testing.assert_equal(manshu.vector(r),manshu.vector(a))
    def test_fit_holdout(self):
        rs=self.fixture(210);m=manshu.fit(rs[:180]);p=manshu.predict(m,rs[180:]);self.assertEqual(m['n'],180);self.assertEqual(m['positive'],60);self.assertTrue(all(0<=v<=1 for v in p));self.assertGreater(p[0],p[1]);self.assertEqual(manshu.predict(manshu.fit(rs[:10]),rs[-1:]),[None]);self.assertEqual(manshu.predict(m,[]),[])
        fs=[(None,[{'order':r['order']}]) for r in rs[180:]];report=manshu.report(m,rs[:180],rs[180:],p,fs);self.assertEqual(report['test_labeled'],30);self.assertEqual(report['test_positive'],10);self.assertEqual(report['top_combo_high_hits'],10);self.assertEqual(sum(b['n'] for b in report['bins']),30)
    def test_cache_roundtrip(self):
        rs=self.fixture();x,h,o=matrix(rs[:120]);m=ScenarioAI(x,h,o);m.manshu=manshu.fit(rs[:120]);m.manshu_combos=manshu_combo.fit(rs[:120]);day=dt.date(2026,12,15)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'m.gz';model_store.save(p,day,730,m,{},dict(version=18,status='ready',metrics={'n':30}));loaded,_,_=model_store.load(p,day,730);np.testing.assert_allclose(manshu.predict(m.manshu,rs[120:]),manshu.predict(loaded.manshu,rs[120:]))
            r=rs[-1]; triples=m.forecasts([r])[0][1];self.assertEqual(manshu_combo.rank(m.manshu_combos,r,triples),manshu_combo.rank(loaded.manshu_combos,r,triples));self.assertEqual(len(manshu_combo.rank(loaded.manshu_combos,r,triples)),120)
    def test_odds(self):
        day=dt.date(2026,12,15);r=self.fixture(1)[0];r.update(date=str(day),closed_at='2026-12-15 12:00:00',finished=False,invalid=False);v,n=r['venue'],r['race'];now=dt.datetime(2026,12,15,11,58,tzinfo=manshu.JST)
        with tempfile.TemporaryDirectory() as d,patch.object(manshu,'ODDS',Path(d)):
            p=Path(d)/f'{day}.csv';p.write_text('date,venue,race,combination,odds,captured_at\n'+'\n'.join(f'{day},{v},{n},{c},{o},2026-12-15T{t}+09:00' for c,o,t in [('1-2-3',100,'11:55:00'),('2-3-4',99.9,'11:55:00'),('1-1-2',120,'11:55:00'),('6-5-4',200,'12:01:00'),('4-5-6',250,'11:30:00')]),encoding='utf-8');result=manshu.load_odds(day,[r],now)[v,n];self.assertEqual(result['coverage'],2);self.assertEqual(result['odds']['1-2-3'],100);self.assertNotIn('6-5-4',result['odds'])
    def test_missing_payout(self):
        rs=self.fixture();rs[0].pop('payout');rs[1]['invalid']=True;m=manshu.fit(rs[:120]);self.assertEqual(m['n'],118);self.assertEqual(m['positive'],39)
