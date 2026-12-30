from datetime import date
from itertools import permutations
import unittest
import exacta
import source


class ExactaTest(unittest.TestCase):
    def setUp(self):
        self.ts = [dict(order=list(o),p=2/124 if o[:2]==(2,1) else 1/124)
                   for o in permutations(range(1,7),3)]

    def test_direction_and_full_mass(self):
        z = exacta.rank(self.ts)
        self.assertEqual(len(z),30)
        self.assertEqual(z[0][:2],[2,1])
        self.assertAlmostEqual(z[0][2],8/124)
        self.assertAlmostEqual(sum(x[2] for x in z),1)
        for bad in (self.ts[:10], self.ts[:-1]+self.ts[:1]):
            with self.assertRaises(ValueError):
                exacta.rank(bad)

    def test_payout_isolation(self):
        row = dict(venue=2,order=[2,1,3],payout=99990)
        rows = [dict(row,exacta_paid=620),dict(row,order=[1,2,3])]
        g = exacta.evaluate(rows,[(None,self.ts)]*2)['groups']
        self.assertEqual(g['all'],g['2'])
        self.assertEqual(g['all'],dict(n=2,paid=1,hits=[1,2,2,2],returns=[620]*4))

    def test_parser(self):
        day=date(2026,12,1)
        result=dict(racers={str(i):dict(place_number=i) for i in range(1,7)},
                    payouts=dict(exacta=[dict(combination='1-2',amount=380)]))
        race=dict(date=str(day),closed_at=str(day)+' 12:00:00',stadium_number=1,race_number=1,
                  racers={str(i):dict(number=i) for i in range(1,7)},result=result)
        raw=dict(programs=dict(stadiums={'1':dict(races={'1':race})}))
        self.assertEqual(source.parse(raw,day)[0]['exacta_paid'],380)
        result['payouts']['exacta'][0]['combination']='2-1'
        self.assertIsNone(source.parse(raw,day)[0]['exacta_paid'])
