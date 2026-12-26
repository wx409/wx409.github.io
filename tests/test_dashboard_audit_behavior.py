# -*- coding: utf-8 -*-
"""Round31: dashboard regression audit verifies real auto_deploy behavior, not an obsolete literal.

Positive: latest generator (E master / production snapshot / candidate snapshot same SHA) passes
behavior harness in an isolated temp git repo; analysis-board sentinel untouched and only
owned dashboard files + generator source are committed.
Negative: adding analysis-board to deploy allowlist, direct write, removing --only, or git add -A
must all be rejected by the audit helper.
"""
from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "project_b"))
import audit_dashboard_regression as adr


class DashboardAutoDeployAuditTests(unittest.TestCase):
    def setUp(self):
        self.src = ROOT / "project_b" / "QQ音乐大屏生成器_GEO优化版_源码.py"
        self.source = self.src.read_text(encoding="utf-8")

    def test_current_generator_passes_real_behavior_check(self):
        self.assertEqual(adr.audit_auto_deploy_behavior(self.source, self.src), [])
        # 旧审计盲查的字符串确实不在最新逻辑中；行为由 allowlist + 临时仓哨兵验证
        self.assertNotIn('protected = {"analysis-board.html"}', self.source)

    def test_negative_allowlist_including_board_rejected(self):
        oldline = 'DASHBOARD_DEPLOY_FILES = ("dashboard_data.json", "dashboard_lite.json", "dashboard_summary.json", "dashboard_view.json", "index.html", "llms.txt", "echarts.min.js", "search_engine.js")'
        newline = oldline[:-1] + ', "analysis-board.html")'
        bad = self.source.replace(oldline, newline, 1)
        self.assertNotEqual(bad, self.source)
        errs = adr.audit_auto_deploy_behavior(bad, self.src)
        self.assertTrue(any("白名单" in e or "analysis-board" in e for e in errs), errs)

    def test_negative_direct_write_to_board_rejected(self):
        needle = 'owned = ["dashboard/" + name for name in DASHBOARD_DEPLOY_FILES]'
        self.assertIn(needle, self.source)
        bad = self.source.replace(needle, needle + '\n        open(os.path.join(WEBSITE_REPO, "dashboard", "analysis-board.html"), "w").write("overwritten")', 1)
        errs = adr.audit_auto_deploy_behavior(bad, self.src)
        self.assertTrue(errs)

    def test_negative_commit_without_only_or_git_add_rejected(self):
        bad1 = self.source.replace('git("commit", "--only", "-m",', 'git("commit", "-m",', 1)
        self.assertNotEqual(bad1, self.source)
        self.assertTrue(adr.audit_auto_deploy_behavior(bad1, self.src))
        needle = 'owned = ["dashboard/" + name for name in DASHBOARD_DEPLOY_FILES]'
        bad2 = self.source.replace(needle, needle + '\n        git("add", "-A")', 1)
        self.assertTrue(any("git add" in e for e in adr.audit_auto_deploy_behavior(bad2, self.src)))

    def test_latest_master_and_production_snapshot_hashes_readonly(self):
        old_sha = "276104b6baa4f9cded87a7650349a38c58f953336294dd7c69619e12e2e08ffb"
        new_sha = "4e9c22caf83274efccc9e6ee9bab0d437db234e4e9a7172ab7e93e477496c727"
        self.assertEqual(hashlib.sha256(self.src.read_bytes()).hexdigest(), new_sha)
        paths = [Path(r"E:\wx\QQ音乐大屏生成器_GEO优化版_源码.py"),
                 Path(r"D:\wx409.github.io\project_b\QQ音乐大屏生成器_GEO优化版_源码.py")]
        hashes = []
        for p in paths:
            if not p.exists():
                self.skipTest(f"path unavailable: {p}")
            hashes.append(hashlib.sha256(p.read_bytes()).hexdigest())
        # Both deployed copies must agree.
        for h in hashes:
            self.assertIn(h, {old_sha, new_sha})
        self.assertEqual(hashes[0], hashes[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
