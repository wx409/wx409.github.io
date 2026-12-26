# -*- coding: utf-8 -*-
"""Round29 core-task blocker: build_academic must not dirty academic.html on date-only rollover.

Root cause: PAGE_BUILT=today injected "页面重建：YYYY-MM-DD"; daily rebuild rewrites only that date,
leaving unreviewed WIP academic.html and making auto_update fail-closed
"Unreviewed work present. Automatic publication blocked: academic.html".
Fix is generator idempotence (compare substantive text ignoring volatile date/nav), NOT loosening guard.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "project_b" / "build_academic.py"
sys.path.insert(0, str(ROOT / "project_b"))


def load_mod():
    spec = importlib.util.spec_from_file_location("build_academic_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AcademicGeneratorIdempotentTests(unittest.TestCase):
    def test_date_and_nav_only_diff_is_not_substantive(self):
        m = load_mod()
        a = '<p class="meta">文献索引数据日期：2026-09-11　｜　页面重建：2026-12-23（数据源 <code>data/literature.json</code>，由 <code>project_b/build_academic.py</code> 自动渲染）。</p>'
        b = a.replace("2026-12-23", "2026-12-25")
        self.assertEqual(m.substantive_text(a), m.substantive_text(b))
        # 普通正文里出现同样的日期短语，不是机器 meta 格式，必须保持敏感（不归一）
        self.assertNotEqual(m.substantive_text("<p>正文：页面重建：2026-12-23</p>"), m.substantive_text("<p>正文：页面重建：2026-12-25</p>"))
        self.assertNotEqual(m.substantive_text(a.replace("页面重建：2026-12-23（数据源", "页面重建：2026/12/23（数据源")), m.substantive_text(a))
        c = "<!-- NAV_START -->old<!-- NAV_END -->正文"
        d = "<!-- NAV_START -->new nav<!-- NAV_END -->正文"
        self.assertEqual(m.substantive_text(c), m.substantive_text(d))
        e = b + "<p>新增文献条目</p>"
        self.assertNotEqual(m.substantive_text(a), m.substantive_text(e))
        # 数据日期变化本身应视为实质变化（LIT_GENERATED 变更需要写盘）
        f = "<p>文献索引数据日期：2026-12-24　｜　页面重建：2026-12-25（数据源）</p>"
        g = "<p>文献索引数据日期：2026-12-26　｜　页面重建：2026-12-25（数据源）</p>"
        self.assertNotEqual(m.substantive_text(f), m.substantive_text(g))

    def test_real_candidate_run_does_not_rewrite_academic_html(self):
        p = ROOT / "academic.html"
        h0 = hashlib.sha256(p.read_bytes()).hexdigest()
        for _ in range(2):
            r1 = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT), "--check"], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            r2 = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT)], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("无实质变化，跳过写入", r2.stdout)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), h0, "date-only regeneration must not dirty academic.html")

    def test_substantive_text_negative_cases_do_not_hide_real_changes(self):
        m = load_mod()
        old = (ROOT / "academic.html").read_text(encoding="utf-8")
        doc = json.loads((ROOT / "data" / "literature.json").read_text(encoding="utf-8"))
        fresh = m.build(doc)
        self.assertEqual(m.substantive_text(old), m.substantive_text(fresh))
        old_norm = m.substantive_text(old)
        built_date = re.search(r"页面重建：(\d{4}-\d{2}-\d{2})（数据源", old)[1]
        # 仅精确机器日期（meta 段落 + 标准格式）与已知完整固定 SEO 片段可归一
        self.assertEqual(m.substantive_text(old.replace("网页重建", "页面重建")), old_norm)
        self.assertEqual(m.substantive_text(old.replace(f"页面重建：{built_date}（数据源", "页面重建：2026-12-25（数据源")), old_norm)
        negatives = {
            "real_body_text": old.replace("</body>", "<p>新增真实正文：老师逐字点评</p></body>"),
            "body_page_rebuild_phrase": old.replace("</body>", "<p>正文里的页面重建：2026-12-25 只是普通文字</p></body>"),
            "body_brand_suffix_phrase": old.replace("</body>", "<p>正文补充｜王晰数字档案：非固定注入内容</p></body>"),
            "data_date_changed": old.replace("文献索引数据日期：2026-09-11", "文献索引数据日期：2026-12-24"),
            "bad_date_format": old.replace(f"页面重建：{built_date}（数据源", "页面重建：2026/12/23（数据源"),
            "description_base_changed": old.replace("王晰演唱专题研究、男低音与中低音花腔技法", "王晰演唱专题研究X、男低音与中低音花腔技法"),
            "description_suffix_typo": old.replace("含音域、现场、作品、问答与研究索引。", "含音域、现场、作品、问答、研究索引。"),
            "description_extra_after_suffix": old.replace("含音域、现场、作品、问答与研究索引。\">", "含音域、现场、作品、问答与研究索引。额外营销语。\">"),
            "description_second_suffix": old.replace("含音域、现场、作品、问答与研究索引。\">", "含音域、现场、作品、问答与研究索引。含音域、现场、作品、问答与研究索引。\">"),
            "wrong_robots_content": old.replace('<meta name="robots" content="index, follow">', '<meta name="robots" content="noindex,follow">'),
            "wrong_feed_path": old.replace("https://wx409.github.io/feed.xml", "https://wx409.github.io/feed2.xml"),
            "wrong_breadcrumb_path": old.replace('"item": "https://wx409.github.io/acoustic-v1.html"', '"item": "https://wx409.github.io/voice.html"'),
            "wrong_breadcrumb_name": old.replace('"name": "学术研究"', '"name": "学术研究X"'),
            "wrong_analytics_path": old.replace('/assets/analytics.js', '/assets/analytics2.js'),
            "wrong_analytics_site": old.replace('{site:"wx409"}', '{site:"other"}'),
            "wrong_robots_path_in_desc": old.replace("王晰数字档案：数据附来源", "王晰数字档案：数据附来源X"),
        }
        for name, mutated in negatives.items():
            self.assertNotEqual(m.substantive_text(mutated), old_norm, f"negative changed content was hidden: {name}")

    def test_real_seo_injection_provenance_audit_and_negative_mutations(self):
        import audit_academic_seo as audit
        import build_academic as ba
        html = (ROOT / "academic.html").read_text(encoding="utf-8")
        self.assertEqual(audit.audit_provenance(), [])
        self.assertEqual(audit.audit_html(html), [])
        bads = {
            "robots_noindex": html.replace(ba.ACADEMIC_ROBOTS, '<meta name="robots" content="noindex,follow">'),
            "feed_wrong_path": html.replace(ba.ACADEMIC_FEED_LINK, ba.ACADEMIC_FEED_LINK.replace("feed.xml", "feed2.xml")),
            "breadcrumb_wrong_path": html.replace('"item": "https://wx409.github.io/acoustic-v1.html"', '"item": "https://wx409.github.io/voice.html"'),
            "analytics_wrong_path": html.replace("/assets/analytics.js", "/assets/analytics2.js"),
            "description_suffix_typo": html.replace(ba.ACADEMIC_DESC_SUFFIX, ba.ACADEMIC_DESC_SUFFIX.replace("含音域、现场、作品、问答与研究索引。", "含音域、现场、作品、问答、研究索引。")),
            "description_no_base": html.replace(ba.ACADEMIC_DESC_SUFFIX, "｜王晰数字档案").replace("王晰数字档案", "x", 1),
            "missing_feed": html.replace(ba.ACADEMIC_FEED_LINK + "\n", ""),
            "missing_breadcrumb": html.replace(ba.ACADEMIC_BREADCRUMB_LD, ""),
        }
        for name, mutated in bads.items():
            self.assertTrue(audit.audit_html(mutated), f"SEO audit failed to catch negative: {name}")

    def test_guard_files_unchanged_vs_production_base(self):
        # Reviewed CORE integration baseline (2026-12-26 R39); later content-only patches must not touch any approved guard bytes. Previous content-only base 19fe222e was verified before CORE integration.
        base = "676e6671691e782a271dcb5f0ab404cad53c0394"
        r = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", base, "--", "project_b/auto_update.py", "project_b/release_guard.py", "project_b/deploy_all.py"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stdout.strip(), "", "do not loosen auto-update guard; fix generator idempotence instead")

    def test_production_wip_is_date_only_difference_read_only(self):
        prod = Path(r"D:\wx409.github.io\academic.html")
        if not prod.exists():
            self.skipTest("production academic.html unavailable")
        spec = importlib.util.spec_from_file_location("production_academic_readonly", prod.parent / "project_b/build_academic.py")
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        head = subprocess.check_output(["git", "-C", str(prod.parent), "show", "HEAD:academic.html"]).decode("utf8")
        wip = prod.read_text(encoding="utf-8")
        # Compare production to its own committed generation, not an intentionally corrected candidate.
        self.assertEqual(m.substantive_text(head), m.substantive_text(wip))


if __name__ == "__main__":
    unittest.main(verbosity=2)
