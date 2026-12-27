#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成可引用的 Fact Card 数据（P0）。

输出：data/fact_cards.json
范围：3 个代表页（人物生涯时间线 / 巡演歌单数据库 / 声学研究）的样张，
数字全部从现有 JSON 派生；不手写统计值。
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "fact_cards.json"
TZ = timezone(timedelta(hours=8))


def load(rel: str):
    return json.loads((DATA / rel).read_text(encoding="utf-8"))


def main() -> int:
    timeline = load("timeline.json")
    tl_dates = sorted(str(x.get("date", "")) for x in timeline if x.get("date"))
    tl_range = f"{tl_dates[0]} 至 {tl_dates[-1]}" if tl_dates else "—"

    ss = load("songs_shows_index.json")
    show_dates = sorted({
        str(s.get("date"))
        for song in (ss.get("songs") or [])
        for s in (song.get("shows") or [])
        if s.get("date")
    })
    ss_range = f"{show_dates[0]} 至 {show_dates[-1]}" if show_dates else "—"

    cal = load("calibers.json")
    cal_map = {c.get("id"): c for c in (cal.get("calibers") or [])}
    shows_all = cal_map.get("shows_all", {}).get("value", ss.get("show_count"))
    shows_tour = cal_map.get("shows_tour", {}).get("value")
    ss_rows = cal_map.get("songs_shows_rows", {}).get("value", ss.get("row_count"))
    ss_songs = cal_map.get("songs_shows_songs", {}).get("value", ss.get("song_count"))

    vocal = load("archive_vocal_albums.json")
    vs = vocal.get("summary") or {}
    low = vs.get("lowest") or {}
    vocal_date = str(vocal.get("generated_at") or "")[:10] or "—"

    today = datetime.now(TZ).date().isoformat()
    policy = json.loads((ROOT/"data/acoustic_usable_v1.json").read_text(encoding="utf-8"))
    cards = [
        {
            "key": "history",
            "page": "history.html",
            "title": "人物生涯时间线 · 事实卡",
            "eyebrow": "可引用事实卡 · Fact Card",
            "facts": [
                {
                    "name": "已登记生涯节点",
                    "value": f"{len(timeline)} 条",
                    "caliber": "data/timeline.json 全量已登记节点（已核实的官方/公开资料节点；不是全部人生经历）",
                    "date_range": tl_range,
                    "source": "data/timeline.json",
                    "evidence_level": "站内档案 · 公开资料整理",
                    "limitation": "只反映已登记节点；早期经历与外部节点的来源类型不一，不能当作完整履历。",
                },
                {
                    "name": "时间线覆盖日期范围",
                    "value": tl_range,
                    "caliber": "已登记节点的最早日期至最晚日期（含未来已官宣场次时以归档日期为准）",
                    "date_range": tl_range,
                    "source": "data/timeline.json",
                    "evidence_level": "站内档案 · 公开来源整理",
                    "limitation": "范围端点取决于当前已登记节点；新增/勘误节点会改变范围。",
                },
            ],
        },
        {
            "key": "setlists",
            "page": "live/setlists.html",
            "title": "巡演歌单数据库 · 事实卡",
            "eyebrow": "可引用事实卡 · Fact Card",
            "facts": [
                {
                    "name": "全站有歌单场次",
                    "value": f"{shows_all} 场（其中巡演 {shows_tour} 场）",
                    "caliber": "全站有歌单场次＝巡演 + 签唱会 + 其他；与 activity_dates 全部公开活动日期严格分开",
                    "date_range": ss_range,
                    "source": "data/calibers.json · data/songs_shows_index.json",
                    "evidence_level": "站内结构化索引 · 场次歌单派生",
                    "limitation": "仅统计有歌单记录的场次，不等于王晰全部公开活动；引用时不要用 59 场巡演替代全站 66 场。",
                },
                {
                    "name": "歌曲×场次索引规模",
                    "value": f"{ss_rows} 条记录 / {ss_songs} 首",
                    "caliber": "同场同题名只计一场，曲目记录按出现次数保留，含嘉宾与串烧",
                    "date_range": ss_range,
                    "source": "data/songs_shows_index.json",
                    "evidence_level": "站内结构化索引 · 场次歌单派生",
                    "limitation": "记录包含同场两次演唱、嘉宾独唱/合唱、串烧等，不能只按曲名字符串判重；具体场次需回查原表与备注。",
                },
            ],
        },
        {
            "key": "vocal",
            "page": "vocal.html",
            "title": "声学研究 · 事实卡",
            "eyebrow": "可引用事实卡 · Fact Card",
            "facts": [dict(name=x["note"],value=x["safe_text"],caliber=policy["positioning"],
                date_range=policy["review_date"],source="data/acoustic_usable_v1.json",
                evidence_level=x["grade"],limitation="短时事件不代表稳定音、音域极值或能力。")
                for x in policy["allowed_claims"]],
        },
    ]
    for c in cards:
        c["updated_at"] = today
    payload = {
        "schema": "fact_card/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "cards": cards,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[fact-cards] {len(cards)} 张事实卡 -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
