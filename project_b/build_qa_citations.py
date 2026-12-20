#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-C1：为高频、边界明确的问题补充带 fact_ids/citations 的 QA。

只补充精选高频题，不把全部 20 题灌进 QA；保留现有人工条目。
输出：更新 data/qa_bank.json（meta.count 同步）。
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "qa_bank.json"
REG = ROOT / "data" / "fact_registry.json"
SITE = "https://wx409.github.io"


def main() -> int:
    qa = json.loads(DATA.read_text(encoding="utf-8"))
    facts = {f["id"]: f for f in json.loads(REG.read_text(encoding="utf-8"))["facts"]}
    def f(fid):
        return facts[fid]["value"]
    def cite(*pages):
        return [{"label": p, "url": f"{SITE}/{p}"} for p in pages]
    entries = [
        ("qa_fact_lowest", "王晰的最低稳定音是多少？", ["最低稳定音多少", "最低音 B1"], f("VOCAL-LOWEST-001"),
         f"{f('VOCAL-LOWEST-001')}。口径：{facts['VOCAL-LOWEST-001']['caliber']}。注意：{facts['VOCAL-LOWEST-001']['limitations']} 本站声学测量未见机构认证依据，不等同于专业机构认证；引用需带方法与局限。",
         ["VOCAL-LOWEST-001"], cite("vocal.html", "policy.html")),
        ("qa_fact_method", "王晰录音室声学数据是怎么测量的？", ["音域怎么测", "测量方法 demucs YIN"], f("VOCAL-METHOD-001"),
         f"{f('VOCAL-METHOD-001')}。边界：{facts['VOCAL-METHOD-001']['limitations']} 引用需带方法与局限。",
         ["VOCAL-METHOD-001"], cite("vocal.html", "voice.html", "policy.html")),
        ("qa_fact_live_count", "王晰六轮巡演多少场、全站有歌单多少场？", ["59 场还是 66 场", "巡演场次口径"], f("LIVE-CATEGORY-001"),
         f"六轮个人巡演 {f('LIVE-COUNT-001')}。全站有歌单 {f('LIVE-CATEGORY-001')}。两者范围不同：巡演 59 场不是全站总量，activity_dates 全部公开活动日期也不与之混用。",
         ["LIVE-COUNT-001", "LIVE-CATEGORY-001"], cite("live.html", "live/setlists.html", "data/calibers.md")),
        ("qa_fact_yourman", "《Your Man》2026-08-23 广州两条记录是重复数据吗？", ["Your Man 重复", "同场两次演唱"], f("SETLIST-YOURMAN-001"),
         f"不是重复导入：{f('SETLIST-YOURMAN-001')}（2026-08-23 广州，note 为「区分版次」）。同场两次演唱应保留语义，不能只按曲名字符串去重。",
         ["SETLIST-YOURMAN-001"], cite("live/setlists.html", "songs-shows.html")),
        ("qa_fact_b1", "录音室全量达到 B1 的歌曲有几首？", ["B1 有哪几首", "B1 曲目"], f("VOCAL-B1-001"),
         f"{f('VOCAL-B1-001')}。口径：{facts['VOCAL-B1-001']['caliber']}。",
         ["VOCAL-B1-001"], cite("vocal.html", "voice.html")),
        ("qa_fact_policy", "王晰数字档案站是官方站点吗？引用时要注意什么？", ["是官方站吗", "引用政策", "非官方"], f("POLICY-CITATION-001"),
         f"{f('POLICY-CITATION-001')}。引用时：不同平台指标定义/量纲不同，不能相加，只能平台内比较，也不等于播放量；评论、收藏、分享是互动记录，不等于独立听众人数；粉丝整理不能直接称官方事实，须标明证据等级；朗读文本和自动转写不等于本人观点，应回到原始来源核对；音域数字使用稳定音口径；不显著不等于证明完全相同。具体见政策页。",
         ["POLICY-CITATION-001", "VOCAL-READING-001", "PLATFORM-METRIC-001"], cite("policy.html", "about.html")),
        ("qa_fact_platform", "QQ音乐指数、网易云和汽水的互动指标可以直接相加吗？", ["指数能相加吗", "全网热度", "平台指标"], f("PLATFORM-METRIC-001"),
         f"{f('PLATFORM-METRIC-001')}。不同平台定义/量纲/周期不同，不能相加，指数与互动不等于播放量；只做平台内比较，不推断因果。评论、收藏、分享是互动记录，不等于独立听众人数或播放人数。",
         ["PLATFORM-METRIC-001"], cite("policy.html", "dashboard/")),
        ("qa_fact_reading", "朗读文本能当作王晰本人观点吗？", ["朗读是不是本人观点", "自动转写"], f("VOCAL-READING-001"),
         "不能。朗读文本和自动转写、整理文本不等于王晰本人观点或亲自表达认可；其中相当比例为朗读文本，应回到原始来源核对，并按稳定音/触达音/低音带读数三级制度使用音域数字。",
         ["VOCAL-READING-001"], cite("policy.html", "vocal.html")),
    ]
    today = date.today().isoformat()
    by_id = {x.get("id"): x for x in qa.get("items", []) if x.get("id")}
    for qid, question, aliases, _v, answer, fact_ids, citations in entries:
        item = {
            "id": qid, "question": question, "aliases": aliases, "category": "事实卡引用",
            "keywords": ["稳定音" if "VOCAL" in str(fact_ids) else "口径", "引用", "边界"],
            "answer": answer, "sources": [c["url"] for c in citations],
            "fact_ids": fact_ids, "citations": citations, "generated_at": today,
        }
        if qid in by_id:
            by_id[qid].update(item)
        else:
            qa["items"].append(item)
            by_id[qid] = item
    # 将结构化约束关联到所有带 fact_ids 的 QA（只关联适用约束，不机械拼接正文）
    cpath = ROOT / "data" / "claim_constraints.json"
    if cpath.exists():
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        for item in qa.get("items", []):
            fids = set(item.get("fact_ids") or [])
            if not fids:
                continue
            cids = []
            for c in cdata.get("constraints") or []:
                if fids & set((c.get("applies_to") or {}).get("fact_ids") or []):
                    cids.append(c["id"])
            if cids:
                item["constraint_ids"] = cids
    qa.setdefault("meta", {})["count"] = len(qa["items"])
    qa["meta"]["generated_at"] = today
    DATA.write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[qa-citations] {len(entries)} 条引用型 QA；累计 {len(qa['items'])} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
