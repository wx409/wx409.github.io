# -*- coding: utf-8 -*-
"""Round31: retired legacy acoustic generators stop at SOURCE (not via post-build cleanup only).

Runs guarded scripts directly in the candidate (all guards return before any file write/read of old
data); asserts every quarantine page hash unchanged and market/non-target data untouched.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "project_b"))
import quarantine_legacy_acoustic_pages as legacy


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class LegacySourceGuardTests(unittest.TestCase):
    SCRIPTS = [
        ("build_share_page.py", "跳过旧分享页"),
        ("build_series_pages.py", "跳过旧系列页"),
        ("build_singing_pages.py", "跳过旧声学文章页"),
        ("build_facts_section.py", "跳过旧声学可引用事实段"),
        ("build_intonation_page.py", "跳过旧声学音准专题"),
        ("build_long_phrase_page.py", "跳过旧声学长句专题"),
        ("inject_long_notes.py", "跳过旧长声读数注入"),
        ("inject_top_verified.py", "跳过旧人耳确认最高音"),
        ("build_legacy_notes.py", "跳过旧声学归档提示注入"),
        ("refresh_vocal_pages.py", "旧声学汇总自动重算已停用"),
    ]

    def test_patched_sources_have_guards_and_no_hardcoded_prod_root(self):
        for name, _ in self.SCRIPTS:
            p = ROOT / "project_b" / name
            t = p.read_text(encoding="utf-8")
            self.assertTrue("quarantine" in t or "已停用" in t, name)
            self.assertNotIn(r'Path(r"D:\wx409.github.io")', t, name)
            self.assertNotIn("Path(r'D:\\wx409.github.io')", t, name)
        # 既有真实定时链中的旧声学生成器也必须有源级 guard/隔离
        for name in ("build_acoustic_report.py", "build_compact.py", "build_insight_page.py", "build_insight_charts.py",
                     "build_stage_page.py", "build_skill_page.py", "build_topic_page.py", "build_topic_cards.py",
                     "build_versions_page.py", "refresh_voice_chain.py", "song_growth.py", "song_growth_watcher.py",
                     "dashboard_freshness.py", "inject_ability_blocks.py", "inject_singles_block.py"):
            t = (ROOT / "project_b" / name).read_text(encoding="utf-8")
            self.assertIn("quarantine", t, name)
        # build_today 已改为只发布已核演出/公开材料（不再生成旧声学日记）
        bt = (ROOT / "project_b" / "build_today.py").read_text(encoding="utf-8")
        self.assertIn("旧声学读数不发布", bt)
        template = bt.split('raw_html = f"""', 1)[1].split('"""', 1)[0]
        self.assertNotIn("最低稳定音", template)
        self.assertNotIn("61.5", template)

    def test_guarded_scripts_run_without_touching_retired_pages_or_market_data(self):
        protected = [ROOT / p for p in legacy.PAGES if (ROOT / p).exists()]
        market = [ROOT / p for p in ("dashboard/dashboard_data.json", "dashboard/dashboard_view.json", "dashboard/dashboard_summary.json",
                                     "dashboard/index.html", "data/calibers.json", "data/platform_metrics_latest.json")]
        before = {str(p.relative_to(ROOT)): sha(p) for p in protected + market}
        for name, marker in self.SCRIPTS:
            r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "project_b" / name)], cwd=str(ROOT),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stdout[-500:]} {r.stderr[-500:]}")
            self.assertIn(marker, r.stdout + r.stderr, name)
        after = {str(p.relative_to(ROOT)): sha(p) for p in protected + market}
        self.assertEqual(before, after, "guarded legacy generator changed retired page or market data")


if __name__ == "__main__":
    unittest.main(verbosity=2)
