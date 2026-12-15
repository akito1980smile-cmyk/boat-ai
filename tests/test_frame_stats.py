import unittest
from frame_stats import report
class FrameStatsTest(unittest.TestCase):
    def test_distinguish(self):
        r=dict(venue=1,date='2026-01-01',race=1,order=[2,1,3],boats=[dict(n=i) for i in range(1,7)],actual_course=[2,1,3,4,5,6])
        rows=report([r,r,dict(r,venue=24,race=2,actual_course=None)])
        self.assertEqual(len(rows),24)
        self.assertEqual(rows[0]['n'],1)
        self.assertEqual(rows[0]['frames'][1],[1,1,1,1])
        self.assertEqual(rows[0]['courses'][0],[1,1,1,1])
        self.assertEqual(rows[23]['course_n'],0)
        self.assertEqual(rows[1]['n'],0)
    def test_invalid(self):
        self.assertEqual(sum(x['n'] for x in report([dict(venue=1,order=[1,1,2]),dict(venue=2,order=[1,2,3],invalid=True)])),0)
