# -*- coding: utf-8 -*-
"""Round37 regressions: offline audit guard, pinned WIP approval, redirects."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "tools" / "round37_offline_guard"


def load_core_runtime():
    spec = importlib.util.spec_from_file_location("cr_r37", ROOT / "project_b" / "core_runtime.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Round37IsolationTests(unittest.TestCase):
    def test_guard_blocks_forbidden_writes_and_network_but_allows_reads(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            forbidden = base / "forbidden"
            forbidden.mkdir()
            (forbidden / "read.txt").write_text("read-ok", encoding="utf-8")
            allowed = base / "allowed"
            allowed.mkdir()
            log = base / "guard.jsonl"
            env = dict(os.environ)
            env.update({
                "PYTHONPATH": str(GUARD),
                "WX409_OFFLINE_GUARD": "1",
                "WX409_OFFLINE_GUARD_LOG": str(log),
                "WX409_OFFLINE_FORBIDDEN_ROOTS": str(forbidden),
            })
            code = (
                "import json,socket;from pathlib import Path;"
                f"f=Path({str(forbidden)!r});a=Path({str(allowed)!r});"
                "out={'read':(f/'read.txt').read_text()};"
                "out['write']='DENIED';"
                "\ntry:\n (f/'x.txt').write_text('x')\nexcept PermissionError:\n pass\nelse:\n out['write']='ALLOWED'\n"
                "try:\n socket.getaddrinfo('example.com',443)\nexcept PermissionError:\n out['net']='DENIED'\nelse:\n out['net']='ALLOWED'\n"
                "(a/'ok.txt').write_text('ok');out['allowed']=(a/'ok.txt').read_text();"
                "print(json.dumps(out))"
            )
            r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], env=env,
                               capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout.strip())
            self.assertEqual(out["read"], "read-ok")
            self.assertEqual(out["write"], "DENIED")
            self.assertEqual(out["net"], "DENIED")
            self.assertEqual(out["allowed"], "ok")
            rows = [json.loads(x) for x in log.read_text("utf-8").splitlines() if x.strip()]
            denies = [x for x in rows if x.get("event") == "DENY"]
            self.assertGreaterEqual(len(denies), 2)

    def test_preexisting_wip_requires_exact_committed_hash(self):
        cr = load_core_runtime()
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            def git(*args):
                return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                      capture_output=True)
            git("init", "-q")
            git("config", "user.email", "t@local")
            git("config", "user.name", "t")
            (repo / "project_b").mkdir()
            target = repo / "data" / "generated.json"
            target.parent.mkdir()
            body = b'{"generated": "2026-12-26"}\n'
            target.write_bytes(body)
            digest = hashlib.sha256(body).hexdigest()
            manifest = {"schema": "wx409-preexisting-generated-wip/v1",
                        "entries": [{"path": "data/generated.json", "lf_sha256": digest}]}
            (repo / "project_b" / "prewip_reviewed.json").write_text(
                json.dumps(manifest), encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", "init")
            cr.ROOT = repo
            cr._PREWIP_CACHE = None
            self.assertTrue(cr.reviewed_preexisting_wip("data/generated.json"))
            # CRLF vs LF normalisation is intentional; any content byte change fails.
            target.write_bytes(body.replace(b"\n", b"\r\n"))
            cr._PREWIP_CACHE = None
            self.assertTrue(cr.reviewed_preexisting_wip("data/generated.json"))
            target.write_bytes(body + b" ")
            cr._PREWIP_CACHE = None
            self.assertFalse(cr.reviewed_preexisting_wip("data/generated.json"))
            # Worktree cannot widen the committed policy.
            manifest2 = {"schema": "wx409-preexisting-generated-wip/v1",
                         "entries": [{"path": "data/generated.json",
                                      "lf_sha256": hashlib.sha256(body + b" ").hexdigest()}]}
            (repo / "project_b" / "prewip_reviewed.json").write_text(
                json.dumps(manifest2), encoding="utf-8")
            cr._PREWIP_CACHE = None
            self.assertFalse(cr.reviewed_preexisting_wip("data/generated.json"))

    def test_core_outputs_and_pinned_wip_manifest(self):
        outputs = set((ROOT / "project_b" / "core_outputs.txt").read_text("utf-8").splitlines())
        for rel in ("dashboard/stats-v2.json", "data/archive_digest.json", "acoustic-report.html",
                    "data/music-index.html", "live-intonation.html", "live-long-phrase.html",
                    "versions.html", "vnext/topics/index.html",
                    "vnext/topics/low-voice-and-choice.html",
                    "vnext/topics/poetry-and-voice.html",
                    "vnext/topics/voice-as-instrument.html", "data/最优音频清单.xlsx",
                    "data/archive_stage_tour.json", "data/vocal_nightly_history.json"):
            self.assertIn(rel, outputs)
        doc = json.loads((ROOT / "project_b" / "prewip_reviewed.json").read_text("utf-8"))
        self.assertEqual(doc["schema"], "wx409-preexisting-generated-wip/v1")
        self.assertEqual(len(doc["entries"]), 9)
        for e in doc["entries"]:
            self.assertIn(e["path"], outputs)
            self.assertRegex(e["lf_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(e["raw_sha256"], r"^[0-9a-f]{64}$")
            if e["path"] == "data/最优音频清单.xlsx":
                self.assertEqual(e.get("match"), "raw")
            else:
                self.assertIn(e.get("match", "lf"), ("lf",))
            self.assertNotRegex(json.dumps(e, ensure_ascii=False), r"[A-Za-z]:[\\/]")

    def test_external_redirects_and_safe_build_exclusions_present(self):
        checks = {
            "template_patches.py": "WX409_TEMPLATE_MASTER",
            "build_skill_card.py": "WX409_SKILL_CARD_BIO_DIR",
            "build_asset_streams.py": "WX409_ASSET_STREAMS_MD",
            "update_praise_library.py": "WX409_PRAISE_LIBRARY_TARGET",
            "build_explore_findings.py": "WX409_EXPLORE_FINDINGS_MD",
            "build_audio_assets.py": "WX409_AUDIO_ASSETS_MD",
            "build_content_calendar.py": "WX409_TREND_DRAFTS_WEEKLY",
            "build_language_profile.py": "WX409_LANGUAGE_PROFILE_FULL",
            "build_conclusion_copy.py": "WX409_CONCLUSION_COPY_MD",
            "build_hook_candidates.py": "WX409_HOOK_CANDIDATES_DIR",
        }
        for fn, marker in checks.items():
            txt = (ROOT / "project_b" / fn).read_text("utf-8")
            self.assertIn(marker, txt, fn)
        deploy = (ROOT / "project_b" / "deploy_all.py").read_text("utf-8")
        self.assertIn('"build_cross_wording.py"', deploy)
        self.assertIn('"build_danmaku_timeline.py"', deploy)
        self.assertIn("inject_claim_constraints.py", deploy)
        notify = (ROOT / "project_b" / "notify.py").read_text("utf-8")
        self.assertIn('Path(__file__).resolve().parent.parent / "data" / "notifications.json"', notify)
        freshness = (ROOT / "project_b" / "dashboard_freshness.py").read_text("utf-8")
        self.assertIn("WX409_OFFLINE_GUARD", freshness)
        self.assertIn("WX409_SANDBOX_BUILD", freshness)


if __name__ == "__main__":
    unittest.main(verbosity=2)
