import unittest,tempfile,sys,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'project_b'))
import inject_analytics
class SnapshotOwnership(unittest.TestCase):
    def test_snapshot_bytes_are_never_changed(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);(r/'dashboard').mkdir();(r/'data').mkdir()
            cfg=r/'data/analytics.json';cfg.write_text(json.dumps({'site':'fixture'}),encoding='utf-8')
            snap=r/'dashboard/index-snapshot.html'; other=r/'other.html'
            body=b'<html><body>terminal fixture</body></html>'
            snap.write_bytes(body);other.write_bytes(body)
            with patch.object(inject_analytics,'ROOT',r),patch.object(inject_analytics,'CFG',cfg):
                inject_analytics.main()
                self.assertEqual(snap.read_bytes(),body)
                first=other.read_bytes()
                self.assertIn(b'assets/analytics.js',first)
                inject_analytics.main()
                self.assertEqual(snap.read_bytes(),body)
                self.assertEqual(other.read_bytes(),first)
if __name__=='__main__':unittest.main()
