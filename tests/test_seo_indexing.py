#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Google/Bing indexability fixes regression (2026-12-24)."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
SITE = "https://wx409.github.io/"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def page(body: str = "<h1>ok</h1>", canonical: str | None = None, robots: str | None = None,
         extra_head: str = "") -> str:
    c = f'<link rel="canonical" href="{canonical}">' if canonical else ""
    r = f'<meta name="robots" content="{robots}">' if robots else ""
    return f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>t</title>{c}{r}{extra_head}</head><body>{body}</body></html>'


def locs_of(xml: str) -> list[str]:
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)


def lm_of(xml: str, loc: str) -> str | None:
    m = re.search(r"<loc>" + re.escape(loc) + r"</loc>\s*<lastmod>([^<]+)</lastmod>", xml)
    return m.group(1) if m else None


def load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SitemapPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_idx_policy_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = lambda rel, text: self._w(rel, text)
        w("index.html", page(canonical="https://wx409.github.io/"))
        w("good.html", page(canonical="https://wx409.github.io/good.html"))
        w("中文页.html", page(canonical="https://wx409.github.io/%E4%B8%AD%E6%96%87%E9%A1%B5.html"))
        w("dir/index.html", page(canonical="https://wx409.github.io/dir/"))
        w("noidx.html", page(canonical="https://wx409.github.io/noidx.html", robots="noindex,follow"))
        w("refresh.html", page(canonical="https://wx409.github.io/refresh.html", extra_head='<meta http-equiv="refresh" content="2;url=/good.html">'))
        w("other.html", page(canonical="https://wx409.github.io/good.html"))
        w("missingcanon.html", page())
        w("conflict.html", page(canonical="https://wx409.github.io/conflict.html", extra_head='<link rel="canonical" href="https://wx409.github.io/good.html">'))
        w("external.html", page(canonical="https://example.com/x.html"))
        w("data/music-index.html", page(canonical="https://wx409.github.io/data/music-index.html"))
        w("data/calibers.md", "calibers")
        w("data/kb/kb_digest.md", "digest")
        w("feed.xml", "feed")
        w("project_b/sitemap_policy.py", "# internal")
        w("llms.txt", "llms")
        w("stories/story-real.html", page(canonical="https://wx409.github.io/story-real.html",
                                          extra_head='<meta property="og:url" content="https://wx409.github.io/story-real.html"><script type="application/ld+json">{"url":"https://wx409.github.io/story-real.html"}</script>'))
        w("stories/story-self.html", page(canonical="https://wx409.github.io/stories/story-self.html"))
        w("story-real.html", page(canonical="https://wx409.github.io/stories/story-real.html", robots="noindex,follow",
                                   extra_head='<meta http-equiv="refresh" content="0; url=/stories/story-real.html">'))
        w("story-self.html", page(canonical="https://wx409.github.io/stories/story-self.html", robots="noindex,follow",
                                   extra_head='<meta http-equiv="refresh" content="0; url=/stories/story-self.html">'))

    def _w(self, rel, text):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_html_eligibility_and_reasons(self):
        import sitemap_policy as sp
        cases = {
            "index.html": "ok", "good.html": "ok", "中文页.html": "ok", "dir/index.html": "ok",
            "noidx.html": "noindex", "refresh.html": "meta refresh 软跳转", "other.html": "canonical 非自指",
            "missingcanon.html": "缺少 canonical", "conflict.html": "重复/多条 canonical", "external.html": "canonical 不在严格站点白名单",
        }
        for rel, expect in cases.items():
            st = sp.html_page_status(self.tmp, rel)
            self.assertEqual(st["eligible"], expect == "ok", (rel, st))
            if expect != "ok":
                self.assertIn(expect.split()[0], st["reason"], (rel, st))
        self.assertEqual(sp.html_page_status(self.tmp, "index.html")["canonical"], "https://wx409.github.io/")
        self.assertEqual(sp.html_page_status(self.tmp, "dir/index.html")["canonical"], "https://wx409.github.io/dir/")
        self.assertFalse(sp.sitemap_entry_status(self.tmp, "https://wx409.github.io/sitemap.xml")["eligible"])
        self.assertTrue(sp.sitemap_entry_status(self.tmp, "https://wx409.github.io/llms.txt")["eligible"])
        for loc in ("https://wx409.github.io/data/calibers.md", "https://wx409.github.io/data/kb/kb_digest.md"):
            self.assertTrue(sp.sitemap_entry_status(self.tmp, loc)["eligible"], loc)
        for loc in ("http://wx409.github.io/good.html", "https://wx409.github.io/good.html?x=1",
                    "https://wx409.github.io/good.html#frag", "https://wx409.github.io:443/good.html",
                    "https://user@wx409.github.io/good.html", "https://wx409.github.io/feed.xml",
                    "https://wx409.github.io/data/other.md", "https://wx409.github.io/project_b/sitemap_policy.py",
                    "https://wx409.github.io/project_b/inside.html"):
            self.assertFalse(sp.sitemap_entry_status(self.tmp, loc)["eligible"], loc)

    def test_bot_noindex_and_duplicate_same_canonical_rejected(self):
        import sitemap_policy as sp
        w = self._w
        w("projects.html", page(canonical=SITE + "projects.html"))
        for rel, meta in {
            "gb.html": ("googlebot", "noindex"),
            "bb.html": ("BingBot", "noindex, nofollow"),
            "gb2.html": ("Googlebot-News", "none"),
            "gbok.html": ("googlebot", "index, follow"),
        }.items():
            w(rel, page(canonical=SITE + rel, extra_head=f'<meta name="{meta[0]}" content="{meta[1]}">'))
        self.assertIn("noindex", sp.html_page_status(self.tmp, "gb.html")["reason"])
        self.assertIn("noindex", sp.html_page_status(self.tmp, "bb.html")["reason"])
        self.assertIn("noindex", sp.html_page_status(self.tmp, "gb2.html")["reason"])
        self.assertTrue(sp.html_page_status(self.tmp, "gbok.html")["eligible"])
        dup_same = page(canonical=SITE + "dup.html", extra_head=f'<link rel="canonical" href="{SITE}dup.html">')
        w("dup.html", dup_same)
        st = sp.html_page_status(self.tmp, "dup.html")
        self.assertFalse(st["eligible"])
        self.assertIn("重复/多条 canonical", st["reason"])
        w("dupconf.html", page(canonical=SITE + "dupconf.html", extra_head=f'<link rel="canonical" href="{SITE}good.html">'))
        self.assertFalse(sp.html_page_status(self.tmp, "dupconf.html")["eligible"])
        w("dupconf2.html", page(canonical=SITE + "good.html", extra_head=f'<link rel="canonical" href="{SITE}good.html">'))
        st2 = sp.html_page_status(self.tmp, "dupconf2.html")
        self.assertFalse(st2["eligible"])
        self.assertIn("重复/多条 canonical", st2["reason"])
        for bad in ("http://wx409.github.io/canon.html", "https://wx409.github.io/canon.html?x=1",
                    "https://wx409.github.io/canon.html#x", "https://example.com/canon.html", "/canon.html"):
            w("canon.html", page(canonical=bad))
            st3 = sp.html_page_status(self.tmp, "canon.html")
            self.assertFalse(st3["eligible"], (bad, st3))
            self.assertIn("canonical 不在严格站点白名单", st3["reason"])

    def test_clean_sitemap_dedupes_normalized_aliases(self):
        import sitemap_policy as sp
        blocks = [
            (f"{SITE}中文页.html", "2026-12-01"),
            (f"{SITE}%E4%B8%AD%E6%96%87%E9%A1%B5.html", "2026-12-02"),
            (f"{SITE}dir/index.html", "2026-12-03"),
            (f"{SITE}dir/", "2026-12-04"),
            (f"{SITE}good.html", "2026-12-05"),
            (f"{SITE}good.html", "2026-12-06"),
        ]
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
            f'  <url><loc>{u}</loc><lastmod>{lm}</lastmod></url>\n' for u, lm in blocks) + "</urlset>\n"
        out, removed = sp.clean_sitemap_xml(xml, self.tmp)
        ET.fromstring(out)
        self.assertEqual(len(locs_of(out)), 3)
        self.assertEqual(len(removed), 3)
        self.assertTrue(all(r["reason"] == "归一化重复" for r in removed))

    def test_clean_sitemap_removes_only_bad_and_preserves_good_lastmod(self):
        import sitemap_policy as sp
        blocks = []
        for loc, lm in [
            ("https://wx409.github.io/good.html", "2026-12-20"),
            ("https://wx409.github.io/noidx.html", "2026-12-21"),
            ("https://wx409.github.io/refresh.html", "2026-12-21"),
            ("https://wx409.github.io/other.html", "2026-12-21"),
            ("https://wx409.github.io/missingcanon.html", "2026-12-21"),
            ("https://wx409.github.io/external.html", "2026-12-21"),
            ("https://wx409.github.io/notfound.html", "2026-12-21"),
            ("https://wx409.github.io/dir/index.html", "2026-12-22"),
            ("https://wx409.github.io/stories/story-self.html", "2026-12-23"),
            ("https://wx409.github.io/llms.txt", "2026-12-19"),
        ]:
            blocks.append(f"  <url><loc>{loc}</loc><lastmod>{lm}</lastmod></url>\n")
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(blocks) + "</urlset>\n"
        out, removed = sp.clean_sitemap_xml(xml, self.tmp)
        ET.fromstring(out)
        keep = locs_of(out)
        self.assertEqual(set(keep), {
            "https://wx409.github.io/good.html", "https://wx409.github.io/dir/index.html",
            "https://wx409.github.io/stories/story-self.html", "https://wx409.github.io/llms.txt",
        })
        self.assertEqual(len(removed), 6)
        reasons = {r["loc"]: r["reason"] for r in removed}
        self.assertEqual(reasons["https://wx409.github.io/noidx.html"], "noindex")
        self.assertIn("meta refresh", reasons["https://wx409.github.io/refresh.html"])
        self.assertIn("canonical 非自指", reasons["https://wx409.github.io/other.html"])
        self.assertEqual(lm_of(out, "https://wx409.github.io/good.html"), "2026-12-20")
        self.assertEqual(lm_of(out, "https://wx409.github.io/stories/story-self.html"), "2026-12-23")

    def test_repair_story_canonical_self_and_keep_old_root_redirect(self):
        import sitemap_policy as sp
        rel = "stories/story-real.html"
        orig = (self.tmp / rel).read_text("utf-8")
        fixed = sp.repair_archive_canonical(self.tmp, rel, orig)
        self.assertIn('<link rel="canonical" href="https://wx409.github.io/stories/story-real.html">', fixed)
        self.assertNotIn("https://wx409.github.io/story-real.html", fixed)
        self.assertIn('"url":"https://wx409.github.io/stories/story-real.html"', fixed)
        self.assertEqual(sp.repair_archive_canonical(self.tmp, rel, fixed), fixed)  # 幂等
        # 旧根跳转保持原样，且不是可索引自指页
        old = (self.tmp / "story-real.html").read_text("utf-8")
        self.assertIn('http-equiv="refresh"', old)
        self.assertIn("noindex", old)
        self.assertEqual(sp.legacy_redirect_to(self.tmp, "story-real.html"), rel)
        (self.tmp / rel).write_text(fixed, encoding="utf-8")
        st = sp.html_page_status(self.tmp, rel)
        self.assertTrue(st["eligible"])

    def test_indexnow_only_changed_indexable_canonical_html(self):
        import sitemap_policy as sp
        allowed = [SITE, SITE + "good.html", SITE + "dir/", SITE + "data/music-index.html",
                   SITE + "stories/story-self.html", SITE + "stories/story-real.html"]
        changed = [
            "vocal.html", "noidx.html", "refresh.html", "other.html", "external.html",
            "sitemap.xml", "feed.xml", "llms.txt", "data/calibers.md", "project_b/sitemap_policy.py",
            "index.html", "good.html", "dir/index.html", "data/music-index.html",
            "story-real.html", "story-self.html", "stories/story-self.html", "stories/story-real.html",
        ]
        got = sp.indexnow_changed_urls(self.tmp, changed, allowed_urls=allowed)
        self.assertEqual(got, sorted([
            "https://wx409.github.io/", "https://wx409.github.io/good.html",
            "https://wx409.github.io/dir/", "https://wx409.github.io/data/music-index.html",
            "https://wx409.github.io/stories/story-self.html",
        ]))  # story-real 尚未修复前 canonical 非自指→不提交；修复后才提交
        fixed = sp.repair_archive_canonical(self.tmp, "stories/story-real.html",
                                            (self.tmp / "stories/story-real.html").read_text("utf-8"))
        (self.tmp / "stories/story-real.html").write_text(fixed, encoding="utf-8")
        got2 = sp.indexnow_changed_urls(self.tmp, changed, allowed_urls=allowed)
        self.assertIn("https://wx409.github.io/stories/story-real.html", got2)
        self.assertNotIn("https://wx409.github.io/story-real.html", got2)
        self.assertNotIn("https://wx409.github.io/vocal.html", got2)
        self.assertNotIn("https://wx409.github.io/index.html", got2)
        self.assertFalse(any(u.endswith((".xml", ".md", ".txt")) for u in got2))
        # 即使页面本身合格，不在最终 canonical sitemap 白名单也不提交
        self._w("not-in-sitemap.html", page(canonical=SITE + "not-in-sitemap.html"))
        got3 = sp.indexnow_changed_urls(self.tmp, ["not-in-sitemap.html"], allowed_urls=allowed)
        self.assertEqual(got3, [])
        # URL 过滤：http/query/fragment/非白名单文本/内部脚本一律拒绝
        got4 = sp.indexnow_filter_urls(self.tmp, [
            "http://wx409.github.io/good.html", "https://wx409.github.io/good.html?x=1",
            "https://wx409.github.io/good.html#x", "https://wx409.github.io/project_b/sitemap_policy.py",
            "https://wx409.github.io/feed.xml", "https://wx409.github.io/llms.txt",
            "https://wx409.github.io/good.html",
        ], allowed_urls=allowed)
        self.assertEqual(got4, [SITE + "good.html"])


class UpdateSitemapLastmodTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_idx_usl_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        def w(rel, text):
            p = self.tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
        w("good.html", page(canonical=SITE + "good.html"))
        w("future.html", page(canonical=SITE + "future.html"))
        w("newgood.html", page(canonical=SITE + "newgood.html"))
        w("noidx.html", page(canonical=SITE + "noidx.html", robots="noindex"))
        w("refresh.html", page(canonical=SITE + "refresh.html", extra_head='<meta http-equiv="refresh" content="0;url=/good.html">'))
        w("badcanon.html", page(canonical=SITE + "good.html"))
        w("llms.txt", "llms")
        urls = [("good.html", "2026-12-01"), ("future.html", "2026-12-31"),
                ("noidx.html", "2026-12-10"), ("refresh.html", "2026-12-10"),
                ("badcanon.html", "2026-12-10"), ("missing.html", "2026-12-10"),
                ("llms.txt", "2026-12-02")]
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
            f"  <url><loc>{SITE}{f}</loc><lastmod>{lm}</lastmod></url>\n" for f, lm in urls) + "</urlset>\n"
        w("sitemap.xml", xml)
        self.mod = load_mod("usl_test", PB / "update_sitemap_lastmod.py")
        self.orig = (self.mod.ROOT, self.mod.SITEMAP, self.mod.TODAY, self.mod.build_date_map, sys.argv[:])
        self.mod.ROOT, self.mod.SITEMAP, self.mod.TODAY = self.tmp, self.tmp / "sitemap.xml", "2026-12-24"
        self.mod.build_date_map = lambda: ({"good.html": "2026-12-20", "future.html": "2026-12-20",
                                            "newgood.html": "2026-12-22", "llms.txt": "2026-12-23"}, set())
        self.addCleanup(self._restore)

    def _restore(self):
        (self.mod.ROOT, self.mod.SITEMAP, self.mod.TODAY, self.mod.build_date_map, argv) = self.orig
        sys.argv[:] = argv

    def test_prunes_bad_adds_eligible_and_updates_real_lastmod_monotonic(self):
        sys.argv = ["update_sitemap_lastmod.py"]
        self.assertEqual(self.mod.main(), 0)
        out = (self.tmp / "sitemap.xml").read_text("utf-8")
        ET.fromstring(out)
        locs = set(locs_of(out))
        self.assertEqual(locs, {SITE + "good.html", SITE + "future.html", SITE + "newgood.html", SITE + "llms.txt"})
        self.assertEqual(lm_of(out, SITE + "good.html"), "2026-12-20")
        self.assertEqual(lm_of(out, SITE + "future.html"), "2026-12-31")  # 只前进不倒退（真实日期小于旧值时保留）
        self.assertEqual(lm_of(out, SITE + "newgood.html"), "2026-12-22")
        self.assertEqual(lm_of(out, SITE + "llms.txt"), "2026-12-23")
        # 再次 --check 应通过
        sys.argv = ["update_sitemap_lastmod.py", "--check"]
        self.assertEqual(self.mod.main(), 0)

    def test_dirty_page_uses_today_and_check_fails_on_stale(self):
        self.mod.build_date_map = lambda: ({"good.html": "2026-12-20", "future.html": "2026-12-20",
                                            "newgood.html": "2026-12-22", "llms.txt": "2026-12-23"}, {"good.html"})
        sys.argv = ["update_sitemap_lastmod.py", "--check"]
        self.assertEqual(self.mod.main(), 1)  # 仍含 noindex 条目 + lastmod 落后 → check 报错且不写
        before = (self.tmp / "sitemap.xml").read_text("utf-8")
        self.assertIn("noidx.html", before)
        sys.argv = ["update_sitemap_lastmod.py"]
        self.assertEqual(self.mod.main(), 0)
        out = (self.tmp / "sitemap.xml").read_text("utf-8")
        self.assertEqual(lm_of(out, SITE + "good.html"), "2026-12-24")
        self.assertNotIn("noidx.html", out)


class BuildVnextSitemapTests(unittest.TestCase):
    def test_preserves_real_lastmod_filters_bad_and_keeps_9_vnext(self):
        tmp = Path(tempfile.mkdtemp(prefix="wx409_idx_bv_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        def w(rel, text):
            p = tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
        w("good.html", page(canonical=SITE + "good.html"))
        w("noidx.html", page(canonical=SITE + "noidx.html", robots="noindex"))
        w("refresh.html", page(canonical=SITE + "refresh.html", extra_head='<meta http-equiv="refresh" content="0;url=/good.html">'))
        w("badcanon.html", page(canonical=SITE + "good.html"))
        w("legacy-home.html", page(canonical=SITE + "legacy-home.html"))
        w("llms.txt", "llms")
        entries = [("https://wx409.github.io/", "2026-12-18"), (SITE + "vnext/index.html", "2026-12-19"),
                   (SITE + "legacy-home.html", "2026-12-16"), (SITE + "good.html", "2026-12-17"),
                   (SITE + "noidx.html", "2026-12-15"), (SITE + "refresh.html", "2026-12-15"),
                   (SITE + "badcanon.html", "2026-12-15"), (SITE + "llms.txt", "2026-12-14")]
        w("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
            f"  <url><loc>{u}</loc><lastmod>{lm}</lastmod></url>\n" for u, lm in entries) + "</urlset>\n")
        bv = load_mod("bv_test", PB / "build_vnext.py")
        out = bv._updated_sitemap(tmp, {}, "2026-12-23")
        ET.fromstring(out)
        sm = out.decode("utf-8")
        locs = locs_of(sm)
        for name in bv.PAGES:
            self.assertIn(SITE + "vnext/" + name, locs)
        for bad in ("noidx.html", "refresh.html", "badcanon.html"):
            self.assertNotIn(SITE + bad, locs)
        self.assertIn("https://wx409.github.io/", locs)
        self.assertIn(SITE + "good.html", locs)
        self.assertIn(SITE + "llms.txt", locs)
        self.assertEqual(lm_of(sm, "https://wx409.github.io/"), "2026-12-18")
        self.assertEqual(lm_of(sm, SITE + "vnext/index.html"), "2026-12-19")
        self.assertEqual(lm_of(sm, SITE + "legacy-home.html"), "2026-12-16")
        self.assertEqual(lm_of(sm, SITE + "good.html"), "2026-12-17")
        # data_date 只用于缺失 lastmod 的新条目，不覆盖已有真实 lastmod
        self.assertEqual(lm_of(sm, SITE + "vnext/career.html"), date.today().isoformat())


class IndexNowActualTests(unittest.TestCase):
    def test_targets_changed_filter_on_generated_worktree(self):
        import sitemap_policy as sp
        import deploy_all as da
        import indexnow_submit as ins
        targets = da.indexnow_targets()
        self.assertEqual(len(targets), 315)
        self.assertIn("https://wx409.github.io/", targets)
        self.assertNotIn("https://wx409.github.io/index.html", targets)
        self.assertFalse(any(u.endswith((".xml", ".md", ".txt", ".json")) for u in targets))
        for bad in ("vocal.html", "ammo.html", "acoustic-report.html", "insight.html", "share/index.html",
                    "skill.html", "stage.html", "topic-vibrato.html", "versions.html", "voice.html",
                    "story-chenxiang-20261009.html", "story-hui-guangzhou-2026.html"):
            self.assertNotIn(SITE + bad, targets)
        for name in ("index.html", "works.html", "work-g007.html", "career.html", "people.html",
                     "research.html", "search.html", "old-url-map.html", "archive-index.html"):
            self.assertIn(SITE + "vnext/" + name, targets)
        for story in ("stories/story-chenxiang-20261009.html", "stories/story-chenxiang-20261010.html",
                      "stories/story-hui-guangzhou-2026.html"):
            self.assertIn(SITE + story, targets)
        for tid in ("low-voice-and-choice", "poetry-and-voice", "voice-as-instrument"):
            self.assertIn(SITE + "vnext/topics/" + tid + ".html", targets)
        self.assertIn(SITE + "vnext/topics/index.html", targets)
        self.assertEqual(ins.sitemap_urls(), targets)
        changed = ["vocal.html", "ammo.html", "sitemap.xml", "feed.xml", "llms.txt", "data/calibers.md",
                   "index.html", "vnext/index.html", "stories/story-chenxiang-20261009.html",
                   "story-chenxiang-20261009.html", "stories/story-hui-guangzhou-2026.html", "voice.html"]
        expect = sorted(["https://wx409.github.io/", "https://wx409.github.io/vnext/index.html",
                         "https://wx409.github.io/stories/story-chenxiang-20261009.html",
                         "https://wx409.github.io/stories/story-hui-guangzhou-2026.html"])
        self.assertEqual(sp.indexnow_changed_urls(ROOT, changed, allowed_urls=targets), expect)
        self.assertEqual(da.indexnow_changed_targets(changed_files=changed, update_mark=False), expect)
        names = [Path(s[0]).name for s in da.STEPS]
        self.assertGreater(names.index("update_sitemap_lastmod.py"), names.index("build_vnext.py"))
        self.assertFalse(hasattr(da, "INDEXNOW_URLS"))


class ActualWorktreeIndexingTests(unittest.TestCase):
    def test_generated_sitemap_canonicals_and_shows(self):
        import sitemap_policy as sp
        sm = (ROOT / "sitemap.xml").read_text("utf-8")
        root = ET.fromstring(sm)
        rows = [(u.findtext("s:loc", default="", namespaces=NS), u.findtext("s:lastmod", default="", namespaces=NS))
                for u in root.findall("s:url", NS)]
        locs = [l for l, _ in rows]
        self.assertEqual(len(locs), 318)
        self.assertEqual(len(set(locs)), 318)
        self.assertEqual(sum("/vnext/topics/" in x for x in locs), 4)
        self.assertEqual(len([x for x in locs if "/vnext/topics/" not in x]), 314)
        self.assertNotIn(SITE + "vocal.html", locs)
        self.assertNotIn(SITE + "ammo.html", locs)
        for loc in locs:
            st = sp.sitemap_entry_status(ROOT, loc)
            self.assertTrue(st["eligible"], (loc, st))
        for name in ("index.html", "works.html", "work-g007.html", "career.html", "people.html",
                     "research.html", "search.html", "old-url-map.html", "archive-index.html"):
            self.assertIn(SITE + "vnext/" + name, locs)
        self.assertEqual(sum("/live/" in l for l in locs), 66)
        self.assertEqual(sum("/stories/story-" in l for l in locs), 61)
        for story in ("stories/story-chenxiang-20261009.html", "stories/story-chenxiang-20261010.html",
                      "stories/story-hui-guangzhou-2026.html"):
            st = sp.html_page_status(ROOT, story)
            self.assertTrue(st["eligible"], (story, st))
            self.assertEqual(st["canonical"], SITE + story)
            self.assertIn(SITE + story, locs)
        for old in ("story-chenxiang-20261009.html", "story-chenxiang-20261010.html", "story-hui-guangzhou-2026.html"):
            t = (ROOT / old).read_text("utf-8")
            self.assertIn("noindex", t)
            self.assertIn('http-equiv="refresh"', t)
            self.assertEqual(sp.legacy_redirect_to(ROOT, old), "stories/" + old)
            self.assertNotIn(SITE + old, locs)
        # 正确场次（data/calibers 与 vnext manifest/payload 相符）
        man = json.loads((ROOT / "data/vnext_build_manifest.json").read_text("utf-8"))
        self.assertEqual((man["counts"]["shows_all"], man["counts"]["tour"], man["counts"]["signing"], man["counts"]["other"], man["counts"]["cities"]),
                         (66, 59, 5, 2, 22))

    def test_dirty_327_simulation_filters_to_318_and_keeps_9_vnext(self):
        import sitemap_policy as sp
        clean = (ROOT / "sitemap.xml").read_text("utf-8")
        extra = ["vocal.html", "acoustic-report.html", "insight.html", "share/index.html", "skill.html",
                 "stage.html", "topic-vibrato.html", "versions.html", "voice.html"]
        add = "".join(f"  <url><loc>{SITE}{rel}</loc><lastmod>2026-12-24</lastmod></url>\n" for rel in extra)
        dirty = clean.replace("</urlset>", add + "</urlset>")
        ET.fromstring(dirty)
        self.assertEqual(len(locs_of(dirty)), 327)
        out, removed = sp.clean_sitemap_xml(dirty, ROOT)
        ET.fromstring(out)
        locs = locs_of(out)
        self.assertEqual(len(locs), 318)
        self.assertEqual({r["loc"] for r in removed}, {SITE + x for x in extra})
        self.assertTrue(all(r["reason"] == "noindex" for r in removed))
        for name in ("index.html", "works.html", "work-g007.html", "career.html", "people.html",
                     "research.html", "search.html", "old-url-map.html", "archive-index.html"):
            self.assertIn(SITE + "vnext/" + name, locs)
        for bad in extra:
            self.assertNotIn(SITE + bad, locs)

    def test_audit_vnext_public_positive_and_negative(self):
        # 直接用当前已实际生成的 worktree 做正例
        r = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_vnext_public.py")], cwd=str(ROOT),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # 负例：把旧 noindex 页塞回 sitemap / 把故事 canonical 改回旧根 → 审计必须失败
        tmp = Path(tempfile.mkdtemp(prefix="wx409_idx_audit_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for rel in ["index.html", "legacy-home.html", "robots.txt", "llms.txt", "sitemap.xml", "stories.html",
                    "community.html", "data/vnext_build_manifest.json", "data/vnext/music_topics.json"]:
            dst = tmp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(ROOT / rel, dst)
        for rel in ["works.html", "live.html", "history.html", "research.html", "community.html", "songs.html",
                    "songs-shows.html", "live/setlists.html", "live-reviews.html", "stories.html", "qa.html",
                    "press.html", "archive-index.html", "dashboard/index.html", "map/index.html",
                    "data/calibers.md", "data/kb/kb_digest.md"]:
            src = ROOT / rel
            if src.is_file():
                dst = tmp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
        import urllib.parse
        for loc in locs_of((ROOT / "sitemap.xml").read_text("utf-8")):
            rel = urllib.parse.unquote(urllib.parse.urlsplit(loc).path.lstrip("/"))
            if rel == "" or rel.endswith("/"):
                rel += "index.html"
            src = ROOT / rel
            if src.is_file():
                dst = tmp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
        shutil.copytree(ROOT / "vnext", tmp / "vnext", dirs_exist_ok=True)
        shutil.copytree(ROOT / "stories", tmp / "stories", dirs_exist_ok=True)
        for old in ROOT.glob("story-*.html"):
            if "refresh" in old.read_text("utf-8", errors="ignore")[:1500]:
                shutil.copy2(old, tmp / old.name)
        r0 = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_vnext_public.py"), "--root", str(tmp)],
                            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r0.returncode, 0, r0.stdout + r0.stderr)
        sm = tmp / "sitemap.xml"; orig = sm.read_text("utf-8")
        sm.write_text(orig.replace("</urlset>", f"  <url><loc>{SITE}vocal.html</loc><lastmod>2026-12-24</lastmod></url>\n</urlset>"), "utf-8")
        r1 = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_vnext_public.py"), "--root", str(tmp)],
                            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertNotEqual(r1.returncode, 0, r1.stdout)
        self.assertIn("sitemap 收录了不可索引/跳转/非自指 canonical URL", r1.stdout)
        sm.write_text(orig, "utf-8")
        sp = tmp / "stories" / "story-chenxiang-20261009.html"
        st = sp.read_text("utf-8")
        sp.write_text(st.replace(SITE + "stories/story-chenxiang-20261009.html", SITE + "story-chenxiang-20261009.html"), "utf-8")
        r2 = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_vnext_public.py"), "--root", str(tmp)],
                            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertNotEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("非可索引自指 canonical", r2.stdout)
        self.assertIn("sitemap 收录了不可索引", r2.stdout)


class _GitFixtureMixin:
    def _git(self, *args, check=True):
        return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(self.tmp),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)

    def _write(self, rel: str, text: str):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def _make_repo(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_idx_git_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._git("init", "-q")
        self._git("config", "user.name", "test")
        self._git("config", "user.email", "test@example.com")
        self._write(".gitignore", "temp/\nkey.txt\n")
        self._write("key.txt", "test-key")
        self._write("good.html", page("<h1>good v1</h1>", canonical=SITE + "good.html"))
        self._write("中文页.html", page("<h1>cn v1</h1>", canonical=SITE + "%E4%B8%AD%E6%96%87%E9%A1%B5.html"))
        self._write("vocal.html", page("<h1>old vocal</h1>", canonical=SITE + "acoustic-v1.html", robots="noindex,follow",
                                         extra_head='<meta http-equiv="refresh" content="0;url=/acoustic-v1.html">'))
        self._write("legacy-root.html", page(canonical=SITE + "stories/story-new.html", robots="noindex,follow",
                                               extra_head='<meta http-equiv="refresh" content="0;url=/stories/story-new.html">'))
        sm = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
              f'  <url><loc>{SITE}good.html</loc><lastmod>2026-12-20</lastmod></url>\n'
              f'  <url><loc>{SITE}%E4%B8%AD%E6%96%87%E9%A1%B5.html</loc><lastmod>2026-12-20</lastmod></url>\n'
              '</urlset>\n')
        self._write("sitemap.xml", sm)
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "base")
        self.base = self._git("rev-parse", "HEAD").stdout.strip()
        # 第二个提交：真实变更 good + 中文页 + 旧跳转/noindex + sitemap 自身（应过滤掉后者）
        self._write("good.html", page("<h1>good v2</h1>", canonical=SITE + "good.html"))
        self._write("中文页.html", page("<h1>cn v2</h1>", canonical=SITE + "%E4%B8%AD%E6%96%87%E9%A1%B5.html"))
        self._write("vocal.html", page("<h1>old vocal changed</h1>", canonical=SITE + "acoustic-v1.html", robots="noindex,follow",
                                         extra_head='<meta http-equiv="refresh" content="0;url=/acoustic-v1.html">'))
        self._write("legacy-root.html", page("<h1>legacy changed</h1>", canonical=SITE + "stories/story-new.html", robots="noindex,follow",
                                               extra_head='<meta http-equiv="refresh" content="0;url=/stories/story-new.html">'))
        self._write("sitemap.xml", sm + "\n")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "change")
        self.head = self._git("rev-parse", "HEAD").stdout.strip()
        self._git("update-ref", "refs/remotes/origin/main", self.head)
        self.expected = sorted([SITE + "good.html", SITE + "%E4%B8%AD%E6%96%87%E9%A1%B5.html"])


class DeployIndexNowMarkerTests(_GitFixtureMixin, unittest.TestCase):
    def setUp(self):
        self._make_repo()
        import deploy_all as da
        self.da = da
        self.old = (da.ROOT, da.INDEXNOW_MARK, da.INDEXNOW_KEY_FILE)
        da.ROOT = self.tmp
        da.INDEXNOW_MARK = self.tmp / "temp" / "indexnow_last_sha.txt"
        da.INDEXNOW_KEY_FILE = self.tmp / "key.txt"
        self.addCleanup(self._restore)

    def _restore(self):
        self.da.ROOT, self.da.INDEXNOW_MARK, self.da.INDEXNOW_KEY_FILE = self.old

    def _marker(self, val=None):
        if val is None:
            return self.da.INDEXNOW_MARK.read_text("utf-8").strip() if self.da.INDEXNOW_MARK.exists() else None
        self.da.INDEXNOW_MARK.parent.mkdir(parents=True, exist_ok=True)
        self.da.INDEXNOW_MARK.write_text(val, encoding="utf-8")

    def test_post_failure_keeps_marker_and_retry_advances_only_after_200_or_202(self):
        self._marker(self.base)
        # changed_targets 只读，不推进 marker
        self.assertEqual(self.da.indexnow_changed_targets(), self.expected)
        self.assertEqual(self._marker(), self.base)
        calls = []
        def fail_post(urls, key, loc):
            calls.append(list(urls)); return False, "HTTP 500"
        self.assertFalse(self.da.notify_indexnow(post_fn=fail_post))
        self.assertEqual(calls, [self.expected])
        self.assertEqual(self._marker(), self.base)  # 失败保留旧 marker，下次补报
        self.assertFalse(any(p.name.startswith(".indexnow_mark_") for p in (self.tmp / "temp").glob("*")))
        # 重试成功 200 -> 只通知合格 canonical，并原子推进 marker
        calls.clear()
        def ok_post(urls, key, loc):
            calls.append(list(urls)); return True, "HTTP 200"
        self.assertTrue(self.da.notify_indexnow(post_fn=ok_post))
        self.assertEqual(calls, [self.expected])
        self.assertEqual(self._marker(), self.head)
        # 202 也视为接收（回退 marker 后重试验证）
        self._marker(self.base)
        self.assertTrue(self.da.notify_indexnow(post_fn=lambda u, k, l: (True, "HTTP 202")))
        self.assertEqual(self._marker(), self.head)

    def test_first_marker_missing_policy_no_blind_send(self):
        self.assertIsNone(self._marker())
        calls = []
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: calls.append(u) or (True, "HTTP 200")))
        self.assertEqual(calls, [])
        self.assertIsNone(self._marker())
        self.assertEqual(self.da.indexnow_changed_targets(), [])

    def test_no_change_no_post_marker_stable(self):
        self._marker(self.head)
        calls = []
        self.assertTrue(self.da.notify_indexnow(post_fn=lambda u, k, l: calls.append(u) or (True, "HTTP 200")))
        self.assertEqual(calls, [])
        self.assertEqual(self._marker(), self.head)
        self.assertEqual(self.da.indexnow_changed_targets(), [])

    def test_git_diff_failure_keeps_old_marker_no_post_no_fallback(self):
        bad = "0" * 40
        self._marker(bad)
        calls = []
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: calls.append(u) or (True, "HTTP 200")))
        self.assertEqual(calls, [])
        self.assertEqual(self._marker(), bad)
        self.assertEqual(self.da.indexnow_changed_targets(), [])

    def test_unpublished_or_dirty_or_rejected_post_preserves_marker(self):
        self._marker(self.base)
        # 未推送（origin/main 旧）→ 不通知/不推进
        self._git("update-ref", "refs/remotes/origin/main", self.base)
        calls = []
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: calls.append(u) or (True, "HTTP 200")))
        self.assertEqual(calls, [])
        self.assertEqual(self._marker(), self.base)
        self._git("update-ref", "refs/remotes/origin/main", self.head)
        # 已推送但工作区 dirty → 不通知/不推进
        self._write("good.html", page("<h1>dirty unpushed</h1>", canonical=SITE + "good.html"))
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: calls.append(u) or (True, "HTTP 200")))
        self.assertEqual(calls, [])
        self.assertEqual(self._marker(), self.base)
        self._git("checkout", "--", "good.html")
        # POST 403 / 发布校验失败 → 保留旧 marker
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: (False, "HTTP 403")))
        self.assertEqual(self._marker(), self.base)
        self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: (True, "HTTP 200"), published_fn=lambda h: False))
        self.assertEqual(self._marker(), self.base)
        # marker 原子写失败 → 仍保留旧 marker
        orig = self.da._atomic_write_indexnow_mark
        self.da._atomic_write_indexnow_mark = lambda h: (_ for _ in ()).throw(OSError("disk"))
        try:
            self.assertFalse(self.da.notify_indexnow(post_fn=lambda u, k, l: (True, "HTTP 200")))
        finally:
            self.da._atomic_write_indexnow_mark = orig
        self.assertEqual(self._marker(), self.base)

    def test_invalid_or_unqualified_changed_files_produce_no_submission(self):
        self._marker(self.base)
        self.assertEqual(self.da.indexnow_changed_targets(changed_files=["vocal.html", "legacy-root.html", "sitemap.xml"]), [])
        self.assertEqual(self._marker(), self.base)


class StandaloneIndexNowTests(_GitFixtureMixin, unittest.TestCase):
    def setUp(self):
        self._make_repo()
        import indexnow_submit as ins
        self.ins = ins
        self.old = (ins.ROOT, ins.SITEMAP, ins.STATE, ins.KEY_FILE)
        ins.ROOT = self.tmp
        ins.SITEMAP = self.tmp / "sitemap.xml"
        ins.STATE = self.tmp / "temp" / "indexnow_state.json"
        ins.KEY_FILE = self.tmp / "key.txt"
        self.addCleanup(self._restore)
        self.addCleanup(self._restore_argv)
        self.orig_argv = sys.argv[:]

    def _restore(self):
        self.ins.ROOT, self.ins.SITEMAP, self.ins.STATE, self.ins.KEY_FILE = self.old

    def _restore_argv(self):
        sys.argv[:] = self.orig_argv

    def test_standalone_only_published_committed_canonical_and_no_dirty(self):
        self.assertEqual(self.ins.changed_urls(), self.expected)
        self.assertEqual(self.ins.sitemap_urls(), self.expected)
        # dirty 未提交 HTML 不得进入 standalone 目标
        self._write("good.html", page("<h1>dirty v3</h1>", canonical=SITE + "good.html"))
        self.assertEqual(self.ins.changed_urls(), [])
        self.assertFalse(self.ins.working_tree_clean())
        # 即使 --all / 非 dry-run 在 dirty 时也不发送
        calls = []
        self.ins.post_batch = lambda u, k, l, retries=3: calls.append(list(u)) or (True, "HTTP 200")
        sys.argv = ["indexnow_submit.py", "--all"]
        self.assertEqual(self.ins.main(), 0)
        self.assertEqual(calls, [])
        self.assertFalse(self.ins.STATE.exists())
        self._git("checkout", "--", "good.html")
        # 未推送 commit（origin/main 后退）→ changed_urls 为空，不提交
        self._git("update-ref", "refs/remotes/origin/main", self.base)
        self.assertEqual(self.ins.changed_urls(), [])
        self._git("update-ref", "refs/remotes/origin/main", self.head)

    def test_standalone_post_failure_preserves_state_and_retry_succeeds(self):
        calls = []
        self.ins.post_batch = lambda u, k, l, retries=3: calls.append(list(u)) or (False, "HTTP 500")
        sys.argv = ["indexnow_submit.py"]
        self.assertEqual(self.ins.main(), 1)
        self.assertEqual(calls, [self.expected])
        self.assertFalse(self.ins.STATE.exists())  # 失败不写成功状态，下次补报
        # 重试成功 → 只记录合格 canonical 状态；第二次无内容变化跳过
        self.ins.post_batch = lambda u, k, l, retries=3: calls.append(list(u)) or (True, "HTTP 202")
        self.assertEqual(self.ins.main(), 0)
        self.assertEqual(calls[-1], self.expected)
        self.assertTrue(self.ins.STATE.exists())
        st = json.loads(self.ins.STATE.read_text("utf-8"))
        self.assertEqual(set(st), set(self.expected))
        calls.clear()
        self.assertEqual(self.ins.main(), 0)
        self.assertEqual(calls, [])  # 无变化不再提交
        self.assertFalse(any(p.name.startswith(".indexnow_state_") for p in (self.tmp / "temp").glob("*")))
        # --file 非法 URL 全部被拒
        badf = self.tmp / "urls.txt"
        badf.write_text("\n".join(["http://wx409.github.io/good.html", "https://wx409.github.io/good.html?x=1",
                                   "https://wx409.github.io/vocal.html", "https://wx409.github.io/sitemap.xml"]), "utf-8")
        calls.clear()
        sys.argv = ["indexnow_submit.py", "--file", str(badf)]
        self.assertEqual(self.ins.main(), 0)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
