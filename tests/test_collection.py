import datetime as dt, tempfile, pathlib, unittest
from unittest.mock import patch
from test_v6 import sample
import original as o

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,12,22,11,50,tzinfo=o.JST)
        self.r=sample(1)[0]
        self.r.update(date='2026-12-22',closed_at='2026-12-22 12:00:00',venue=1,finished=False,invalid=False)
        for b in self.r['boats']:b.update(name='選手'+str(b['n']),ex=None)
        self.raw=dict(date=self.r['date'],stadium_number=1,race_number=1,racers={str(i):dict(entry_number=i,name='選手 '+str(i),half_lap_time=19+i/10,turn_time=7.5) for i in range(1,7)})
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for mock in (patch.object(o,'CACHE',pathlib.Path(tmp.name)),patch.object(o,'mode',return_value='enabled'),patch.object(o.time,'sleep'),patch.object(o,'request',return_value=self.raw)):
            mock.start();self.addCleanup(mock.stop)
        clock=patch.object(o,'datetime',wraps=dt.datetime);clock.start().now.return_value=self.now;self.addCleanup(clock.stop)
    def test_all_venues(self):
        self.assertEqual(len(o.coverage([])),24)
        self.assertEqual(o.expected(3),())
        self.assertNotIn('straight_time',o.expected(12))
        self.assertIn('half_lap_time',o.expected(1))
        self.assertNotIn('lap_time',o.expected(1))
        self.assertIn('lap_time',o.expected(24))
    def test_missing_field_retry(self):
        day=self.now.date();o.collect(day,[self.r])
        self.assertEqual(self.r['original_status'],'partial')
        for b in self.raw['racers'].values():b.update(straight_time=7.2,turn_time=None,half_lap_time=None)
        o.datetime.now.return_value=self.now+dt.timedelta(minutes=2)
        o.collect(day,[self.r])
        self.assertEqual(self.r['original_status'],'complete')
        self.assertEqual(len(o.load_day(day)),12)
        o.collect(day,[self.r]);self.assertEqual(o.request.call_count,2)
        self.assertEqual(o.counts(self.r),[0,6,6,6])
        self.assertEqual(o.coverage([self.r])[0]['full'],1)
    def test_no_source(self):
        self.r['venue']=3
        o.collect(self.now.date(),[self.r])
        self.assertEqual(self.r['original_status'],'unsupported');o.request.assert_not_called()
    def test_wrong_name(self):
        for b in self.raw['racers'].values():b['name']='別選手'
        o.collect(self.now.date(),[self.r])
        self.assertEqual(self.r['original_status'],'identity')
        self.assertFalse(o.load_day(self.now.date()))
    def test_probe_never_imports(self):
        out=o.probe([self.r],self.now.date()+dt.timedelta(days=1))
        self.assertEqual(out[0]['state'],'found');self.assertEqual(len(out),7)
        self.assertFalse(o.load_day(self.now.date()));self.assertFalse(o.has_original(self.r))
    def test_late(self):
        o.datetime.now.return_value=self.now+dt.timedelta(minutes=11)
        o.collect(self.now.date(),[self.r]);o.request.assert_not_called()
        self.assertEqual(self.r['original_status'],'closed')
