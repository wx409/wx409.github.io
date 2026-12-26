import json, subprocess, sys
from pathlib import Path
import unittest, tempfile
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
@unittest.skipUnless(sys.platform=='win32','Windows scheduler')
class Core(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        sys.path.insert(0,str(ROOT/'project_b'))
        self.addCleanup(sys.path.pop,0)


    def test_runtime(self):
        tmp_path=self.tmp
        import core_runtime as rt
        p=patch.object(rt,'TEMP',tmp_path);p.start();self.addCleanup(p.stop)
        with rt.single('test'):
            with self.assertRaises(SystemExit) as busy:
                with rt.single('test'):
                    self.fail()
            assert busy.exception.code==75
        with rt.single('test'):
            assert rt.timed([sys.executable,'-c','pass']).returncode==0
            assert rt.timed([sys.executable,'-c','exit(7)']).returncode==7
            with self.assertRaises(subprocess.TimeoutExpired):
                rt.timed([sys.executable,'-c','import time;time.sleep(2)'],timeout=.25)
        states=[json.loads(x)['state'] for x in (tmp_path/'core_timings.jsonl').read_text().splitlines()]
        assert {'start','busy','timeout','failed','ok'}<=set(states)

    def test_wip(self):
        tmp_path=self.tmp
        import core_runtime as rt
        p=patch.object(rt,'ROOT',tmp_path);p.start();self.addCleanup(p.stop)
        p=patch.object(rt,'TEMP',tmp_path/'.git');p.start();self.addCleanup(p.stop)
        subprocess.run(['git','init','-q'],cwd=tmp_path,check=True)
        rt.require_clean()
        (tmp_path/'wip').write_text('local')
        with self.assertRaises(SystemExit):
            rt.require_clean()

    def test_known_collectors_and_exact_analytics_only(self):
        import core_runtime as rt
        tmp=self.tmp
        with patch.object(rt,'ROOT',tmp), patch.object(rt,'TEMP',tmp/'.git'):
            subprocess.run(['git','init','-q'],cwd=tmp,check=True)
            (tmp/'data').mkdir()
            (tmp/'data/analytics.json').write_text('{"site":"wx409"}',encoding='utf8')
            (tmp/'data/xhs_watch.json').write_text('{}',encoding='utf8')
            (tmp/'test.html').write_text('<html><body>unchanged</body></html>',encoding='utf8')
            (tmp/'project_b').mkdir()
            (tmp/'project_b/core_outputs.txt').write_text('test.html\n')
            subprocess.run(['git','add','--','project_b/core_outputs.txt','data/analytics.json','data/xhs_watch.json','test.html'],cwd=tmp,check=True)
            subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture'],cwd=tmp,check=True)
            (tmp/'data/xhs_watch.json').write_text('{"new":1}',encoding='utf8')
            snippet='<script>window.__ANALYTICS__={site:"wx409"};</script>\n<script src="/assets/analytics.js" defer></script>\n'
            (tmp/'test.html').write_text('<html><body>unchanged'+snippet+'</body></html>',encoding='utf8')
            rt.require_clean()
            assert ':(exclude,literal)data/xhs_watch.json' in rt.stage_args()
            (tmp/'test.html').write_text('<html><body>changed'+snippet+'</body></html>',encoding='utf8')
            with self.assertRaises(SystemExit): rt.require_clean()
            (tmp/'test.html').write_text('<html><body>unchanged'+snippet+'</body></html>',encoding='utf8')
            (tmp/'untracked.txt').write_text('unknown',encoding='utf8')
            with self.assertRaises(SystemExit): rt.require_clean()

    def test_guard(self):
        tmp_path=self.tmp
        import release_guard as guard
        guard.verify()
        p=patch.object(guard,'ROOT',tmp_path);p.start();self.addCleanup(p.stop)
        (tmp_path/'vocal.html').write_text('B1',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'vocal.html'):
            guard.verify()

if __name__=='__main__':unittest.main()
