import json,unittest,tempfile
from pathlib import Path
from scripts.split_site import split

class SiteTest(unittest.TestCase):
    def test_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            r=dict(date='2026-12-31',race=1,venue=2,boats=[],triples=[1],exacta=[[1,2,.25]])
            src=dict(updated='date1',cards=[r],replay=[dict(r,replay=True)])
            (p/'data.json').write_text(json.dumps(src))
            split(p)
            index=json.loads((p/'live.json').read_text())
            self.assertEqual(json.loads((p/'version.json').read_text())['updated'],src['updated'])
            self.assertEqual(index['cards'][0]['bestPair'],r['exacta'][0])
            for key in ('cards','replay'):
                row=index[key][0]
                self.assertNotIn('triples',row)
                detail=json.loads((p/'races'/(row['detailKey']+'.json')).read_text())
                self.assertEqual(detail,dict(updated=src['updated'],race=src[key][0]))
