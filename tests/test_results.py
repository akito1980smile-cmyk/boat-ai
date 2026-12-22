import unittest
from frame_stats import results_csv

class TestResults(unittest.TestCase):
    def test_results(self):
        r=dict(date='2026-01-02',venue=1,race=1,order=[1,3,2])
        rows=results_csv([r,r,dict(r,race=2,payout=10000),dict(r,race=3,invalid=True),dict(r,race=4,order=[1,1,2])])
        self.assertEqual(rows.splitlines()[1:],['2026-01-02,1,1,1,3,2,','2026-01-02,1,2,1,3,2,10000'])
