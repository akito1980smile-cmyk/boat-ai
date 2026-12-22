import copy,datetime as dt,tempfile,pathlib,unittest
from unittest.mock import patch
import backfill as h
from test_v6 import sample

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.today=dt.date(2026,12,22)
        self.rows=sample(12)
        for i,r in enumerate(self.rows):
            r.update(date=str(self.today-dt.timedelta(days=1+i*42)),race=i+1,venue=1)
        self.plan=h.make_plan(self.rows,self.today,730)
        self.db={}
        self.now=10000
    def raw(self,r):
        return dict(date=r['date'],stadium_number=1,race_number=r['race'],racers={str(i):dict(entry_number=i,name=str(i),half_lap_time=17+i/10,turn_time=7+i/10,straight_time=7) for i in range(1,7)})
    def batch(self,limit=12,fetch=None):
        return h.batch(self.plan,self.db,limit,fetch or self.raw,lambda:self.now,lambda _:None,False)
    def test_plan(self):
        bad=[dict(self.rows[0],venue=3),dict(self.rows[0],date=str(self.today)),dict(self.rows[0],date=str(self.today-dt.timedelta(days=731)))]
        p=h.make_plan(self.rows+bad+self.rows,self.today,730)
        self.assertEqual(len(p['targets']),12)
        self.assertNotIn('payout',str(p));self.assertNotIn('order',str(p))
    def test_resume(self):
        self.batch(3)
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/'test.gz';h.dump(p,self.db);self.db=h.read(p)
        self.assertEqual(self.batch()['run']['attempts'],9)
        self.assertEqual(self.batch()['run']['attempts'],0)
        self.assertEqual(len(self.db),12)
    def test_throttle_retry(self):
        def fail(r):raise OSError()
        s=self.batch(fetch=fail);self.assertTrue(s['run']['stopped'])
        self.assertEqual(s['run']['attempts'],5)
        self.assertEqual(self.batch()['run']['attempts'],7)
        self.now+=1801
        self.assertEqual(self.batch()['venues'][0]['done'],12)
    def test_partial(self):
        def partial(r):
            raw=self.raw(r);raw['racers']['1']['straight_time']=None;return raw
        self.batch(fetch=partial)
        self.assertEqual(self.batch()['venues'][0]['usable'],12)
        self.now+=1801;self.batch(fetch=partial)
        self.now+=21601;self.batch(fetch=partial)
        self.now+=99999
        s=self.batch();self.assertEqual(s['venues'][0]['failed'],12)
        self.assertEqual(s['run']['attempts'],0)
    def test_identity_mismatch(self):
        def mismatch(r):
            raw=self.raw(r);raw['racers']['1']['name']='他';return raw
        self.assertEqual(self.batch(fetch=mismatch)['errors'],{'identity':5})
        self.assertFalse(h.attach(self.rows,self.db)[0])
    def test_no_overwrite(self):
        self.batch()
        self.rows[0]['boats'][0]['turn_time']=6.99
        self.rows[1]['boats'][0]['id']=999
        changed,counts=h.attach(self.rows,self.db)
        self.assertEqual(len(changed),11)
        self.assertEqual(counts['turn_time'],10)
        self.assertEqual(self.rows[0]['boats'][0]['turn_time'],6.99)
        self.assertNotIn('original_at',self.rows[0]['boats'][0])
        self.assertNotIn('half_lap_time',self.rows[1]['boats'][0])
    def test_no_outcome_needed_for_parse(self):
        r=self.rows[0];k=h.key(r);a=self.raw(r)
        a['date']='2020-01-01'
        self.assertEqual(h.parse(k,self.plan['targets'][k],a)[1],'schema')
