# -*- coding: utf-8 -*-
"""Round29 B: market-only public projection; withdrawn acoustic originals live ONLY in private artifacts.

Covers:
- public analysis-v2.html / stats-v2.json / CLAIMS.md contain no withdrawn data;
- candidate repo contains NO legacy originals / raw parquet / old full text; only short status + strict stub;
- private artifacts hold all 10 originals byte-exact with SHA256 manifest;
- old vocal generator scripts cannot write public derivatives (write only private temp, fail harmless without inputs);
- run_all + daily market task stay relative and keep market effects/sensitivity;
- projection functions overwrite polluted outputs deterministically.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
AN = ROOT / "analysis"
sys.path.insert(0, str(AN))
import make_assets as ma
import render_claims as rc

PRIV = Path(r"D:\wx409_DSH_wip_20261225_artifacts\private_withdrawn_acoustic_originals_20261225")


def J(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def norm_time(text: str) -> str:
    return re.sub(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?", "<TS>", text)


class AnalysisPublicProjectionTests(unittest.TestCase):
    WITHDRAWN = ("vocal_claims.min.json", "61.5", "61.7", "706.0", "唱功", "最低稳定音", "现场稳定性", "现场能撑", "B1 到底", "音域跨度", "颤音频率", "ICC(1)")
    OLD_FILES = ("vocal.parquet", "vocal_claims.calculation_original.json", "vocal_claims.public_min.withdrawn.json",
                 "vocal_claims.legacy.json", "vocal_stats.calculation_original.json", "vocal_live.calculation_original.json",
                 "CLAIMS_withdrawn_vocal.md", "ANALYSIS_withdrawn_vocal.md", "page_template_withdrawn_vocal.html",
                 "analysis-v2.withdrawn_vocal.html", "stats-v2.withdrawn_vocal.json")

    def test_public_page_market_only_two_sections_strict_v1_canonical(self):
        for rel in ("analysis/page_template.html", "dashboard/analysis-v2.html"):
            h = (ROOT / rel).read_text(encoding="utf-8")
            low = h.lower()
            for bad in self.WITHDRAWN:
                self.assertNotIn(bad.lower(), low, (rel, bad))
            self.assertNotIn("vocal_claims", low)
            self.assertNotIn('fetch("vocal', low)
            self.assertIn("一、演出后的逐日效应", h)
            self.assertIn("二、换个基线，结论变不变", h)
            self.assertIn('fetch("stats-v2.json")', h)
            self.assertIn("https://wx409.github.io/acoustic-v1.html", h)
            self.assertIn("旧版声学测量内容已停止现行引用", h)
            self.assertEqual(h.count("<h2>"), 3)
            self.assertIn('<link rel="canonical" href="https://wx409.github.io/dashboard/analysis-v2.html">', h)
            self.assertIn('<meta name="description"', h)
            for gone in ("vtable", "c4", "c5", "ptable", "histogram(", "per_song", "V.studio", "V.live"):
                self.assertNotIn(gone, h, (rel, gone))
        self.assertEqual((ROOT / "analysis/page_template.html").read_bytes(), (ROOT / "dashboard/analysis-v2.html").read_bytes())

    def test_public_stats_market_only_and_preserves_tour_data(self):
        new = J(ROOT / "dashboard/stats-v2.json")
        self.assertEqual(set(new), {"schema", "status", "generated_at", "source", "tour", "scope", "strict_acoustic_url", "notice"})
        raw = json.dumps(new, ensure_ascii=False)
        self.assertNotIn("vocal", raw.lower())
        for bad in self.WITHDRAWN:
            self.assertNotIn(bad, raw)
        self.assertEqual(new["schema"], "analysis-v2-public/v1")
        self.assertEqual(new["status"], "current_market_effects_only")
        self.assertEqual(new["strict_acoustic_url"], "https://wx409.github.io/acoustic-v1.html")
        self.assertEqual(new["source"]["raw"], Path(new["source"]["raw"]).name)
        self.assertNotIn(":", new["source"]["raw"])
        self.assertNotRegex(new["source"]["raw"], r"[A-Za-z]:[\\/]")
        self.assertEqual(new["tour"]["n_events"], 90)
        self.assertEqual(len(new["tour"]["curve"]), 15)
        self.assertEqual(len(new["tour"]["sensitivity"]), 8)
        self.assertTrue(new["tour"]["curve"] and "effect_pct" in new["tour"]["curve"][0])
        self.assertTrue(new["tour"]["sensitivity"] and "did_pct" in new["tour"]["sensitivity"][0])
        if (PRIV / "stats-v2.withdrawn_vocal.json").exists():
            old = J(PRIV / "stats-v2.withdrawn_vocal.json")
            for k in ("n_events", "week1_pct", "curve", "sensitivity"):
                self.assertEqual(new["tour"][k], old["tour"][k], k)

    def test_claims_market_only(self):
        c = (ROOT / "analysis/CLAIMS.md").read_text(encoding="utf-8")
        self.assertIn("一、演出效应（同场 DiD，事件级 bootstrap）", c)
        self.assertIn("二、口径敏感性", c)
        self.assertIn("三、口径与限制", c)
        self.assertIn("https://wx409.github.io/acoustic-v1.html", c)
        self.assertIn("旧版声学测量内容已停止现行引用", c)
        for bad in self.WITHDRAWN:
            self.assertNotIn(bad, c)
        for gone in ("音域 ≥2 八度", "B1±50", "72 首"):
            self.assertNotIn(gone, c)
        self.assertNotIn("## 二、唱功", c)

    def test_candidate_has_no_withdrawn_originals_only_short_status(self):
        self.assertFalse((AN / "legacy").exists(), "analysis/legacy must not exist in candidate/public repo")
        found = []
        for p in AN.rglob("*"):
            if p.is_file() and p.name in self.OLD_FILES:
                found.append(p.relative_to(ROOT).as_posix())
        self.assertEqual(found, [], found)
        self.assertFalse((ROOT / "analysis/out").exists() and any((ROOT / "analysis/out").glob("vocal*")), "legacy vocal outputs must not exist in repo")
        st = (ROOT / "analysis/ACOUSTIC_STATUS.md").read_text(encoding="utf-8")
        self.assertIn("状态", st); self.assertIn("withdrawn", st)
        self.assertIn("https://wx409.github.io/acoustic-v1.html", st)
        self.assertIn("SHA256", st)
        for bad in self.WITHDRAWN:
            self.assertNotIn(bad, st)
        # 短状态仅含哈希/版本凭证，不含旧正文或旧原始数据块
        self.assertLess(len(st.encode("utf-8")), 5000)
        self.assertNotIn('"rows"', st); self.assertNotIn("per_song", st); self.assertNotIn("__table", st)
        hashes = sorted(set(re.findall(r"\b[0-9a-f]{64}\b", st)))
        self.assertEqual(len(hashes), 10)
        a = (ROOT / "analysis/ANALYSIS.md").read_text(encoding="utf-8")
        self.assertNotIn("analysis/legacy", a)
        for bad in self.WITHDRAWN:
            self.assertNotIn(bad, a)
        self.assertIn("ACOUSTIC_STATUS.md", a)

    def test_private_artifacts_hold_all_originals_by_sha(self):
        self.assertTrue(PRIV.exists(), "private artifacts originals directory missing")
        man = J(PRIV / "PRIVATE_LEGACY_MANIFEST.json")
        self.assertEqual(man["status"], "legacy_withdrawn")
        self.assertTrue(man["private_artifacts_only"])
        self.assertTrue(man["not_for_public_or_repo"])
        self.assertEqual(len(man["files"]), 10)
        for f in man["files"]:
            p = PRIV / f["name"]
            self.assertTrue(p.exists(), f)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), f["sha256"], f["name"])
            self.assertEqual(p.stat().st_size, f["bytes"])
        st = (ROOT / "analysis/ACOUSTIC_STATUS.md").read_text(encoding="utf-8")
        for f in man["files"]:
            self.assertIn(f["sha256"], st, f["name"])
        # 确认原归档确实含旧声学材料（仅私有 artifacts；据此验证我们不是在候选里删了空目录）
        self.assertTrue((PRIV / "vocal.parquet").exists())
        self.assertIn("studio", J(PRIV / "vocal_claims.calculation_original.json"))

    def test_old_public_url_is_strict_status_stub_only(self):
        stub_path = ROOT / "dashboard/vocal_claims.json"
        self.assertTrue(stub_path.exists())
        self.assertEqual(stub_path.read_bytes(), (ROOT / "analysis/vocal_claims_withdrawn_stub.json").read_bytes())
        stub = J(stub_path)
        self.assertEqual(stub["schema"], "withdrawn-acoustic-stub/v1")
        self.assertEqual(stub["status"], "withdrawn")
        self.assertTrue(stub["withdrawn"]); self.assertTrue(stub["not_for_current_citation"])
        self.assertEqual(stub["superseded_by"], "https://wx409.github.io/acoustic-v1.html")
        self.assertLess(stub_path.stat().st_size, 2000)
        raw = json.dumps(stub, ensure_ascii=False)
        for bad in self.WITHDRAWN + ("studio", "per_song", "b1", "metrics", "live_stability", "low_hz", "span_octaves"):
            self.assertNotIn(bad, raw.lower(), bad)
        self.assertNotIn("studio", stub); self.assertNotIn("live", stub); self.assertNotIn("per_song", stub)
        # 旧声学页面 URL 已是严格 stub（refresh + canonical 到 acoustic-v1，无旧内容）
        for rel in ("vocal.html", "voice.html", "stage.html", "acoustic-report.html"):
            h = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('http-equiv="refresh"', h, rel)
            self.assertIn('href="https://wx409.github.io/acoustic-v1.html"', h, rel)
            self.assertNotIn("61.5", h); self.assertNotIn("最低稳定音", h)

    def test_projection_functions_overwrite_toxic_polluted_outputs_idempotently(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td); (t / "out").mkdir()
            curve = {"n_events": 7, "week1_pct": 2.5, "heterogeneity": {"content_type": [{"group": "x", "n": 2, "effect_pct": 3.0}]},
                     "curve": [{"rel": 0, "effect_pct": 3.25, "ci_lo_pct": 0.5, "ci_hi_pct": 6.0, "n_events": 7}]}
            sens = {"cells": [{"label": "基线[-7,-1] × 事后[0,6]", "n_events": 7, "did_pct": 1.5, "ci_lo_pct": -1.0, "ci_hi_pct": 4.0,
                               "share_positive": 0.57, "base": [-7, -1], "post": [0, 6]}]}
            manifest = {"src_file": r"E:\wx\index_records\raw_archive\raw_fixture.json", "sha256": "abc123", "rows": 999,
                        "dates": 100, "date_min": "2026-01-01", "date_max": "2026-04-10"}
            for n, obj in (("curve.json", curve), ("sensitivity.json", sens), ("raw_panel.manifest.json", manifest)):
                (t / "out" / n).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
            # 预先塞入旧式污染输出（模拟旧生成器再生 4 个旧派生中的 stats-v2 与 CLAIMS）
            (t / "out" / "stats-v2.json").write_text(json.dumps({"tour": curve, "vocal": {"old_claim": "TOXIC-ACOUSTIC"}}), encoding="utf-8")
            (t / "CLAIMS.md").write_text("旧声学 TOXIC-ACOUSTIC 最低稳定音 61.5", encoding="utf-8")
            old_out, old_dest = ma.OUT, rc.DEST
            try:
                ma.OUT = t / "out"; rc.OUT = t / "out"; rc.DEST = t / "CLAIMS.md"
                ma.main(); rc.main()
                s1 = (t / "out" / "stats-v2.json").read_text(encoding="utf-8")
                c1 = (t / "CLAIMS.md").read_text(encoding="utf-8")
                ma.main(); rc.main()
                s2 = (t / "out" / "stats-v2.json").read_text(encoding="utf-8")
                c2 = (t / "CLAIMS.md").read_text(encoding="utf-8")
            finally:
                ma.OUT, rc.DEST = old_out, old_dest
            self.assertNotIn("TOXIC", s1); self.assertNotIn("TOXIC", c1)
            self.assertNotIn("vocal", s1.lower()); self.assertNotIn("61.5", c1)
            self.assertEqual(norm_time(s1), norm_time(s2)); self.assertEqual(norm_time(c1), norm_time(c2))
            p = json.loads(s1)
            self.assertEqual(p["source"]["raw"], "raw_fixture.json")  # 外部机器路径被剥为 basename
            self.assertEqual(p["tour"], {"n_events": 7, "curve": curve["curve"], "week1_pct": 2.5,
                                         "heterogeneity": curve["heterogeneity"], "sensitivity": sens["cells"]})
            # 公开 stub 不随旧输出污染；源 stub 总是严格状态
            stub = J(AN / "vocal_claims_withdrawn_stub.json")
            self.assertEqual(stub["status"], "withdrawn")
            self.assertNotIn("TOXIC", (AN / "vocal_claims_withdrawn_stub.json").read_text(encoding="utf-8"))

    def test_old_vocal_scripts_cannot_write_public_derivatives(self):
        # 4 个旧公开派生的当前安全哈希
        protected = ["dashboard/analysis-v2.html", "dashboard/stats-v2.json", "dashboard/vocal_claims.json", "analysis/CLAIMS.md"]
        before = {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in protected}
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", WX409_LEGACY_ACOUSTIC_OUT=str(Path(td) / "private"))
            for script in ("vocal_stats.py", "vocal_live.py", "vocal_build.py"):
                # 无私有输入时这些旧脚本应失败或 no-op，不得污染公开路径
                subprocess.run([sys.executable, "-B", "-X", "utf8", str(AN / script)], cwd=str(ROOT), env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(before, {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in protected})
            self.assertFalse((ROOT / "analysis/out").exists() and any((ROOT / "analysis/out").glob("vocal*")))
            # 显式指定私有临时目录时，旧脚本只允许把 legacy 输出写进该私有目录；不得有公开文件名/无 legacy 标记
            if (Path(td) / "private").exists():
                names = {p.name for p in (Path(td) / "private").glob("*")}
                self.assertNotIn("vocal_claims.min.json", names)
                self.assertNotIn("vocal_claims.json", names)
                for p in (Path(td) / "private").glob("*vocal_claims*"):
                    self.assertIn("legacy_", p.name)
        for name in ("vocal_build.py", "vocal_stats.py", "vocal_live.py"):
            t = (AN / name).read_text(encoding="utf-8")
            self.assertIn("WX409_LEGACY_ACOUSTIC_OUT", t)
            self.assertIn("tempfile.gettempdir()", t)
            self.assertNotIn('HERE / "out"', t)
            self.assertNotIn('parent / "out"', t)
            self.assertIn("legacy_withdrawn", t)
            self.assertIn("not_for_public_citation", t)
            self.assertIn("acoustic-v1.html", t)
            self.assertNotIn("dashboard/", t)
        b = (AN / "build.py").read_text(encoding="utf-8")
        self.assertNotIn("vocal_measurements.json", b); self.assertNotIn("vocal.parquet", b)

    def test_run_all_and_daily_entry_relative_and_market_task_not_disabled(self):
        ps = (AN / "run_all.ps1").read_text(encoding="utf-8")
        self.assertIn("$root = $PSScriptRoot", ps); self.assertIn("$repo = Split-Path -Parent $root", ps)
        self.assertNotIn(r"D:\wx409.github.io", ps); self.assertNotIn("E:\\", ps)
        for gone in ("vocal_stats.py", "vocal_live.py", "vocal_build.py"):
            self.assertNotIn(gone, ps)
        for need in ("build.py", "build_panel_raw.py", "stats_did.py", "stats_sensitivity.py", "curve_did.py", "make_assets.py", "render_claims.py"):
            self.assertIn(need, ps)
        self.assertIn("vocal_claims_withdrawn_stub.json", ps)
        self.assertNotIn("vocal_claims.min.json", ps)
        self.assertNotIn("Remove-Item -LiteralPath $stale", ps)
        daily = (PB / "index_daily_all.py").read_text(encoding="utf-8")
        self.assertIn("ROOT = Path(__file__).resolve().parent.parent", daily)
        self.assertNotIn('ROOT = Path(r"D:\\wx409.github.io")', daily)
        for step in ("index_gap_check.py", "index_backfill.py", "compute_baseline_v1.py", "generate_year_cards.py", "build_calibers.py", "index_daily_backup.py", "analysis"):
            self.assertIn(step, daily)


if __name__ == "__main__":
    unittest.main(verbosity=2)
