import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import capture as c
import original as o
import backfill as h


class IndependentTests(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026,12,24,12,tzinfo=o.JST)
        self.r = dict(date='2026-12-24',venue=2,race=1,closed_at='2026-12-24 12:01:00',
                      boats=[dict(n=i,id=i,name=str(i)) for i in range(1,7)])
        self.raw = dict(date=self.r['date'],stadium_number=2,race_number=1,
                        racers={str(i):dict(entry_number=i,name=str(i),lap_time=35+i/10,
                                            turn_time=5,straight_time=8) for i in range(1,7)})

    def test_boundary(self):
        self.assertTrue(c.eligible([self.r],self.t))
        end=o.deadline(self.r)
        self.assertFalse(c.eligible([self.r],end))
        self.assertFalse(o.parse_boatcast(self.r,self.raw,end))
        self.assertFalse(c.finished_plan([self.r],end)['targets'])
        self.r.update(finished=True,order=[1,2,3])
        self.assertFalse(c.finished_plan([self.r],self.t)['targets'])
        self.assertIn(h.key(self.r),c.finished_plan([self.r],end)['targets'])

    def test_post_isolation(self):
        self.r.update(finished=True,order=[1,2,3])
        plan=c.finished_plan([self.r],self.t+timedelta(minutes=5))
        db={}
        h.batch(plan,db,1,fetch=lambda r:self.raw,sleep=lambda _:None,save=False)
        c.annotate([self.r],{},db)
        self.assertEqual(self.r['post_state'],'done')
        self.assertFalse(o.has_original(self.r))
        with patch.object(h,'read',return_value=db),patch.dict(c.os.environ,HISTORY_ENABLED='true'):
            history={}
            c.merge_post(history,plan)
            self.assertTrue(h.attach([self.r],history)[0])
            self.assertNotIn('original_at',self.r['boats'][0])
            plan['targets'][h.key(self.r)][0][0]=999
            history={}
            c.merge_post(history,plan)
            self.assertFalse(history)

    def test_retry(self):
        self.run_capture([dict(self.raw,racers={}),self.raw])

    def test_immediate_success_without_store(self):
        self.run_capture([self.raw])

    def run_capture(self, responses):
        with TemporaryDirectory() as tmp, patch.object(c,'ROOT',Path(tmp)/'fresh'),patch.object(c,'LOG',Path(tmp)/'fresh'/'log.json'),patch.object(c,'POST',Path(tmp)/'fresh'/'post.gz'),patch.object(o,'CACHE',Path(tmp)/'fresh'/'live'),patch.object(c,'now',return_value=self.t),patch.object(o,'datetime',wraps=datetime) as clock,patch.object(c.source,'fetch_with_status',return_value=([self.r],dict(state='ok'))),patch.object(o,'mode',return_value='enabled'),patch.object(o,'request',side_effect=responses) as request,patch.object(c.time,'sleep'):
            clock.now.return_value=self.t
            c.collect()
            self.assertEqual(request.call_count,len(responses))
            self.assertEqual(h.read(c.LOG)[h.key(self.r)]['state'],'complete')
            self.assertEqual(len(o.load_day(self.t.date())),6)
            self.assertTrue(o.complete(self.r))
