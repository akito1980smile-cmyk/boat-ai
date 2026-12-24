import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timedelta
from scripts import capture211 as c


class CaptureTest(unittest.TestCase):
    def test_priority(self):
        now = datetime(2026,12,24,12,tzinfo=c.original.JST)
        def row(minutes, **opts):
            return dict(date=str(now.date()), closed_at=(now+timedelta(minutes=minutes)).isoformat(),
                        boats=[], venue=2, **opts)
        a,b=row(10),row(1)
        rows=[a,row(0),row(5,finished=True),row(3,invalid=True),row(21),b,dict(a,venue=3)]
        self.assertEqual(c.candidates(rows,now,20),[b,a])

    def test_first_batch(self):
        h=c.backfill
        with tempfile.TemporaryDirectory() as tmp, patch.dict(c.os.environ,HISTORY_ENABLED='true'), patch.object(c.original,'mode',return_value='enabled'):
            root=Path(tmp)
            site=root/'data.json'
            site.write_text(json.dumps(dict(collector=dict(today='2026-12-24'),requested_days=730,cards=[1])))
            with patch.multiple(h, DB=root/'db.gz', REPORT=root/'progress.json', PLAN=root/'plan.gz'):
                plan=dict(days=730,asof='2026-12-23',targets={'2026-12-22/02/01':[[i,str(i)] for i in range(1,7)]})
                h.dump(h.PLAN,plan)
                real=h.batch
                def fake(r):
                    return dict(date=r['date'],stadium_number=2,race_number=1,racers={str(i):dict(entry_number=i,name=str(i),lap_time=37,turn_time=5,straight_time=7) for i in range(1,7)})
                with patch.object(h,'batch',side_effect=lambda p,d,n:real(p,d,n,fetch=fake,sleep=lambda _:None)) as batch:
                    c.seed(site)
                    batch.assert_not_called()
                    plan['asof']='2026-12-24'
                    h.dump(h.PLAN,plan)
                    c.seed(site)
                    c.seed(site)
                    self.assertEqual(batch.call_count,1)
                    data=json.loads(site.read_text())
                    self.assertEqual(data['cards'],[1])
                    self.assertEqual(data['backfill']['venues'][1]['done'],1)
                    self.assertEqual(len(h.read(h.DB)),1)
