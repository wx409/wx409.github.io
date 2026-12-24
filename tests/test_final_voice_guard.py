# -*- coding: utf-8 -*-
"""P0 final guards: strict voice quarantine, no old live monitor/robots/readings re-injection,
strict acoustic audit (fail closed), WIP moments/legacy-home reconciliation boundaries."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402
import audit_voice_numbers  # noqa: E402
import build_nav  # noqa: E402
import site_fix  # noqa: E402


def load_module(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_script(name: str, *args: str):
    return subprocess.run([sys.executable, "-X", "utf8", str(PB / name), *args], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


class StrictVoiceGuardTests(unittest.TestCase):
    def test_voice_is_exact_quarantine_stub_and_guard_passes(self):
        stub = legacy.STUB.format()
        voice = (ROOT / "voice.html").read_text("utf-8")
        self.assertEqual(voice, stub)
        self.assertIn('<meta name="robots" content="noindex,follow">', voice)
        self.assertIn('http-equiv="refresh"', voice)
        self.assertIn('https://wx409.github.io/acoustic-v1.html', voice)
        for bad in ("VOICE_LIVE_START", "VOICE_LIVE_END", "voiceLive", "voiceStatus", "最低音 Top10", "最低音达 B1", 'content="index, follow"'):
            self.assertNotIn(bad, voice)
        guard = load_module("release_guard_test_final", "project_b/release_guard.py")
        guard.verify()
        # Original acoustic data / strict policy sources must remain present (never delete to pass).
        for rel in ("data/vocal_measurements.json", "data/vocal_singles.json", "data/archive_vocal_albums.json",
                    "data/archive_vocal.json", "data/acoustic_usable_v1.json", "acoustic-v1.html"):
            self.assertTrue((ROOT / rel).is_file(), rel)
        self.assertEqual(audit_voice_numbers.validate(ROOT), [])
        self.assertEqual(run_script("audit_voice_numbers.py").returncode, 0)
        self.assertEqual(run_script("build_nav.py", "--check").returncode, 0)

    def test_old_monitor_generator_now_restores_stub_and_never_injects(self):
        mod = load_module("refresh_voice_chain_final", "project_b/refresh_voice_chain.py")
        with tempfile.TemporaryDirectory(prefix="voice_chain_p0_") as td:
            tmp = Path(td)
            old_marker = legacy.STUB.format().replace(
                "</body>", "<!-- VOICE_LIVE_START --><div id=\"voiceLive\">最低音 Top10 最低音达 B1</div><!-- VOICE_LIVE_END -->\n</body>")
            old_marker = old_marker.replace("noindex,follow", "index, follow")
            (tmp / "voice.html").write_text(old_marker, encoding="utf-8")
            with mock.patch.object(mod, "ROOT", tmp), \
                 mock.patch.object(mod, "run", lambda script: 0), \
                 mock.patch.object(legacy, "ROOT", tmp):
                self.assertEqual(mod.main(), 0)
            after = (tmp / "voice.html").read_text("utf-8")
            self.assertEqual(after, legacy.STUB.format())
            self.assertNotIn("VOICE_LIVE_START", after)
            self.assertNotIn("最低音 Top10", after)
            # idempotent + backup of written-old page is kept under temp (raw acoustic data untouched)
            with mock.patch.object(mod, "ROOT", tmp), \
                 mock.patch.object(mod, "run", lambda script: 0), \
                 mock.patch.object(legacy, "ROOT", tmp):
                self.assertEqual(mod.main(), 0)
            self.assertEqual((tmp / "voice.html").read_text("utf-8"), legacy.STUB.format())
            src = (PB / "refresh_voice_chain.py").read_text("utf-8")
            self.assertNotIn("fetch('data/vocal_measurements.json", src)
            self.assertNotIn("voiceLiveBody", src)
            self.assertNotIn("<!-- VOICE_LIVE_START -->", src)

    def test_old_ability_and_singles_injectors_cannot_repopulate_quarantined_voice(self):
        # inject_ability_blocks: strips old live ACILITY block and restores voice stub
        ab = load_module("inject_ability_final", "project_b/inject_ability_blocks.py")
        with tempfile.TemporaryDirectory(prefix="ability_p0_") as td:
            tmp = Path(td)
            (tmp / "voice.html").write_text(
                legacy.STUB.format().replace("</body>", "<section>old 6.9 音分 最低音 Top10</section></body>"), encoding="utf-8")
            (tmp / "live.html").write_text(
                '<html><body><h1>现场</h1><!-- ABILITY_START --><p>6.9 音分 · 0.14 半音 · 3.2 dB</p><!-- ABILITY_END --><h2>保留正文</h2></body></html>',
                encoding="utf-8")
            with mock.patch.object(ab, "ROOT", tmp), mock.patch.object(legacy, "ROOT", tmp):
                self.assertEqual(ab.main(), 0)
            self.assertEqual((tmp / "voice.html").read_text("utf-8"), legacy.STUB.format())
            live = (tmp / "live.html").read_text("utf-8")
            self.assertNotIn("ABILITY_START", live)
            self.assertNotIn("6.9 音分", live)
            self.assertIn("保留正文", live)
        # inject_singles_block: quarantined voice stub stays untouched even with old refresh markers
        ins = load_module("inject_singles_final", "project_b/inject_singles_block.py")
        with tempfile.TemporaryDirectory(prefix="singles_p0_") as td:
            tmp = Path(td)
            (tmp / "data").mkdir()
            (tmp / "voice.html").write_text(
                legacy.STUB.format().replace("</body>", '<p>singles-supplement old</p></body>'), encoding="utf-8")
            with mock.patch.object(ins, "ROOT", tmp), mock.patch.object(ins, "PAGE", tmp / "voice.html"), \
                 mock.patch.object(ins, "DATA", tmp / "data/vocal_singles.json"), \
                 mock.patch.object(legacy, "ROOT", tmp):
                self.assertEqual(ins.main(), 0)
            self.assertEqual((tmp / "voice.html").read_text("utf-8"), legacy.STUB.format())
            self.assertNotIn("singles-supplement", (tmp / "voice.html").read_text("utf-8"))

    def test_acoustic_report_generator_skips_quarantined_page(self):
        mod = load_module("build_acoustic_report_final", "project_b/build_acoustic_report.py")
        with tempfile.TemporaryDirectory(prefix="acoustic_report_p0_") as td:
            tmp = Path(td)
            out = tmp / "acoustic-report.html"
            out.write_text('<meta name="robots" content="index, follow">old report</html>', encoding="utf-8")
            with mock.patch.object(mod, "ROOT", tmp), mock.patch.object(mod, "OUT", out), \
                 mock.patch.object(legacy, "ROOT", tmp):
                self.assertEqual(mod.main(), 0)
            self.assertEqual(out.read_text("utf-8"), legacy.STUB.format())
            self.assertIn("noindex,follow", out.read_text("utf-8"))

    def test_build_nav_and_site_fix_never_override_quarantined_robots_or_include_pages(self):
        stub = legacy.STUB.format()
        self.assertIn("voice.html", build_nav.LEGACY_QUARANTINE)
        self.assertEqual(build_nav.apply_legacy_noindex("voice.html", stub), stub)
        self.assertNotIn('content="index, follow"', build_nav.apply_legacy_noindex("voice.html", stub))
        for rel in ("voice.html", "vocal.html", "stage.html", "skill.html", "acoustic-report.html"):
            self.assertIn(rel, build_nav.LEGACY_QUARANTINE)
        paths = {p.relative_to(ROOT).as_posix() for p in site_fix.candidates()}
        for rel in legacy.PAGES:
            self.assertNotIn(rel, paths)
        self.assertEqual(site_fix.fix_meta(ROOT / "voice.html", stub), stub)
        self.assertEqual(run_script("build_nav.py", "--check").returncode, 0)

    def test_strict_voice_audit_rejects_mutants_fail_closed(self):
        def fixture(tmp: Path):
            (tmp / "data").mkdir()
            for rel in ("data/acoustic_usable_v1.json", "acoustic-v1.html", "voice.html", "index.html"):
                shutil.copy2(ROOT / rel, tmp / rel)

        with tempfile.TemporaryDirectory(prefix="voice_audit_neg_") as td:
            tmp = Path(td)
            fixture(tmp)
            self.assertEqual(audit_voice_numbers.validate(tmp), [])
            # 1) old monitor block returns on voice
            p = tmp / "voice.html"
            p.write_text(p.read_text("utf-8").replace("</body>", "<div id=\"voiceLive\">最低音 Top10</div></body>"), encoding="utf-8")
            bad = audit_voice_numbers.validate(tmp)
            self.assertTrue(any("quarantine STUB" in x or "VOICE_LIVE" in x or "旧的监视" in x or "旧 voice" in x for x in bad), bad[:4])
        with tempfile.TemporaryDirectory(prefix="voice_audit_neg_") as td:
            tmp = Path(td); fixture(tmp)
            p = tmp / "voice.html"
            p.write_text(p.read_text("utf-8").replace("noindex,follow", "index, follow"), encoding="utf-8")
            self.assertTrue(any("quarantine STUB" in x for x in audit_voice_numbers.validate(tmp)))
        with tempfile.TemporaryDirectory(prefix="voice_audit_neg_") as td:
            tmp = Path(td); fixture(tmp)
            p = tmp / "index.html"
            p.write_text(p.read_text("utf-8").replace("</body>", "<p>王晰的最低稳定音 B1 已确认。</p></body>"), encoding="utf-8")
            self.assertTrue(any("禁止旧声学现行表述" in x for x in audit_voice_numbers.validate(tmp)))
        with tempfile.TemporaryDirectory(prefix="voice_audit_neg_") as td:
            tmp = Path(td); fixture(tmp)
            p = tmp / "data/acoustic_usable_v1.json"
            d = json.loads(p.read_text("utf-8")); d["allowed_claims"][0]["stable"] = True
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            self.assertTrue(any("越权" in x for x in audit_voice_numbers.validate(tmp)))
        with tempfile.TemporaryDirectory(prefix="voice_audit_neg_") as td:
            tmp = Path(td); fixture(tmp)
            p = tmp / "acoustic-v1.html"
            p.write_text(p.read_text("utf-8").replace("703Hz", "999Hz"), encoding="utf-8")
            self.assertTrue(any("现行高音候选" in x for x in audit_voice_numbers.validate(tmp)))

    def test_direct_voice_refresh_bat_and_deploy_have_guards(self):
        bat = (ROOT / "run_voice_refresh.bat").read_bytes().decode("gbk")
        self.assertIn('cd /d "%~dp0"', bat)
        i_audit = bat.index("audit_voice_numbers.py")
        i_add = bat.index("git add ")
        i_push = bat.index("git push ")
        self.assertLess(i_audit, i_add)
        self.assertLess(i_add, i_push)
        self.assertGreaterEqual(bat.count("if errorlevel 1 exit /b 1"), 2)
        deploy_src = (PB / "deploy_all.py").read_text("utf-8")
        self.assertNotIn("generate_voice_page.py\", \"声部", deploy_src)
        self.assertNotIn(r"基线口径\\generate_voice_page.py", deploy_src)
        reg = json.loads((PB / "pipeline_registry.json").read_text("utf-8"))
        ent = next(x for x in reg["tasks"] if x.get("script") == "generate_voice_page.py")
        self.assertFalse(ent.get("in_deploy"))

    def test_moments_wip_body_and_legacy_home_strict_reconciliation(self):
        moments = (ROOT / "moments.html").read_text("utf-8")
        self.assertIn("17:30", moments)
        self.assertIn("<!-- NAV_START -->", moments)
        self.assertIn("<!-- FOOTER_NAV_START -->", moments)
        self.assertIn("值得转发的王晰", moments)
        legacy_home = (ROOT / "legacy-home.html").read_text("utf-8")
        # strict FAQ/meta/no old banner, no new unreviewed blocks; current covered injection blocks kept
        self.assertIn("旧版声学口径已停止现行引用", legacy_home)
        self.assertNotIn("72 首录音室曲目已完成", legacy_home)
        self.assertNotIn("acoustic-review-20261220", legacy_home)
        self.assertNotIn("三条编辑听赏线索", legacy_home)
        self.assertNotIn("已发布 3 条听赏线索", legacy_home)
        self.assertIn("10 条编辑听赏线索已上线", legacy_home)
        self.assertIn("独立复听 0 条", legacy_home)
        self.assertIn("ELEVATOR-DEF:START", legacy_home)
        self.assertIn('rel="alternate" type="application/atom+xml"', legacy_home)
        self.assertIn("analytics.js", legacy_home)
        self.assertIn("TOUR-FACTS:START", legacy_home)
        self.assertIn("ESSAY-QUOTES-INDEX:START", legacy_home)
        head = legacy_home.split("</head>", 1)[0]
        self.assertIn('<meta name="description" content="旧版精简首页（历史存档）｜低处的微光｜王晰人物资料馆：旧版档案入口；旧版声学读数已停止现行引用，现行声学只读 acoustic-v1.html 严格限用版。">', head)
        self.assertNotIn("｜王晰数字档案：数据附来源", head)
        for run_audit in ("audit_injections.py", "audit_phase3.py", "audit_voice_numbers.py"):
            self.assertEqual(run_script(run_audit).returncode, 0, run_audit)


if __name__ == "__main__":
    unittest.main()
