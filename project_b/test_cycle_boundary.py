import sys, tempfile, unittest, json, subprocess, ast
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parent
R=P.parent
sys.path.insert(0,str(P))
import cycle_boundary as cb, inject_analytics as analytics, inject_feed_link as feed, site_fix as sf
import apply_confirmed_show_overrides as ov, phase3_cleanup as pc

class Cycle(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.r=Path(td.name)
    def copy(self,k):
        f=self.r/k
        f.parent.mkdir(exist_ok=True,parents=True)
        f.write_bytes((R/k).read_bytes())
        return f
    def test_injectors(self):
        cfg=self.copy("data/analytics.json")
        for k in list(cb.IMMUTABLE)+["debate/index.html","debate/xiangzhe-taiyang-lowest.html"]:
            if k.endswith(".html"): self.copy(k)
        before={f:f.read_bytes() for f in self.r.rglob("*.html")}
        test=self.r/"control.html"
        test.write_text("<head></head><body></body>")
        with patch.object(sf,"ROOT",self.r),patch.object(feed,"ROOT",self.r),patch.object(analytics,"ROOT",self.r),patch.object(analytics,"CFG",cfg):
            for f in before:self.assertEqual(sf.fix_meta(f,sf.read(f)),sf.read(f))
            feed.main();analytics.main()
        self.assertEqual(before,{f:f.read_bytes() for f in before})
        self.assertIn("analytics.js",test.read_text())
        self.assertIn("atom+xml",test.read_text())
    def test_owner_failure(self):
        for k in cb.IMMUTABLE:
            f=self.r/k;f.parent.mkdir(exist_ok=True)
            base=cb.fingerprint(self.r)
            f.write_bytes(b"unknown")
            with self.assertRaises(SystemExit):cb.unchanged(self.r,base)
            self.assertEqual(f.read_bytes(),b"unknown")
    def test_activity(self):
        f=self.copy("data/activity_master.json");self.copy(ov.REL)
        b=f.read_bytes();ov.apply_activity(self.r)
        self.assertEqual(b,f.read_bytes())
    def test_shares(self):
        for n in ["conclusion_copy","hook_candidates"]:
            f=self.copy("data/share/"+n+".json");old=f.read_bytes()
            obj=json.loads(old);obj["generated_at"]="2099-12-31"
            cb.write_content(f,obj);self.assertEqual(old,f.read_bytes())
    def test_quote(self):
        subprocess.run([sys.executable,"-B","-X","utf8",str(P/"build_golden_quotes.py"),"--check"],check=True)
    def test_archive(self):
        f=self.copy("legacy-home.html");self.copy("data/listen_public.json")
        old=f.read_text("utf8")
        with patch.object(pc,"ROOT",self.r):pc.index()
        self.assertEqual(old==f.read_text("utf8"),True)
    def test_legacy_exact(self):
        import inject_index_facts as fi
        from acoustic_review_sanitize import BANNER
        old=(R/"legacy-home.html").read_text("utf8")
        blocks=fi.build(); target=cb.legacy_expected(old,blocks,BANNER)
        self.assertIn(BANNER,target)
        self.assertEqual(cb.legacy_expected(target,blocks,BANNER),target)
        f=self.r/"legacy-home.html";f.write_text(target,encoding="utf8")
        with patch.object(subprocess,"check_output",return_value=old.encode()),patch.object(fi,"build",return_value=blocks):
            cb.validate(self.r,{"legacy-home.html"})
            f.write_text(target.replace("<body>","<body>unknown",1),encoding="utf8")
            with self.assertRaises(SystemExit):cb.validate(self.r,{"legacy-home.html"})
        with self.assertRaises(SystemExit):cb.legacy_expected(old.replace(fi.M_NOTE_START,"missing"),blocks,BANNER)
    def test_music(self):
        self.copy("dashboard/dashboard_data.json");self.copy("project_b/build_music_index.py")
        (self.r/"data").mkdir()
        subprocess.run([sys.executable,"-B","-X","utf8",str(self.r/"project_b/build_music_index.py"),"--core-readonly"],check=True)
        k="data/music-index.md";cb.validate(self.r,{k})
        (self.r/k).write_bytes(b"unknown")
        with self.assertRaises(SystemExit):cb.validate(self.r,{k})
    def test_map(self):
        import build_sitemap_text as sm
        self.copy("sitemap.xml");k="sitemap.txt"
        with patch.object(sm,"build",return_value="valid"):
            (self.r/k).write_bytes(b"valid");cb.validate(self.r,{k})
            (self.r/k).write_bytes(b"invalid")
            with self.assertRaises(SystemExit):cb.validate(self.r,{k})
    def test_staging(self):
        import core_runtime as rt
        from types import SimpleNamespace
        for k in ["data/activity_master.json","data/quotes.json","data/share/conclusion_copy.json","data/share/hook_candidates.json","debate/index.html","debate/xiangzhe-taiyang-lowest.html","legacy-home.html","tools/install_tasks.ps1","unknown"]:
            with patch.object(rt,"timed",return_value=SimpleNamespace(stdout=k.encode()+b"\0")):
                with self.assertRaises(SystemExit):rt.stage_args()
    def test_dirty_owner(self):
        from types import SimpleNamespace
        import core_runtime as rt
        for k in cb.IMMUTABLE:
            with patch.object(rt,"timed",return_value=SimpleNamespace(stdout=(" M "+k+chr(0)).encode())):
                with self.assertRaises(SystemExit):rt.require_clean()
    def test_real_map(self):
        cb.validate(R,{"sitemap.txt"})
    def test_exclusions(self):
        f=self.copy("project_b/apply_song_exclusions.py");self.copy("data/excluded_songs.json")
        self.assertNotIn("E:",f.read_text("utf8"))
        self.copy("dashboard/dashboard_data.json")
        base=cb.fingerprint(self.r)
        # Private operational dependency is now explicit; preserve the original protected-file assertion.
        import os
        for n in ("operational_raw.py","public_song_display.py"):
            self.copy("project_b/"+n)
        with tempfile.TemporaryDirectory() as external:
            private=Path(external)
            env=dict(os.environ,WX409_OPERATIONAL_RAW_ROOT=str(private/"absent"))
            failed=subprocess.run([sys.executable,"-B",str(f)],env=env,capture_output=True)
            self.assertNotEqual(failed.returncode,0)
            cb.unchanged(self.r,base)
            raw=private/"raw";raw.mkdir()
            pool={"count":1,"songs":[{"uid":"L:fixture-public-id","name":"fixture public song"}]}
            (raw/"songs_compact.json").write_text(json.dumps(pool),encoding="utf8")
            (raw/"dashboard_data.json").write_text(json.dumps({"song_index":pool["songs"]}),encoding="utf8")
            receipt=private/"receipt.json";receipt.write_text("[]",encoding="utf8")
            approval=private/"approval.json";approval.write_text(json.dumps({"schema":1,"private_originals":str(receipt),"material_records":[]}),encoding="utf8")
            public=self.r/"tavern/songs_compact.json";public.parent.mkdir();public.write_text(json.dumps(pool),encoding="utf8")
            env.update(WX409_OPERATIONAL_RAW_ROOT=str(raw),WX409_REGISTRY_REVIEW=str(approval))
            subprocess.run([sys.executable,"-B",str(f)],env=env,check=True)
            self.assertEqual(json.loads(public.read_text("utf8"))["songs"],pool["songs"])
            cb.unchanged(self.r,base)
if __name__=="__main__":unittest.main(verbosity=2)
