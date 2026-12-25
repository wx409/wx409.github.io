# -*- coding: utf-8 -*-
"""WIP semantics guards: legacy acoustic quarantine writers, boundary language negatives,
safe show-story meta generation, and read-only WIP classification rules."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402
import story_meta  # noqa: E402
from boundary_language import unqualified_capability_hits  # noqa: E402
import audit_wip_semantics as aws  # noqa: E402


def load_module(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sha(p: Path):
    return hashlib.sha256(p.read_text("utf-8").encode("utf-8")).hexdigest()


class BoundaryLanguageTests(unittest.TestCase):
    def test_rank_negation_cannot_cover_confirmed_highest_stable_f5(self):
        forbidden = ["最高稳定音 F5", "最低稳定音 B1"]
        for s in [
            "不主张排名。已确认最高稳定音F5，必须失败",
            "不主张排名。已确认最高稳定音 F5",
            "不主张排名，已确认最高稳定音 F5",
            "不主张排名<span>已确认最高稳定音 F5</span>",
            "不主张排名<br>已确认最高稳定音 F5",
            "不反对最高稳定音 F5",
            "不论怎样，已确认最高稳定音 F5",
            "未确认别的。最高稳定音为 F5",
        ]:
            hits = unqualified_capability_hits(s, forbidden)
            self.assertTrue(hits, f"must reject unqualified ranking negation: {s}")

    def test_only_immediate_legitimate_negation_passes(self):
        forbidden = ["最高稳定音 F5", "最低稳定音 B1"]
        for s in [
            "不列为已确认最高音或最高稳定音",
            "未确认最高稳定音 F5",
            "不确认最高稳定音F5",
            "并非最高稳定音 F5",
            "《带着一颗好心去流浪》约 F5 区 703Hz 仅列短时高音候选，不列最高稳定音（待复核）",
            "不主张排名；也不确认最高稳定音 F5",
        ]:
            hits = unqualified_capability_hits(s, forbidden)
            self.assertEqual(hits, [], f"legitimate boundary negation should pass: {s} -> {hits}")


class LegacyEnforceTests(unittest.TestCase):
    def test_direct_generators_keep_all_legacy_pages_strict_stub(self):
        before = {rel: sha(ROOT / rel) for rel in legacy.PAGES if (ROOT / rel).exists()}
        self.assertEqual(set(before), set(legacy.PAGES))
        self.assertTrue(all((ROOT / rel).read_text("utf-8") == legacy.STUB.format() for rel in before))
        cmds = [
            "project_b/song_growth.py",
            "project_b/song_growth_watcher.py --once",
            "project_b/build_insight_page.py",
            "project_b/build_insight_charts.py",
            "project_b/build_skill_page.py",
            "project_b/build_stage_page.py",
            "project_b/build_versions_page.py",
            "project_b/build_topic_page.py",
            "project_b/build_topic_cards.py",
            "project_b/build_acoustic_report.py",
        ]
        for c in cmds:
            args = [sys.executable, "-X", "utf8", str(ROOT / c.split()[0])] + c.split()[1:]
            r = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            self.assertEqual(r.returncode, 0, (c, r.stdout[-300:], r.stderr[-300:]))
            self.assertIn("隔离", r.stdout + r.stderr, c)
        after = {rel: sha(ROOT / rel) for rel in legacy.PAGES if (ROOT / rel).exists()}
        self.assertEqual(before, after)
        self.assertTrue(all((ROOT / rel).read_text("utf-8") == legacy.STUB.format() for rel in after))

    def test_enforce_restores_old_growth_insight_and_robots_pages_with_backup(self):
        with tempfile.TemporaryDirectory(prefix="legacy_enforce_") as td:
            tmp = Path(td)
            old_growth = '<!DOCTYPE html><html><body><h1>旧成长线</h1><p>最低稳定音 B1 61.5Hz</p></body></html>'
            old_insight = '<html><body>旧洞察旧读数</body></html>'
            robots_bad = legacy.STUB.format().replace('content="noindex,follow"', 'content="index, follow"')
            (tmp / "growth.html").write_text(old_growth, encoding="utf-8")
            (tmp / "insight.html").write_text(old_insight, encoding="utf-8")
            for rel in ("stage.html", "skill.html", "acoustic-report.html", "topic-vibrato.html", "versions.html"):
                (tmp / rel).write_text(robots_bad, encoding="utf-8")
            (tmp / "keep-data.json").write_text('{"raw":"kept"}', encoding="utf-8")
            changed = legacy.enforce(tmp)
            self.assertEqual(set(changed), {"growth.html", "insight.html", "stage.html", "skill.html",
                                            "acoustic-report.html", "topic-vibrato.html", "versions.html"})
            for rel in changed:
                self.assertEqual((tmp / rel).read_text("utf-8"), legacy.STUB.format())
                self.assertTrue((tmp / "temp" / "acoustic_legacy_pages_20261220" / rel).exists())
            self.assertEqual((tmp / "temp" / "acoustic_legacy_pages_20261220" / "growth.html").read_text("utf-8"), old_growth)
            self.assertEqual((tmp / "keep-data.json").read_text("utf-8"), '{"raw":"kept"}')
            self.assertEqual(legacy.enforce(tmp), [])  # idempotent

    def test_growth_and_watcher_real_entry_restore_stub_without_touching_data(self):
        sg = load_module("song_growth_guard_test", "project_b/song_growth.py")
        watcher = load_module("song_growth_watcher_guard_test", "project_b/song_growth_watcher.py")
        with tempfile.TemporaryDirectory(prefix="growth_guard_") as td:
            tmp = Path(td)
            (tmp / "growth.html").write_text("<html><body>旧成长线旧读数</body></html>", encoding="utf-8")
            (tmp / "data").mkdir()
            (tmp / "data/song_growth.json").write_text('{"keep":true}', encoding="utf-8")
            with mock.patch.object(sg, "ROOT", tmp), mock.patch.object(sg, "HTML", tmp / "growth.html"), \
                 mock.patch.object(sg, "DATA", tmp / "data"):
                with mock.patch.object(sys, "argv", ["song_growth.py"]):
                    self.assertEqual(sg.main(), 0)
                self.assertEqual((tmp / "growth.html").read_text("utf-8"), legacy.STUB.format())
                self.assertEqual((tmp / "data/song_growth.json").read_text("utf-8"), '{"keep":true}')
            # watcher early guard must not call old generator subprocess nor touch legacy page
            (tmp / "growth.html").write_text(legacy.STUB.format(), encoding="utf-8")
            with mock.patch.object(watcher, "ROOT", tmp), mock.patch.object(watcher, "TEMP", tmp / "temp"), \
                 mock.patch.object(watcher, "LOG", tmp / "temp/watch.log"), \
                 mock.patch.object(watcher, "LOCK", tmp / "temp/watch.lock"), \
                 mock.patch.object(watcher.subprocess, "run", side_effect=AssertionError("old generator called")):
                with mock.patch.object(sys, "argv", ["song_growth_watcher.py", "--once"]):
                    self.assertEqual(watcher.main(), 0)
            self.assertEqual((tmp / "growth.html").read_text("utf-8"), legacy.STUB.format())

    def test_dashboard_freshness_marks_insight_retired_and_skips_rebuild(self):
        df = load_module("dashboard_freshness_guard_test", "project_b/dashboard_freshness.py")
        with tempfile.TemporaryDirectory(prefix="freshness_guard_") as td:
            tmp = Path(td)
            (tmp / "insight.html").write_text(legacy.STUB.format(), encoding="utf-8")
            (tmp / "data/share").mkdir(parents=True)
            with mock.patch.object(df, "ROOT", tmp), \
                 mock.patch.object(df, "WATCHES", {"insight": {"label": "洞察页", "page": tmp / "insight.html",
                     "inputs": [tmp / "data/share/x.json"], "mode": "input_newer", "why": "x", "fix": "x"}}):
                info = df.survey("insight")
                self.assertTrue(info["quarantined"])
                self.assertFalse(info["stale"])
                with mock.patch.object(df.subprocess, "run", side_effect=AssertionError("old chain called")):
                    rb = df.rebuild_insight()
                self.assertTrue(rb["ok"])
                self.assertEqual(rb["skipped"], "legacy_quarantined")


class StoryMetaTests(unittest.TestCase):
    def test_all_current_stories_have_safe_verifiable_meta_without_old_readings(self):
        stories = sorted((ROOT / "stories").glob("story-*.html"))
        self.assertGreaterEqual(len(stories), 60)
        for p in stories:
            t = p.read_text("utf-8")
            m = re.search(r'<meta name="description" content="([^"]*)"', t, re.I)
            self.assertIsNotNone(m, p.name)
            desc = m.group(1)
            self.assertEqual(story_meta.validate_description(desc), [], (p.name, desc))
            self.assertIn("歌单", desc)
            self.assertTrue(any(k in desc for k in ("观众文本反馈", "公开视频", "官方/媒体记录", "观众反馈", "演出")), (p.name, desc))

    def test_safe_description_contains_verifiable_fields_and_never_old_readings(self):
        d = story_meta.safe_description("一巡·北京 2019-08-16", "北京世纪剧院", "2019-08-16", 27, 1, 1, 4)
        self.assertIn("本场登记歌单 27 首", d)
        self.assertIn("可核观众文本反馈 1 条", d)
        self.assertIn("公开视频 1 条", d)
        self.assertIn("官方/媒体记录 4 条", d)
        self.assertFalse(story_meta.has_old_reading(d))
        self.assertEqual(story_meta.validate_description(d), [])
        for bad in [
            "一巡·北京 2019-08-16：这一场登记曲目 27 首，城市 北京。现场层里能对上读数的素材 0 条。",
            "已确认最高稳定音 F5",
            "最低稳定音 D#2 77.6Hz",
        ]:
            self.assertTrue(story_meta.has_old_reading(bad))
            self.assertTrue(story_meta.validate_description(bad))

    def test_fill_meta_h1_replaces_old_story_meta_and_leaves_legacy_and_existing_pages(self):
        fm = load_module("fill_meta_h1_guard_test", "project_b/fill_meta_h1.py")
        with tempfile.TemporaryDirectory(prefix="fill_meta_guard_") as td:
            tmp = Path(td)
            (tmp / "stories").mkdir()
            story = (ROOT / "stories/story-beijing-20190816.html").read_text("utf-8")
            # old-WIP style meta
            story_old = story.replace("<meta charset=\"utf-8\">",
                "<meta charset=\"utf-8\">\n<meta name=\"description\" content=\"一巡·北京 2019-08-16：这一场登记曲目 27 首，城市 北京。现场层里能对上读数的素材 0 条。\">", 1)
            (tmp / "stories/story-beijing-20190816.html").write_text(story_old, encoding="utf-8")
            voice_bad = legacy.STUB.format().replace('content="noindex,follow"', 'content="index, follow"')
            (tmp / "voice.html").write_text(voice_bad, encoding="utf-8")
            (tmp / "existing.html").write_text('<html><head><meta name="description" content="短描述但已人工核定"></head><body>x</body></html>', encoding="utf-8")
            with mock.patch.object(fm, "ROOT", tmp):
                self.assertEqual(fm.main(), 0)
            out = (tmp / "stories/story-beijing-20190816.html").read_text("utf-8")
            desc = re.search(r'<meta name="description" content="([^"]*)"', out).group(1)
            self.assertIn("本场登记歌单 27 首", desc)
            self.assertIn("可核观众文本反馈 1 条", desc)
            self.assertFalse(story_meta.has_old_reading(desc))
            # legacy quarantine page must be skipped by fill_meta_h1 (not repaired there; enforced by legacy guard elsewhere)
            self.assertEqual((tmp / "voice.html").read_text("utf-8"), voice_bad)
            # existing short non-story description not overwritten by noisy body extraction
            self.assertIn("短描述但已人工核定", (tmp / "existing.html").read_text("utf-8"))

    def test_stories_index_template_uses_public_materials_not_old_readings(self):
        src = (PB / "build_stories_index.py").read_text("utf-8")
        self.assertNotIn("可对上读数的现场素材数", src)
        self.assertNotIn("“能对上读数”", src)
        self.assertIn("可核观众文本反馈", src)
        self.assertIn("公开视频", src)
        self.assertIn("不等于独立声学测量", src)


class WipAuditRulesTests(unittest.TestCase):
    def test_classify_legacy_robots_old_content_story_and_unknown(self):
        stub = legacy.STUB.format()
        robots_bad = stub.replace('content="noindex,follow"', 'content="index, follow"')
        c = aws.classify("stage.html", stub.encode(), robots_bad.encode(), "b", "w", None)
        self.assertEqual(c["category"], "legacy_robots_reindex_only")
        self.assertEqual({k: v for k, v in aws.classify("growth.html", stub.encode(), "<html><p>最低稳定音 B1</p></html>".encode("utf-8"), "b", "w", None).items() if k == "category"}["category"], "legacy_regenerated_old_content")
        base_no_meta = '<!DOCTYPE html><html><head>\n<meta name="viewport" content="width=device-width">\n<title>一巡·北京 2019-08-16｜三幕故事</title>\n</head><body><h1>一巡·北京 2019-08-16</h1></body></html>'
        old_line = '<meta name="description" content="一巡·北京 2019-08-16：这一场登记曲目 27 首，城市 北京。现场层里能对上读数的素材 0 条。">'
        oldmeta = base_no_meta.replace('</head>', old_line + '\n</head>', 1)
        c = aws.classify("stories/story-beijing-20190816.html", base_no_meta.encode(), oldmeta.encode(), "b", "w", None)
        self.assertEqual(c["category"], "stories_old_reading_meta_only")
        c = aws.classify("unknown-other.html", b"<html></html>", b"<html>x</html>", "b", "w", None)
        self.assertEqual(c["category"], "unclassified_pending")

    def test_boundary_flag_in_audit_script(self):
        rep = Path(r"D:\wx409_DSH_wip_20261225_artifacts")
        # The script's own boundary check must reject ranking-negation + confirmed F5 and allow legit negation.
        self.assertTrue(unqualified_capability_hits("不主张排名。已确认最高稳定音 F5", ["最高稳定音 F5"]))
        self.assertFalse(unqualified_capability_hits("不列为已确认最高音或最高稳定音", ["最高稳定音 F5"]))


if __name__ == "__main__":
    unittest.main()
