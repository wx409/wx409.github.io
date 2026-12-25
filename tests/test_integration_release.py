# -*- coding: utf-8 -*-
"""Integration release regressions: current listening facts (10 L1 / 0 independent reviews), navigation,
constraints, QA elevator boundary, historical p-value boundary and actual generated products."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import audit_phase3  # noqa: E402
import phase3_cleanup  # noqa: E402
import sitemap_policy  # noqa: E402
from unittest.mock import patch  # noqa: E402


def run_script(name: str, *args: str):
    return subprocess.run([sys.executable, "-X", "utf8", str(PB / name), *args], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


class ListeningFactsTests(unittest.TestCase):
    def test_current_ten_l1_zero_independent_reviews_in_data_and_pages(self):
        d = json.loads((ROOT / "data/listen_public.json").read_text("utf-8"))
        st = d["stats"]
        self.assertEqual(st["planned_total"], 100)
        self.assertEqual(st["published_editorial_guides"], 10)
        self.assertEqual(st["independent_reviews"], 0)
        items = d["items"]
        self.assertEqual([x["id"] for x in items], [f"G{i:03d}" for i in range(1, 11)])
        self.assertTrue(all(x["level"] == "L1" for x in items))
        for gid in [f"G{i:03d}" for i in range(4, 11)]:
            it = next(x for x in items if x["id"] == gid)
            self.assertEqual(it["source_scope"], "metadata_only")
            self.assertFalse(it["fulltext_verified"])
            self.assertFalse(it["excerpt_verified"])
        for rel in ("legacy-home.html", "listen.html", "listen-gesong.html"):
            t = (ROOT / rel).read_text("utf-8")
            self.assertIn("已发布 10 条编辑线索", t, rel)
            self.assertIn("独立复听 0 条", t, rel)
            self.assertNotIn("三条编辑听赏线索", t, rel)
            self.assertNotIn("已发布 3 条听赏线索", t, rel)
            self.assertNotIn("（3 条线索）", t, rel)
        legacy = (ROOT / "legacy-home.html").read_text("utf-8")
        for gid in ("listen-g004.html", "listen-g010.html"):
            self.assertIn(gid, legacy)
        sec = phase3_cleanup._listen_section()
        self.assertIn("已发布 10 条编辑线索", sec)
        self.assertIn("独立复听 0 条", sec)
        self.assertIn("listen-g010.html", sec)
        self.assertNotIn("三条编辑听赏线索", sec)
        self.assertEqual(audit_phase3.validate(ROOT), [])

    def _fixture(self, tmp: Path):
        files = ["index.html", "works.html", "why.html", "llms.txt", "listen.html", "listen-gesong.html",
                 "listen-come-to-me.html", "listen-shi-ni.html", "legacy-home.html", "data/listen_public.json"]
        for rel in files:
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dst)

    def _expect_bad(self, mutate, needle: str):
        with tempfile.TemporaryDirectory(prefix="phase3_negative_") as td:
            tmp = Path(td)
            self._fixture(tmp)
            self.assertEqual(audit_phase3.validate(tmp), [])
            mutate(tmp)
            bad = audit_phase3.validate(tmp)
            self.assertTrue(bad, "mutant was not caught")
            self.assertTrue(any(needle in x for x in bad), (needle, bad[:4]))

    def test_phase3_negative_mutants_reject_old_three_clues_and_nonzero_reviews(self):
        def set_stat(key, val):
            def f(tmp):
                p = tmp / "data/listen_public.json"
                d = json.loads(p.read_text("utf-8")); d["stats"][key] = val
                p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            return f
        self._expect_bad(set_stat("published_editorial_guides", 3), "现行应为10条编辑线索")
        self._expect_bad(set_stat("independent_reviews", 1), "独立复听必须为0")
        def level_l2(tmp):
            p = tmp / "data/listen_public.json"; d = json.loads(p.read_text("utf-8"))
            d["items"][6]["level"] = "L2"; p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        self._expect_bad(level_l2, "全部听赏线索必须为 L1")
        def fulltext(tmp):
            p = tmp / "data/listen_public.json"; d = json.loads(p.read_text("utf-8"))
            d["items"][3]["fulltext_verified"] = True; p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        self._expect_bad(fulltext, "元数据线索越权标注")
        def stale_legacy(tmp):
            p = tmp / "legacy-home.html"; t = p.read_text("utf-8")
            t = t.replace("10 条编辑听赏线索已上线", "三条编辑听赏线索已上线：听变化《歌颂》、听字《是你》、听轻重《Come to Me》")
            p.write_text(t, encoding="utf-8")
        self._expect_bad(stale_legacy, "旧三条听赏线索文案回流")
        def missing_g010(tmp):
            p = tmp / "legacy-home.html"; p.write_text(p.read_text("utf-8").replace("listen-g010.html", "listen-g010-removed.html"), encoding="utf-8")
        self._expect_bad(missing_g010, "legacy-home.html")
        def remove_phrase(tmp):
            p = tmp / "listen.html"; p.write_text(p.read_text("utf-8").replace("已发布 10 条编辑线索", "已发布旧线索"), encoding="utf-8")
        self._expect_bad(remove_phrase, "listen.html")
        def index_no_zero(tmp):
            p = tmp / "index.html"; p.write_text(p.read_text("utf-8").replace("独立复听 0", "独立复听已完成"), encoding="utf-8")
        self._expect_bad(index_no_zero, "index.html")
        def old_banned(tmp):
            p = tmp / "works.html"; p.write_text(p.read_text("utf-8").replace("</body>", "<p>现场复现</p></body>"), encoding="utf-8")
        self._expect_bad(old_banned, "旧分类")
        def bad_why(tmp):
            p = tmp / "why.html"; p.write_text(p.read_text("utf-8").replace("</body>", "<p>全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场</b></p></body>"), encoding="utf-8")
        self._expect_bad(bad_why, "66场口径缺其他2场")

    def test_cleanup_section_derives_counts_dynamically(self):
        with tempfile.TemporaryDirectory(prefix="listen_section_") as td:
            tmp = Path(td); (tmp / "data").mkdir()
            d = json.loads((ROOT / "data/listen_public.json").read_text("utf-8"))
            d["stats"]["published_editorial_guides"] = 12
            d["stats"]["independent_reviews"] = 0
            (tmp / "data/listen_public.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            with patch.object(phase3_cleanup, "ROOT", tmp):
                sec = phase3_cleanup._listen_section()
                self.assertIn("已发布 12 条编辑线索", sec)
                self.assertIn("独立复听 0 条", sec)
                self.assertNotIn("已发布 3 条", sec)


class ProductBoundaryTests(unittest.TestCase):
    def test_constraints_factcards_elevator_and_p_value_boundaries(self):
        live = (ROOT / "live/setlists.html").read_text("utf-8")
        m = re.search(r'data-constraint-ids="([^"]*)"', live)
        self.assertIsNotNone(m)
        ids = m.group(1).split(",")
        self.assertIn("CONSTRAINT-LIVE-COUNT-001", ids)
        self.assertIn("CONSTRAINT-SETLIST-REPEAT-001", ids)
        # Negative invariant helper: removing one of the two current constraints must be detected.
        def both_constraints(t):
            mm = re.search(r'data-constraint-ids="([^"]*)"', t)
            return bool(mm) and {"CONSTRAINT-LIVE-COUNT-001", "CONSTRAINT-SETLIST-REPEAT-001"} <= set(mm.group(1).split(","))
        self.assertTrue(both_constraints(live))
        self.assertFalse(both_constraints(live.replace("CONSTRAINT-SETLIST-REPEAT-001", "")))
        self.assertIn("<!-- FACT-CARD:START -->", live)
        self.assertIn("<!-- CLAIM-CONSTRAINTS:START -->", live)
        self.assertIn("<!-- NAV_START -->", live)
        self.assertIn("BreadcrumbList", live)
        for rel in ("data/music-index.html", "moments.html", "works.html"):
            t = (ROOT / rel).read_text("utf-8")
            self.assertIn("<!-- NAV_START -->", t, rel)
            self.assertIn("<!-- FOOTER_NAV_START -->", t, rel)
        songs = (ROOT / "songs.html").read_text("utf-8")
        self.assertIn('"BreadcrumbList"', songs)
        qa = (ROOT / "qa.html").read_text("utf-8")
        self.assertIn("ELEVATOR-DEF:START", qa)
        self.assertIn("五巡已收官 · 六巡进行中", qa)
        self.assertIn("61.5–61.9Hz", qa)
        self.assertNotIn("最低稳定音达 B1", qa)
        # Current approved timeline count: meta/OG and Fact Card must both match data/timeline.json (60), not stale 59.
        timeline_n = len(json.loads((ROOT / "data/timeline.json").read_text("utf-8")))
        self.assertEqual(timeline_n, 60)
        hist = (ROOT / "history.html").read_text("utf-8")
        self.assertEqual(hist.count(f"王晰生涯时间轴（{timeline_n} 条已核验节点）"), 2)
        self.assertIn(f'<td class="fc-value">{timeline_n} 条</td>', hist)
        self.assertNotIn("王晰生涯时间轴（59 条已核验节点）", hist)

        # Historical p values only at historical boundary; never in current-entry pages or llms.
        for rel in ("index.html", "vnext/index.html", "llms.txt"):
            t = (ROOT / rel).read_text("utf-8")
            self.assertNotIn("0.8461", t, rel)
            self.assertNotIn("0.8898", t, rel)
            self.assertIn("why.html", t, rel)
        why = (ROOT / "why.html").read_text("utf-8")
        sec = why[why.index('id="historical-statistics"'):]
        self.assertIn("p_all=0.8461", sec)
        self.assertIn("p_solo=0.8898", sec)
        self.assertIn("不是现行声学能力依据", sec)
        self.assertNotIn("已确认最高稳定音 F5", why)

    def test_actual_generated_products_and_current_audits(self):
        man = json.loads((ROOT / "data/vnext_build_manifest.json").read_text("utf-8"))
        self.assertEqual(man["counts"]["shows_all"], 66)
        self.assertEqual(man["counts"]["tour"], 59)
        self.assertEqual(man["counts"]["signing"], 5)
        self.assertEqual(man["counts"]["other"], 2)
        self.assertEqual(man["counts"]["cities"], 22)
        self.assertEqual(man["status"], "五巡已收官 · 六巡进行中")
        self.assertEqual(len(man["files"]), 23)
        self.assertEqual(man["topics"]["stats"], {"topics": 3, "paragraphs": 25, "sources": 24, "program_cases": 3})
        self.assertIn("vnext/topics/voice-as-instrument.html", {f["path"] for f in man["files"]})
        self.assertIn("vnext/data/topics_search.js", {f["path"] for f in man["files"]})
        sm = (ROOT / "sitemap.xml").read_text("utf-8")
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sm)
        self.assertEqual(len(locs), 318)
        self.assertEqual(len(set(locs)), 318)
        for loc in locs:
            self.assertTrue(sitemap_policy.sitemap_entry_status(ROOT, loc)["eligible"], loc)
        self.assertEqual(len([x for x in locs if "/vnext/topics/" not in x]), 314)
        self.assertIn("https://wx409.github.io/vnext/topics/voice-as-instrument.html", locs)
        for old in ("vocal.html", "ammo.html", "voice.html", "stage.html", "skill.html"):
            self.assertNotIn(f"https://wx409.github.io/{old}", locs)
        for story in ("story-chenxiang-20261009.html", "story-chenxiang-20261010.html", "story-hui-guangzhou-2026.html"):
            self.assertTrue(sitemap_policy.html_page_status(ROOT, "stories/" + story)["eligible"])
            self.assertIn(f"https://wx409.github.io/stories/{story}", locs)
            root_old = (ROOT / story).read_text("utf-8")
            self.assertIn("noindex", root_old)
            self.assertIn('http-equiv="refresh"', root_old)
            self.assertNotIn(f"https://wx409.github.io/{story}", locs)
        self.assertEqual(sum("/live/" in x for x in locs), 66)
        self.assertEqual(sum("/stories/story-" in x for x in locs), 61)

        checks = [
            ("audit_vnext_public.py", []), ("audit_nav.py", []), ("audit_jsonld.py", []),
            ("audit_fact_cards.py", []), ("audit_phase3.py", []), ("audit_claim_constraints.py", ["--check-only"]),
            ("audit_statistical_claims.py", []), ("audit_consistency.py", []), ("audit_injections.py", []),
            ("audit_caliber.py", []), ("audit_pipeline.py", []),
        ]
        for name, args in checks:
            with self.subTest(audit=name):
                r = run_script(name, *args)
                self.assertEqual(r.returncode, 0, r.stdout[-1200:] + r.stderr[-500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
