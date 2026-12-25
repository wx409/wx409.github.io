# -*- coding: utf-8 -*-
"""Public music topics: data projection, positive/negative validation, static rendering and generated-site audits."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import vnext_topics as vt
import sitemap_policy as sp

SITE = "https://wx409.github.io/"


class TopicValidationTests(unittest.TestCase):
    def setUp(self):
        self.data, self.stats = vt.load_public_topics(ROOT / vt.PUBLIC_TOPICS_REL)

    def _mut(self, fn):
        d = copy.deepcopy(self.data)
        fn(d)
        return d

    def _reject(self, fn, needle=""):
        d = self._mut(fn)
        with self.assertRaises(vt.TopicDataError) as cm:
            vt.validate_public_topics(d)
        msg = str(cm.exception)
        self.assertTrue(len(msg) > 0)
        if needle:
            self.assertIn(needle, msg)
        return msg

    def test_public_projection_sanitized_and_counts(self):
        self.assertEqual(self.stats, {"topics": 3, "paragraphs": 25, "sources": 24, "program_cases": 3})
        raw = (ROOT / vt.PUBLIC_TOPICS_REL).read_text("utf-8")
        for forbidden in vt.RESTRICTED_TERMS:
            self.assertNotIn(forbidden, raw, forbidden)
        for forbidden in ("review" + "_rules", "access\"", "private", "cred" + "its"):
            self.assertNotIn(forbidden, raw, forbidden)
        self.assertEqual([t["id"] for t in self.data["topics"]], ["low-voice-and-choice", "poetry-and-voice", "voice-as-instrument"])
        self.assertEqual(len(self.data["sources"]), 24)
        self.assertEqual(len({s["id"] for s in self.data["sources"]}), 24)
        raw_codes = {"read_text", "search_excerpt", "search_excerpt_direct_unavailable", "search_excerpt_direct_episode_unverified"}
        for s in self.data["sources"]:
            self.assertEqual(set(s), vt.SOURCE_KEYS)
            self.assertNotIn(s["access_label"], raw_codes)
            self.assertIn(s["access_label"], vt.ACCESS_LABELS)
            self.assertTrue(s["url"].startswith("https://"))
            self.assertTrue(s["type_label"])
            self.assertTrue(s["supports"])
        dand = next(s for s in self.data["sources"] if s["id"] == "DANDIAO-2025")
        self.assertEqual(dand["type"], "producer_shownotes")
        self.assertIn("非逐字稿", dand["type_label"])
        cctv_full = next(s for s in self.data["sources"] if s["id"] == "CCTV-2021-FULL")
        self.assertEqual(cctv_full["date"], "2021-10-15")
        self.assertIn("页面更新时间不是播出日期", cctv_full["supports"])
        for t in self.data["topics"]:
            self.assertTrue(t["limitations"])
            self.assertIn(len(t["related"]), (1, 2))
            self.assertEqual(len(set(t["source_ids"])), len(t["source_ids"]))
            for sec in t["sections"]:
                for p in sec["paragraphs"]:
                    self.assertEqual(set(p), vt.PARA_KEYS)
                    self.assertEqual(p["kind_label"], vt.KIND_LABELS[p["kind"]])
                    self.assertTrue(p["source_ids"])
                    self.assertEqual(len(set(p["source_ids"])), len(p["source_ids"]))
        # New approved third article: exact per-topic paragraph/source contract and access label.
        third = self.data["topics"][2]
        self.assertEqual(third["id"], "voice-as-instrument")
        self.assertEqual(third["title"], "当人声成为编曲的一部分")
        self.assertEqual(sum(len(s["paragraphs"]) for s in third["sections"]), 9)
        self.assertEqual(third["source_ids"], list(vt.APPROVED_TOPIC_CONTRACTS["voice-as-instrument"]["source_ids"]))
        making = next(s for s in self.data["sources"] if s["id"] == "X-MAKING-2023")
        self.assertEqual(making["type"], "artist_interview")
        self.assertEqual(making["access_label"], "已核对视频字幕片段（非全程逐字稿）")
        self.assertNotIn("逐字稿", making["type_label"])

    def test_validation_rejects_forbidden_terms_and_private_content(self):
        for term in vt.RESTRICTED_TERMS:
            with self.subTest(term=term):
                def mut(d, term=term):
                    d["topics"][0]["sections"][0]["paragraphs"][0]["text"] += " " + term
                with self.assertRaises(vt.TopicDataError):
                    vt.validate_public_topics(self._mut(mut))
        self._reject(lambda d: d["topics"][0].update(lead="资料 " + "E:" + chr(92) + "private" + chr(92) + "secret.xlsx"), "禁止")
        self._reject(lambda d: d["topics"][0].update(lead="见 " + "D:" + chr(92) + "wx409.github.io" + chr(92) + "private"), "禁止")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(text="<img src=x>"), "禁止")
        self._reject(lambda d: d["topics"][0].update(lead="作废 {{DATA_UPDATED}}"), "占位")
        low = lambda d: next(t for t in d["topics"] if t["id"] == "low-voice-and-choice")
        shown = lambda d: next(p for s in low(d)["sections"] for p in s["paragraphs"] if "DANDIAO-2025" in p["source_ids"])
        self._reject(lambda d: shown(d).update(text="他亲口说这些话。"), "节目单")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(kind="opinion"), "kind 非法")

    def test_validation_rejects_private_fields_and_bad_sources(self):
        self._reject(lambda d: d.update({"case" + "_records": []}), "顶层字段")
        self._reject(lambda d: d.update({"geo" + "_questions": ["王晰是谁？"]}), "顶层字段")
        self._reject(lambda d: d["sources"][0].update({"qq" + "_mid": "001fake"}), "字段不在公开白名单")
        self._reject(lambda d: d["sources"][0].update({"cred" + "its": {"x": "y"}}), "字段不在公开白名单")
        self._reject(lambda d: d["sources"][0].update(access="read_text"), "字段不在公开白名单")
        self._reject(lambda d: d["sources"][0].update(access_label="read_text"), "access_label")
        self._reject(lambda d: d["sources"][0].update(url="http://example.com/a"), "https")
        self._reject(lambda d: d["sources"][0].update(type_label="错误类型"), "类型标签")
        self._reject(lambda d: d["sources"].append(copy.deepcopy(d["sources"][0])), "重复")
        self._reject(lambda d: d["sources"].pop(), "24")
        self._reject(lambda d: d["sources"][0].update(supports=""), "为空")
        dand = lambda d: next(s for s in d["sources"] if s["id"] == "DANDIAO-2025")
        self._reject(lambda d: dand(d).update(type_label="节目方节目单"), "非逐字稿")

    def test_validation_rejects_missing_sources_and_duplicate_refs(self):
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(source_ids=["NO-SUCH"]), "未知来源")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(source_ids=[]), "缺少/重复")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(source_ids=[d["sources"][0]["id"]] * 2), "缺少/重复")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0]["source_ids"].append("QGS-0419"), "缺少/重复")
        self._reject(lambda d: d["topics"][0]["source_ids"].pop(), "source_ids 与正文引用集合不一致")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(source_ids=["CCTV-2023"]), "不在该专题")
        self._reject(lambda d: d["topics"][1].update(id="low-voice-and-choice"), "重复")
        self._reject(lambda d: d["topics"][0].update(related=["low-voice-and-choice"]), "related 非法")
        self._reject(lambda d: d["topics"][0].update(related=["no-such"]), "related 非法")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"][0].update(source_ids=["QGS-0419", "NO"]), "")
        self._reject(lambda d: d["topics"][0]["sections"].pop(), "9")
        self._reject(lambda d: d["topics"][0]["sections"][0]["paragraphs"].pop(), "9")

    def test_validation_enforces_versioned_approved_contracts_and_new_access_label_scope(self):
        self.assertEqual(vt.approved_stats(), {"topics": 3, "paragraphs": 25, "sources": 24, "program_cases": 3})
        self._reject(lambda d: d["topics"].pop(), "已批准专题必须为 3")
        self._reject(lambda d: d["topics"].append(copy.deepcopy(d["topics"][2])), "已批准专题必须为 3")
        self._reject(lambda d: d["topics"][2].update(id="fourth-topic"), "不在已批准白名单")
        self._reject(lambda d: d["topics"][2]["sections"][0]["paragraphs"].pop(), "已批准契约 9")
        self._reject(lambda d: d["topics"][2].update(source_ids=d["topics"][2]["source_ids"][:-1]), "已批准来源契约")
        self._reject(lambda d: d["topics"][2]["source_ids"].reverse(), "已批准来源契约")
        # new access_label only for artist_interview, never arbitrary source/type/field relaxation
        def non_interview_new_label(d):
            s = next(x for x in d["sources"] if x["id"] == "CFLAC-20130605")
            s["access_label"] = "已核对视频字幕片段（非全程逐字稿）"
        self._reject(non_interview_new_label, "artist_interview")
        self._reject(lambda d: next(x for x in d["sources"] if x["id"] == "X-MAKING-2023").update(access_label="已核对视频字幕"), "access_label")
        self._reject(lambda d: next(x for x in d["sources"] if x["id"] == "X-MAKING-2023").update({"asr" + "_raw": "x"}), "字段不在公开白名单")
        def add_extra_source(d):
            s = dict(next(x for x in d["sources"] if x["id"] == "X-MAKING-2023"))
            s["id"] = "X-EXTRA"
            d["sources"].append(s)
        self._reject(add_extra_source, "24")
        # old two article/source content remains the same approved objects
        self.assertEqual(self.data["topics"][0]["source_ids"], list(vt.APPROVED_TOPIC_CONTRACTS["low-voice-and-choice"]["source_ids"]))
        self.assertEqual(self.data["topics"][1]["source_ids"], list(vt.APPROVED_TOPIC_CONTRACTS["poetry-and-voice"]["source_ids"]))
        self.assertEqual(vt.TOPIC_CHECKED_AT, {"low-voice-and-choice": "2026-12-24", "poetry-and-voice": "2026-12-24", "voice-as-instrument": "2026-12-25"})

    def test_validation_rejects_wrong_program_dates_and_shownotes_quote(self):
        def src(d, sid):
            return next(s for s in d["sources"] if s["id"] == sid)
        self._reject(lambda d: src(d, "CCTV-2021").update(date="2021-10-15"), "日期错误")
        self._reject(lambda d: src(d, "CCTV-2022-FULL").update(date="2022-04-04"), "日期错误")
        self._reject(lambda d: src(d, "CCTV-2023").update(date="2023-06-05"), "日期错误")
        self._reject(lambda d: src(d, "CCTV-2021-FULL").update(supports="节目记录"), "不是播出日期")
        self._reject(lambda d: d["topics"][1]["sections"][0]["paragraphs"][0].update(text=d["topics"][1]["sections"][0]["paragraphs"][0]["text"].replace("2021年1月30日", "2021年10月15日播出")), "误当播出日期")
        self._reject(lambda d: d["topics"][1]["sections"][0]["paragraphs"][0].update(text=d["topics"][1]["sections"][0]["paragraphs"][0]["text"].replace("2021年1月30日", "2021年1月31日")), "缺少节目播出日期")
        low = lambda d: next(t for t in d["topics"] if t["id"] == "low-voice-and-choice")
        shown = lambda d: next(p for s in low(d)["sections"] for p in s["paragraphs"] if "DANDIAO-2025" in p["source_ids"])
        self._reject(lambda d: shown(d).update(text="节目说他亲口说这些话。"), "节目单")
        vt.validate_public_topics(self._mut(lambda d: shown(d).update(text="节目单介绍的要点，不是逐字稿。")))  # positive control
        # positive control: restoring the proper boundary should pass
        ok = self._mut(lambda d: shown(d).update(text="节目单介绍的要点，不是逐字稿。"))
        vt.validate_public_topics(ok)
        self._reject(lambda d: low(d).update(limitations=[]), "limitations")
        vt.validate_public_topics(self._mut(lambda d: low(d).update(limitations=["专题是资料馆编辑分析。"])))  # positive control for limitation wording

    def test_validation_positive_edge_control(self):
        vt.validate_public_topics(copy.deepcopy(self.data))


class TopicRenderingTests(unittest.TestCase):
    def setUp(self):
        self.data, _ = vt.load_public_topics(ROOT / vt.PUBLIC_TOPICS_REL)
        self.outputs = vt.render_outputs(self.data)

    def test_render_static_article_breadcrumb_article_jsonld_and_sources(self):
        vt.validate_rendered_outputs(self.outputs, self.data)
        self.assertEqual(set(self.outputs), {
            "vnext/topics/index.html", "vnext/topics/low-voice-and-choice.html", "vnext/topics/poetry-and-voice.html",
            "vnext/topics/voice-as-instrument.html"})
        landing = self.outputs["vnext/topics/index.html"].decode("utf-8")
        for t in self.data["topics"]:
            self.assertIn(f'href="{t["id"]}.html"', landing)
            self.assertIn(vt._esc(t["title"]), landing)
            self.assertIn(vt._esc(t["question"]), landing)
        self.assertIn("收录 3 篇专题 · 25 段正文 · 24 个公开来源", landing)
        for t in self.data["topics"]:
            html = self.outputs[f'vnext/topics/{t["id"]}.html'].decode("utf-8")
            self.assertEqual(html.count('<link rel="canonical"'), 1)
            self.assertIn(f'<link rel="canonical" href="https://wx409.github.io/vnext/topics/{t["id"]}.html">', html)
            ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
            nodes = {n["@type"]: n for n in ld["@graph"]}
            self.assertIn("Article", nodes)
            self.assertIn("BreadcrumbList", nodes)
            self.assertEqual(len(nodes["BreadcrumbList"]["itemListElement"]), 4)
            art = nodes["Article"]
            self.assertEqual(art["headline"], t["title"])
            self.assertIn("datePublished", art)
            self.assertIn("author", art)
            self.assertEqual(len(art["citation"]), len(t["source_ids"]))
            # static HTML: content is visible without executing any JS (strip script tags)
            static = re.sub(r"<script\b.*?</script>", "", html, flags=re.S | re.I)
            self.assertNotIn("{{", static)
            self.assertEqual(static.count('class="para-evidence"'), sum(len(s["paragraphs"]) for s in t["sections"]))
            for sec in t["sections"]:
                self.assertIn(vt._esc(sec["heading"]), static)
                for p in sec["paragraphs"]:
                    self.assertIn(vt._esc(p["text"]), static)
                    self.assertIn(vt._esc(p["kind_label"]), static)
                    for sid in p["source_ids"]:
                        s = next(x for x in self.data["sources"] if x["id"] == sid)
                        self.assertIn(f'href="{vt._esc(s["url"])}"', static)
                        self.assertIn(vt._esc(s["type_label"]), static)
            for lim in t["limitations"]:
                self.assertIn(vt._esc(lim), static)
            for sid in t["source_ids"]:
                s = next(x for x in self.data["sources"] if x["id"] == sid)
                self.assertIn('id="src-' + vt._esc(sid) + '"', static)
                self.assertIn(vt._esc(s["access_label"]), static)
                self.assertIn(vt._esc(s["supports"]), static)
            for rel in t["related"]:
                self.assertIn(f'href="{rel}.html"', static)
            for link in ("../works.html", "../works.html#listen", "../career.html#tours", "../search.html"):
                self.assertIn(f'href="{link}"', static)
            for bad in ("<img", "<audio", "<video", "<iframe", "<picture") + vt.RESTRICTED_TERMS:
                self.assertNotIn(bad, static, bad)
        poetry = self.outputs["vnext/topics/poetry-and-voice.html"].decode("utf-8")
        for d in ("2021年1月30日", "2022年4月3日", "2023年6月4日"):
            self.assertIn(d, poetry)
        self.assertIn("页面更新时间不是播出日期", poetry)
        low = self.outputs["vnext/topics/low-voice-and-choice.html"].decode("utf-8")
        self.assertIn("节目方节目单 / 简介（非逐字稿）", low)
        self.assertIn("霍元圆", poetry)
        self.assertNotIn("\u970d\u5706\u5143", poetry)
        self.assertIn("2025节目单不是逐字稿", low)
        self.assertIn("逐字发言", low)
        third = self.outputs["vnext/topics/voice-as-instrument.html"].decode("utf-8")
        self.assertIn("当人声成为编曲的一部分", third)
        self.assertEqual(third.count("topic-block "), 9)
        self.assertIn("已核对视频字幕片段（非全程逐字稿）", third)
        self.assertIn("X-MAKING-2023", third)
        self.assertIn("2026-12-25", third)
        # old two approved pages preserve original verification date and content
        self.assertIn("2026-12-24", low)
        self.assertIn("2026-12-24", poetry)
        self.assertNotIn("voice-as-instrument.html", low)
        self.assertNotIn("当人声成为编曲的一部分", low + poetry)

    def test_single_public_data_drives_home_search_llms_and_render(self):
        d = copy.deepcopy(self.data)
        d["topics"][0]["title"] = "测试专题标题甲乙丙"
        d["topics"][0]["summary"] = "测试摘要驱动单一数据源。"
        outs = vt.render_outputs(d)
        vt.validate_rendered_outputs(outs, d)
        page = outs["vnext/topics/low-voice-and-choice.html"].decode("utf-8")
        landing = outs["vnext/topics/index.html"].decode("utf-8")
        self.assertIn("测试专题标题甲乙丙", page)
        self.assertIn("测试专题标题甲乙丙", landing)
        self.assertIn("测试摘要驱动单一数据源。", landing)
        self.assertIn("测试专题标题甲乙丙", vt.homepage_section(d))
        self.assertIn("测试专题标题甲乙丙", vt.root_cards(d))
        self.assertIn("测试专题标题甲乙丙", vt.search_static_section(d))
        self.assertTrue(any("测试专题标题甲乙丙" in x for x in vt.llms_lines(d)))

    def test_rendered_negative_cases_reject_duplicate_canonical_embed_and_missing_content(self):
        base = self.outputs["vnext/topics/poetry-and-voice.html"].decode("utf-8")
        def chk(mutated, needle=""):
            outs = dict(self.outputs)
            outs["vnext/topics/poetry-and-voice.html"] = mutated.encode("utf-8")
            with self.assertRaises(vt.TopicDataError) as cm:
                vt.validate_rendered_outputs(outs, self.data)
            if needle:
                self.assertIn(needle, str(cm.exception))
        chk(base.replace('<link rel="canonical" href="https://wx409.github.io/vnext/topics/poetry-and-voice.html">',
                         '<link rel="canonical" href="https://wx409.github.io/vnext/topics/poetry-and-voice.html"><link rel="canonical" href="https://wx409.github.io/vnext/topics/poetry-and-voice.html">'), "canonical 必须恰好 1 条")
        chk(base.replace('<link rel="canonical" href="https://wx409.github.io/vnext/topics/poetry-and-voice.html">',
                         '<link rel="canonical" href="https://wx409.github.io/vnext/topics/low-voice-and-choice.html">'), "canonical 非唯一自指")
        chk(base.replace('</main>', '<img src="x"><script>alert(1)</script></main>'), "含禁止嵌入")
        chk(base.replace('2021年1月30日，央视《经典咏流传》第四季节目播出王晰独唱《望阙台》。', ''), "缺少静态正文段落")
        chk(base.replace('https://tv.cctv.com/2023/06/04/VIDEBq5DSd5uZrB2dbzwmyxJ230604.shtml', 'https://example.invalid/'), "缺少来源实链")


class ActualGeneratedTopicsTests(unittest.TestCase):
    def test_generated_pages_sitemap_llms_manifest_and_old_boundaries(self):
        public, stats = vt.load_public_topics(ROOT / vt.PUBLIC_TOPICS_REL)
        self.assertEqual(stats, {"topics": 3, "paragraphs": 25, "sources": 24, "program_cases": 3})
        # actual generated pages
        for rel in ("vnext/topics/index.html", "vnext/topics/low-voice-and-choice.html", "vnext/topics/poetry-and-voice.html",
                    "vnext/topics/voice-as-instrument.html"):
            p = ROOT / rel
            self.assertTrue(p.is_file(), rel)
            self.assertGreater(p.stat().st_size, 5000, rel)
        # actual sitemap: old 314 preserved + 4 topic URLs (new third canonical), all unique and eligible
        sm = (ROOT / "sitemap.xml").read_text("utf-8")
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sm)
        self.assertEqual(len(locs), 318)
        self.assertEqual(len(set(locs)), 318)
        self.assertEqual(len([x for x in locs if "/vnext/topics/" not in x]), 314)
        for loc in locs:
            self.assertTrue(sp.sitemap_entry_status(ROOT, loc)["eligible"], loc)
        for tid in ("low-voice-and-choice", "poetry-and-voice", "voice-as-instrument"):
            self.assertIn(SITE + "vnext/topics/" + tid + ".html", locs)
        self.assertIn(SITE + "vnext/topics/index.html", locs)
        self.assertNotIn(SITE + "vocal.html", locs)
        self.assertIn("noindex", (ROOT / "vocal.html").read_text("utf-8"))  # old acoustic stub untouched, not revived
        # 9 original VNext + 3 stories + counts preserved
        for name in ("index.html", "works.html", "work-g007.html", "career.html", "people.html", "research.html", "search.html", "old-url-map.html", "archive-index.html"):
            self.assertIn(SITE + "vnext/" + name, locs)
            self.assertTrue((ROOT / "vnext" / name).is_file())
        for story in ("story-chenxiang-20261009.html", "story-chenxiang-20261010.html", "story-hui-guangzhou-2026.html"):
            self.assertTrue(sp.html_page_status(ROOT, "stories/" + story)["eligible"])
            self.assertIn(SITE + "stories/" + story, locs)
            old = (ROOT / story).read_text("utf-8")
            self.assertIn("noindex", old)
            self.assertIn('http-equiv="refresh"', old)
            self.assertNotIn(SITE + story, locs)
        self.assertEqual(sum("/live/" in x for x in locs), 66)
        self.assertEqual(sum("/stories/story-" in x for x in locs), 61)
        # payload / search
        js = (ROOT / "vnext/data/vnext_data.js").read_text("utf-8")
        payload = json.loads(re.search(r"window\.VNEXT\s*=\s*(\{.*\});\s*$", js, re.S).group(1))
        tjs = (ROOT / "vnext/data/topics_search.js").read_text("utf-8")
        tpayload = json.loads(re.search(r"window\.VNEXT_TOPICS\s*=\s*(\{.*\});\s*$", tjs, re.S).group(1))
        self.assertEqual(tpayload, public)
        self.assertEqual(tpayload["topics"][0]["id"], "low-voice-and-choice")
        self.assertEqual(payload["tours"]["summary"]["shows_all"], 66)
        self.assertEqual(payload["tours"]["summary"]["tour"], 59)
        self.assertEqual(payload["tours"]["summary"]["signing"], 5)
        self.assertEqual(payload["tours"]["summary"]["other"], 2)
        self.assertEqual(payload["tours"]["summary"]["cities"], 22)
        self.assertEqual(payload["tours"]["summary"]["tour_split"]["六巡"], 2)
        self.assertIn('"status":"进行中"', js)
        root_html = (ROOT / "index.html").read_text("utf-8")
        self.assertIn("vnext/topics/index.html", root_html)
        self.assertIn("vnext/topics/low-voice-and-choice.html", root_html)
        self.assertIn("vnext/topics/poetry-and-voice.html", root_html)
        self.assertIn("vnext/topics/voice-as-instrument.html", root_html)
        vindex = (ROOT / "vnext/index.html").read_text("utf-8")
        self.assertIn('id="music-topics"', vindex)
        self.assertIn("topics/low-voice-and-choice.html", vindex)
        self.assertIn("topics/poetry-and-voice.html", vindex)
        self.assertIn("topics/voice-as-instrument.html", vindex)
        search = (ROOT / "vnext/search.html").read_text("utf-8")
        self.assertIn("topics/low-voice-and-choice.html", search)
        self.assertIn("topics/poetry-and-voice.html", search)
        self.assertIn("topics/voice-as-instrument.html", search)
        self.assertIn("data/topics_search.js", search)
        llms = (ROOT / "llms.txt").read_text("utf-8")
        for loc in (SITE + "vnext/topics/index.html", SITE + "vnext/topics/low-voice-and-choice.html", SITE + "vnext/topics/poetry-and-voice.html", SITE + "vnext/topics/voice-as-instrument.html"):
            self.assertIn(loc, llms)
        man = json.loads((ROOT / "data/vnext_build_manifest.json").read_text("utf-8"))
        self.assertEqual(man["topics"]["stats"], stats)
        self.assertEqual(man["topics"]["data_path"], vt.PUBLIC_TOPICS_REL)
        paths = {f["path"] for f in man["files"]}
        for rel in ("vnext/topics/index.html", "vnext/topics/low-voice-and-choice.html", "vnext/topics/poetry-and-voice.html", "vnext/topics/voice-as-instrument.html"):
            self.assertIn(rel, paths)
        self.assertIn("vnext/data/topics_search.js", paths)
        self.assertEqual(len(man["files"]), 23)
        # actual public audit
        r = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_vnext_public.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r2 = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_jsonld.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r2.returncode, 0, r2.stdout[-1200:] + r2.stderr[-500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
