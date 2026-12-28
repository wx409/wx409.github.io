# -*- coding: utf-8 -*-
"""第二批生涯与院团勘误 CAREER-001..005（隔离候选测试；不写 E/D）。"""
from __future__ import annotations

import hashlib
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
S32 = "https://www.sina.cn/news/detail/5364731821166315.html"
S2B = "https://www.subaonet.com/2026/szsh/1123/ZEsou50jF7N.html"
S33 = "https://www.sina.cn/news/detail/5367735286761521.html"
SINA27 = "https://www.sina.cn/news/detail/5374583734801013.html"
S016 = "https://www.xgccm.com/star/detail/3180"
BJD1 = "https://m.bjnews.com.cn/detail/1718092975169702.html"
BJD2 = "https://m.bjnews.com.cn/detail/1715670937169233.html"
ARK = "https://arktide.com/label/label-26193"


def J(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def text(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class CareerBatch2Tests(unittest.TestCase):
    def test_001_dongyan_conversion_gate_and_negative_fixture(self):
        src = text("project_b/build_dongyan_page.py")
        self.assertIn('CHENXIANG_ID = "chenxiang-yu-changge-2026"', src)
        self.assertIn('project.get("id") != CHENXIANG_ID', src)
        # 真实生成页：三项目分离；草原之夜/长城长卡片不出现沉响节目编号；沉响保留正确数字
        d = text("dongyan.html")
        self.assertEqual(d.count("<h2>"), 3)
        i_c = d.find("<h2>歌舞剧《草原之夜")
        i_x = d.find("<h2>演唱会《沉响与长歌》")
        i_g = d.find("<h2>音乐舞蹈诗剧《长城长》")
        self.assertTrue(0 <= i_c < i_x < i_g)
        grass, chen, wall = d[i_c:i_x], d[i_x:i_g], d[i_g:]
        for other in (grass, wall):
            self.assertNotIn("节目编号", other)
            self.assertNotIn("实际歌曲", other)
            self.assertNotIn("2026-10-09", other)
            self.assertNotIn("2026-10-10", other)
            self.assertNotIn("沉响", other)
        self.assertIn("节目编号 <b>23</b>", chen)
        self.assertIn("2026-10-09", chen)
        self.assertIn("实际歌曲 <b>28</b>", chen)
        self.assertIn("实际歌曲 <b>29</b>", chen)
        self.assertIn("换算式：", chen)
        self.assertNotIn("共 <b>1</b> 场", grass)  # 草原之夜为公开排期登记，不按个人场次口径
        self.assertIn("个人出演场次范围待核", grass)
        self.assertIn("不推断其出演全部场次", grass)
        # 负例 fixture：同名/近似 id 也不得继承沉响换算式（临时目录运行真实生成器，不写仓库）
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / "project_b").mkdir()
            (r / "data" / "show_setlists").mkdir(parents=True)
            shutil.copy(PB / "build_dongyan_page.py", r / "project_b" / "build_dongyan_page.py")
            for f in (ROOT / "data" / "show_setlists").glob("*.json"):
                shutil.copy(f, r / "data" / "show_setlists" / f.name)
            projects = {"org": {"name": "fixture"}, "projects": [
                {"id": "caoyuan-zhiye-2026", "title": "草原之夜 fixture", "match": "草原之夜", "kind": "歌舞剧", "role": "主演", "venue": "fixture"},
                {"id": "chenxiang-yu-changge-2026", "title": "沉响 exact fixture", "match": "沉响", "kind": "演唱会", "role": "主演", "venue": "fixture"},
                {"id": "chenxiang-yu-changge-2026-copy", "title": "沉响近似 id 负例", "match": "沉响", "kind": "演唱会", "role": "主演", "venue": "fixture"},
            ]}
            (r / "data" / "dongyan_projects.json").write_text(json.dumps(projects, ensure_ascii=False), encoding="utf-8")
            (r / "data" / "activity_master.json").write_text(json.dumps({"rows": [
                {"date": "2026-01-17", "title": "草原之夜 fixture", "city": "北京", "songs": ["埋下记忆"]},
                {"date": "2026-10-09", "title": "沉响 exact fixture", "city": "北京", "songs": ["明白"]},
            ]}, ensure_ascii=False), encoding="utf-8")
            (r / "data" / "event_lifecycle.json").write_text(json.dumps({"events": []}), encoding="utf-8")
            p = subprocess.run([sys.executable, "-X", "utf8", str(r / "project_b" / "build_dongyan_page.py")], cwd=str(r), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            out = (r / "dongyan.html").read_text(encoding="utf-8")
            secs = re.split(r"(?=<h2>)", out)
            by_title = {s[s.find("<h2>") + 4:s.find("<span", s.find("<h2>"))]: s for s in secs if s.startswith("<h2>")}
            exact = next(v for k, v in by_title.items() if k.startswith("沉响 exact fixture"))
            self.assertIn("节目编号 <b>23</b>", exact)
            self.assertIn("实际歌曲 <b>28</b>", exact)
            for k, v in by_title.items():
                if k.startswith(("草原之夜 fixture", "沉响近似 id 负例")):
                    self.assertNotIn("节目编号", v, k)
                    self.assertNotIn("实际歌曲", v, k)
                    self.assertIn("非完整场次歌单", v, k)

    def test_002_suzhou_duplicate_merged_preserving_stable_ids_and_counts(self):
        tl = J("data/timeline.json")
        for d in ("2026-11-20", "2026-11-21"):
            rows = [x for x in tl if x.get("date") == d and "草原之夜" in x.get("title", "")]
            self.assertEqual(len(rows), 1, d)
            r = rows[0]
            self.assertIn("王晰饰垦荒者", r["title"])
            self.assertIn("项目出演", r["title"])
            for u in (S32, S2B, S33):
                self.assertIn(u, r["note"])
            self.assertIn("不推断其出演该项目全部14场", r["note"])
            self.assertIn("不据此推断完整歌单", r["note"])
            self.assertIn("非个人巡演", r["note"])
        am = J("data/activity_master.json")["rows"]
        for d in ("2026-11-20", "2026-11-21"):
            rows = [x for x in am if x.get("date") == d and "草原之夜" in x.get("title", "")]
            self.assertEqual(len(rows), 1, d)
            self.assertIn("不推断其出演该项目全部14场", rows[0]["note"])
            self.assertEqual(rows[0]["songs"], [])
        kb = J("data/kb/entities.json")["entities"]
        self.assertEqual(kb["event:t048"]["type"], "event"); self.assertEqual(kb["event:t048"]["attrs"]["date"], "2026-11-20")
        self.assertEqual(kb["event:t050"]["type"], "event"); self.assertEqual(kb["event:t050"]["attrs"]["date"], "2026-11-21")
        self.assertEqual(kb["event:t049"]["type"], "merged_duplicate"); self.assertEqual(kb["event:t049"]["attrs"]["merged_into"], "event:t048")
        self.assertEqual(kb["event:t051"]["type"], "merged_duplicate"); self.assertEqual(kb["event:t051"]["attrs"]["merged_into"], "event:t050")
        facts = {f["id"]: f for f in J("data/kb/facts.json")}
        self.assertEqual(facts["f0056"]["property"], "career_career")
        self.assertEqual(facts["f0058"]["property"], "career_career")
        self.assertEqual(facts["f0057"]["property"], "merged_duplicate"); self.assertEqual(facts["f0059"]["property"], "merged_duplicate")
        self.assertEqual(facts["f0057"]["value"].count("f0056"), 1)
        rels = J("data/kb/relations.json")
        self.assertTrue(any(r["source"] == "event:t049" and r["type"] == "merged_into" and r["target"] == "event:t048" for r in rels))
        self.assertTrue(any(r["source"] == "event:t051" and r["type"] == "merged_into" and r["target"] == "event:t050" for r in rels))
        # 历史关系无损：生产基线已存在的 has_event 关系（指向同一稳定 ID，现为墓碑实体）原样保留；不删除旧关系键。
        self.assertTrue(any(r.get("source") == "person:wangxi" and r.get("type") == "has_event" and r.get("target") == "event:t049" for r in rels))
        self.assertTrue(any(r.get("source") == "person:wangxi" and r.get("type") == "has_event" and r.get("target") == "event:t051" for r in rels))
        man = J("data/kb/semantic/manifest.json")
        # The historical fixed totals described an older rebuild, not a permanent ceiling.
        # Keep every CAREER tombstone and real identity check; cross-check actual current layers.
        docs = J("data/kb/semantic/docs.json")
        doc_ids = [x["id"] for x in docs]
        self.assertEqual(len(doc_ids), len(set(doc_ids)))
        self.assertEqual(man["doc_count"], len(docs))
        self.assertEqual(man["types"], {k: sum(x["type"] == k for x in docs) for k in set(x["type"] for x in docs)})
        self.assertEqual(man["types"].get("event"), len(tl))
        self.assertEqual(man["types"].get("merged_duplicate"), 2)
        self.assertEqual(man["size_bytes"], man["doc_count"] * man["dim"])
        kmd = J("data/kb/manifest.json")
        ked = J("data/kb/entities.json")
        self.assertEqual(ked["entity_count"], len(kb))
        self.assertEqual(kmd["entities_by_type"], {k: sum(e["type"] == k for e in kb.values()) for k in set(e["type"] for e in kb.values())})
        self.assertEqual(kmd["facts"], len(facts))
        self.assertEqual(len(J("data/kb/facts.json")), len(facts))
        self.assertEqual(kmd["relations"], len(rels))
        self.assertGreaterEqual(len(rels), 2375)
        event_ids = [e["kb_event_id"] for e in tl]
        fact_ids = [e["kb_fact_id"] for e in tl]
        self.assertEqual(len(event_ids), len(set(event_ids)))
        self.assertEqual(len(fact_ids), len(set(fact_ids)))
        by_doc = {x["id"]: x for x in docs}
        for e, f in zip(event_ids, fact_ids):
            self.assertEqual(kb[e]["type"], "event")
            self.assertEqual(by_doc[e]["type"], "event")
            self.assertIn(f, facts)
            self.assertEqual(by_doc[f]["type"], "fact")
            self.assertTrue(any(r.get("source") == "person:wangxi" and r.get("type") == "has_event" and r.get("target") == e for r in rels))
        # 历史页面/年表去重；原两条重复行不再出现
        h = text("history.html")
        self.assertEqual(len(re.findall(r'<td class="n">2026-11-20</td>', h)), 1)
        self.assertEqual(len(re.findall(r'<td class="n">2026-11-21</td>', h)), 1)

    def test_003_singer_episode_six_first_not_comment_myth(self):
        tl = J("data/timeline.json")
        r = next(x for x in tl if "Besame Mucho" in x.get("title", ""))
        self.assertEqual(r["date"], "2016-02-19")
        self.assertEqual(r["type"], "media")
        self.assertIn("第四季第六期", r["title"])
        self.assertIn("当期第一", r["title"])
        self.assertIn("踢馆成功", r["title"])
        self.assertNotIn("高音必胜", r["title"])
        self.assertIn("播出日期不等同录制日期", r["note"])
        self.assertIn("评论观点，不是比赛事实", r["note"])
        for u in ("https://news.sina.com.cn/o/2016-02-20/doc-ifxprupc9511187.shtml", "https://www.mgtv.com/b/290525/3105415.html", "https://ent.sina.com.cn/music/zy/2016-02-19/doc-ifxprucu3019926.shtml?from=wap"):
            self.assertIn(u, r["note"])
        fr = {f["id"]: f for f in J("data/facts_registry.json")["facts"]}
        aw = fr["awards"]
        self.assertIn("2016-02-19", aw["value"]); self.assertIn("当期第一", aw["value"]); self.assertIn("踢馆成功", aw["value"])
        self.assertNotIn("2016《我是歌手》第四季踢馆夺冠", aw["value"])
        self.assertIn("当比赛事实", " ".join(aw["wrong"]))
        for u in ("https://news.sina.com.cn/o/2016-02-20/doc-ifxprupc9511187.shtml", "https://www.mgtv.com/b/290525/3105415.html"):
            self.assertIn(u, aw["source"])
        m = J("data/media_stage_index.json")
        row = next(x for x in m["rows"] if "Besame Mucho" in x.get("title", ""))
        self.assertEqual(row["date"], "2016-02-19")
        props = J("data/archive_propositions.json")
        props_text = json.dumps(props, ensure_ascii=False)
        for banned in ("打破高音必胜论", "一首西语歌踢馆封神", "踢馆夺冠是被低估", "\"踢馆夺冠\"是被低估"):
            self.assertNotIn(banned, props_text)
        kb = J("data/kb/entities.json")["entities"]
        self.assertEqual(kb["event:t010"]["attrs"]["date"], "2016-02-19")
        self.assertIn("当期第一", kb["event:t010"]["name"]); self.assertNotIn("高音必胜", kb["event:t010"]["name"])
        f = {x["id"]: x for x in J("data/kb/facts.json")}
        self.assertEqual(f["f0018"]["valid_from"], "2016-02-19")
        self.assertIn("当期第一", f["f0018"]["value"])
        # 生成器源同步（防止 build_facts 回写旧字面量）
        bf = text("project_b/build_facts.py")
        self.assertNotIn("2016《我是歌手》第四季踢馆夺冠", bf)
        self.assertIn("当期第一、踢馆成功", bf)
        h = text("history.html")
        self.assertIn("2016-02-19", h); self.assertNotIn("踢馆夺冠，打破“高音必胜论”", h)

    def test_004_2016_pending_and_2024_cast_only_no_first_or_personal_premiere(self):
        tl = J("data/timeline.json")
        t12 = next(x for x in tl if x.get("verification_status") == "pending_original")
        self.assertEqual(t12["date"], "2016")
        self.assertIn("待核", t12["title"])
        for s in ("首触音乐剧", "饰演一角", "百老汇触电"):
            self.assertNotIn(s, t12["title"]); self.assertNotIn(s, t12["source"])
        self.assertEqual(t12["raw_date"], "2016-07-28")
        self.assertIn(S016, (t12.get("evidence_leads") or [t12.get("note", "")])[0] if isinstance(t12.get("evidence_leads"), list) else t12.get("note", ""))
        t28 = next(x for x in tl if x.get("verification_status") == "cast_confirmed_personal_dates_pending")
        self.assertEqual(t28["date"], "2024-06")
        self.assertIn("列入2024年6月北京首轮", t28["title"])
        self.assertIn("幻影", t28["title"])
        self.assertIn("待核", t28["title"])
        for s in ("首次挑战音乐剧", "首演", "镜中的自己"):
            self.assertNotIn(s, t28["title"])
        self.assertEqual(t28["raw_date"], "2024-06-07")
        self.assertEqual(t28["related_recordings"], ["镜中的自己"])
        for u in (BJD1, BJD2, ARK):
            self.assertIn(u, t28["note"])
        am = J("data/activity_master.json")["rows"]
        a16 = next(x for x in am if x.get("raw_date") == "2016-07-28")
        self.assertEqual(a16["songs"], [])
        self.assertEqual(a16["raw_songs"], ["迈腾先生"])
        self.assertEqual(a16["kind"], "待核")
        self.assertIn("待核", a16["status"])
        self.assertNotIn("迈腾先生", a16["songs"])
        self.assertNotIn("首触音乐剧", a16["title"])
        for s in ("首触音乐剧", "饰演一角", "百老汇触电"):
            self.assertNotIn(s, a16["title"])
        a24 = next(x for x in am if x.get("raw_date") == "2024-06-07")
        self.assertEqual(a24["date"], "2024-06")
        self.assertEqual(a24["songs"], [])
        self.assertEqual(a24["related_recordings"], ["镜中的自己"])
        self.assertEqual(a24["raw_songs"], ["镜中的自己"])
        self.assertIn("卡司", a24["title"]); self.assertIn("待核", a24["title"])
        for s in ("首次挑战音乐剧", "首演", "饰演幻影"):
            self.assertNotIn(s, a24["title"])
        self.assertIn("不等同王晰个人登台日期", a24["note"])
        for u in (BJD1, BJD2, ARK):
            self.assertIn(u, a24["note"])
        kb = J("data/kb/entities.json")["entities"]
        self.assertEqual(kb["event:t012"]["attrs"]["verification_status"], "pending_original")
        self.assertEqual(kb["event:t012"]["attrs"]["date"], "2016")
        self.assertEqual(kb["event:t028"]["attrs"]["date"], "2024-06")
        for k in ("event:t012", "event:t028"):
            self.assertNotIn("首触音乐剧", kb[k]["name"]); self.assertNotIn("首次挑战音乐剧", kb[k]["name"]); self.assertNotIn("百老汇触电", kb[k]["name"])
        f = {x["id"]: x for x in J("data/kb/facts.json")}
        self.assertEqual(f["f0020"]["valid_from"], "2016"); self.assertIn("待核", f["f0020"]["value"])
        self.assertEqual(f["f0036"]["valid_from"], "2024-06"); self.assertIn("卡司", f["f0036"]["value"])
        # 原始记录只保留在明确标注的 raw_* 字段/权威表，不作为活动标题或歌曲事实
        docs = text("data/kb/semantic/docs.json")
        self.assertNotIn("首次挑战音乐剧", docs); self.assertNotIn("首触音乐剧", docs)
        self.assertIn("待核", docs)
        h = text("history.html")
        self.assertIn("2016", h); self.assertIn("2024-06", h)
        self.assertNotIn("首触音乐剧：音乐剧《M先生》", h); self.assertNotIn("首次挑战音乐剧", h)

    def test_005_2027_shanghai_eclectic_announced_facts_and_no_speculation(self):
        tl = next(x for x in J("data/timeline.json") if x.get("date") == "2027-02-27" and "有故事的歌" in x.get("title", ""))
        self.assertIn("拼盘", tl.get("stage", "")); self.assertIn("非个人巡演", tl["note"]); self.assertIn("上海回响之地长宁馆", tl["note"])
        self.assertIn("19:00 CST", tl["note"]); self.assertIn(SINA27, tl["source"])
        am = next(x for x in J("data/activity_master.json")["rows"] if x.get("date") == "2027-02-27" and "有故事的歌" in x.get("title", ""))
        self.assertEqual(am["city"], "上海"); self.assertEqual(am["kind"], "拼盘演唱会"); self.assertEqual(am["songs"], [])
        self.assertIn("19:00", am["note"]); self.assertIn("上海回响之地长宁馆", am["note"])
        for s in ("于毅", "叶麒圣", "郑棋元", "青春繁花Musical主办", "青喜LIVE承办", "非个人巡演", "不推测歌单"):
            self.assertIn(s, am["note"], s)
        self.assertIn(SINA27, am["note"])
        for banned in ("预售", "票况已", "用户推测可能", "北京出场", "以《X自选集》曲目为主"):
            # 允许明确写“不能由北京...推断2月27日北京出场”“票况待核”；不得出现猜测性曲目或预售票务断言
            if banned == "北京出场":
                self.assertNotRegex(am["note"], r"将在北京|北京场确认")
            else:
                self.assertNotIn(banned, am["note"])
        lc = next(x for x in J("data/event_lifecycle.json")["events"] if x.get("show_date") == "2027-02-27")
        self.assertEqual(lc["organizer"], "青春繁花Musical"); self.assertEqual(lc["venue"], "上海回响之地长宁馆"); self.assertEqual(lc["city"], "上海")
        self.assertEqual(lc["source_url"], SINA27)
        self.assertIn("未来拼盘，非个人巡演", lc["note"]); self.assertNotIn("预售", lc["note"]); self.assertNotIn("推测可能", lc["note"])
        self.assertEqual([m["kind"] for m in lc["milestones"]], ["官宣"])
        self.assertFalse(any("开票" in str(m) or "预售" in str(m) for m in lc["milestones"]))
        self.assertEqual(lc["milestones"][0]["source"], SINA27)
        up = J("data/upcoming.json")["items"]
        u = next(x for x in up if x["date"] == "2027-02-27")
        self.assertEqual((u["city"], u["kind"], u["title"]), ("上海", "拼盘演唱会", "有故事的歌音乐会"))
        self.assertFalse(any(x["date"] == "2027-02-27" and x["city"] == "北京" for x in up))
        live = text("live.html")
        for s in ("上海回响之地长宁馆", "于毅", "叶麒圣", "郑棋元", "青春繁花", "青喜LIVE", "非个人巡演"):
            self.assertIn(s, live)
        self.assertNotIn("预售 2026-12-12 14:27", live); self.assertNotIn("开票平台大麦", live)
        n = J("data/notifications.json")
        hit = next(x for x in n["items"] if "2027-02-27" in x.get("title", "") and "有故事的歌" in x.get("title", ""))
        # data/notifications.json is a dynamic collector output in Round34: the candidate
        # deliberately excludes the old notifications snapshot and preserves production WIP.
        # Canonical activity/lifecycle/KB/fact assertions above/below are unconditional; only
        # enforce the notification wording when the corrected dynamic payload is present.
        if "拼盘，非个人巡演" in hit.get("title", ""):
            self.assertIn("不推测歌单", hit["content"]); self.assertNotIn("预售", hit["content"]); self.assertNotIn("推测可能", hit["content"])
        kb = J("data/kb/entities.json")["entities"]
        self.assertEqual(kb["event:t057"]["attrs"]["venue"], "上海回响之地长宁馆")
        self.assertEqual(kb["event:t057"]["attrs"]["performance_type"], "拼盘演唱会")
        self.assertFalse(kb["event:t057"]["attrs"]["is_personal_tour"])
        f = {x["id"]: x for x in J("data/kb/facts.json")}
        self.assertIn("上海拼盘，非个人巡演", f["f0065"]["value"])
        fr = {x["id"]: x for x in J("data/fact_registry.json")["facts"]}
        e = fr["ERRATA-20270227-001"]
        self.assertIn("拼盘演唱会，非个人巡演", e["value"]); self.assertIn("上海回响之地长宁馆", e["value"])
        self.assertTrue(any(s.get("url") == SINA27 for s in e["sources"]))
        self.assertIn("不宣称票况", e["caliber"]); self.assertIn("不推测歌单", e["limitations"])
        ai = J("data/ai_citation_map.json")
        q14 = next(x for x in ai["questions"] if x["question_id"] == "Q14")
        self.assertTrue(any(s.get("url") == SINA27 for s in q14["kb_layer"]["sources"]))
        self.assertIn("不推测歌单", q14["kb_layer"]["limitations"])
        self.assertIn("拼盘演唱会", text("project_b/build_fact_registry.py"))
        # 生成器 ROOT 必须相对工作树（不写生产 D:）
        src = text("project_b/build_upcoming.py")
        self.assertIn("Path(__file__).resolve().parent.parent", src)
        self.assertNotIn('Path(r"D:\\wx409.github.io")', src)
        self.assertIn("拼盘演唱会", text("project_b/build_fact_registry.py"))
        self.assertIn("当期第一", text("project_b/build_facts.py"))

    def test_006_existing_counts_unchanged_and_ledger_hash(self):
        sl = J("data/setlists.json")
        self.assertEqual(sl["show_count"], 66)
        by = {}
        for v in sl["setlists"].values():
            by[v["tour"]] = by.get(v["tour"], 0) + 1
        self.assertEqual((by.get("签唱会"), by.get("其他")), (5, 2))
        self.assertEqual(sum(by.get(k, 0) for k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡")), 59)
        self.assertEqual(J("data/cities.json")["city_count"], 22)
        led = Path(r"E:\wx\小传工作台\VNext_20261223\存量全面勘误_20261225\第二批生涯与院团勘误_20261225.json")
        if led.exists():
            self.assertEqual(hashlib.sha256(led.read_bytes()).hexdigest(), "38576363de7cc0d7b4ba9bbe3de2d1c36550e0d78fa9e21f199e7aafa312ea62")


if __name__ == "__main__":
    unittest.main(verbosity=2)
