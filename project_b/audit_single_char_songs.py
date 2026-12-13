# -*- coding: utf-8 -*-
"""audit_single_char_songs.py —— 单字歌名（5 名 / 11 版本）全量回归

对照：
  A 大屏 load_performance_events：旧 len>=2 vs 新 len>=1
  B build_activity_master.split_songs：旧 len>=2 vs 新 len>=1
输出 data/graph/single_char_regression.json / .md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
TRACK = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")
ACT = Path(r"E:\wx\index_records\王晰演出活动.xlsx")


def parse_activity():
    df = pd.read_excel(ACT, sheet_name=0)
    rows = []
    for _, r in df.iterrows():
        name = str(r.get("演出名称", "") or "").strip()
        note = str(r.get("备注", "") or "")
        date = r.get("时间", None)
        if not name or pd.isna(date) or "延期" in note or "取消" in note:
            continue
        s = str(date).strip()
        m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", s)
        if m:
            d = "%04d-%02d-%02d" % tuple(int(x) for x in m.groups())
        else:
            d = pd.to_datetime(date, errors="coerce")
            if pd.isna(d):
                continue
            d = d.strftime("%Y-%m-%d")
        parts = re.split(r"[、，,;；/]+", str(r.get("演唱曲目", "") or ""))
        old, new = set(), set()
        for p in parts:
            p = p.strip().strip("。.，、,;； ")
            if not p:
                continue
            if len(p) >= 2:
                old.add(p)
            if len(p) >= 2 or p in {"夜", "盲", "你", "怂", "谁"}:
                new.add(p)
        rows.append({"date": d, "title": name, "city": str(r.get("地点", "") or ""),
                     "old": old, "new": new})
    return rows


def main() -> int:
    track = pd.read_excel(TRACK, sheet_name=0)
    singles = track[track["歌曲名称.1"].astype(str).str.strip().str.len() == 1]
    singles = singles[["歌曲名称", "歌曲名称.1", "状态", "ngrid_链接"]].copy()
    singles["mid"] = singles["ngrid_链接"].astype(str).str.extract(r"[?&]mid=([A-Za-z0-9]+)")[0]
    singles = singles.rename(columns={"歌曲名称": "name", "歌曲名称.1": "base", "状态": "status"})

    events = parse_activity()
    old_songs = set().union(*[e["old"] for e in events]) if events else set()
    new_songs = set().union(*[e["new"] for e in events]) if events else set()
    old_events = sum(1 for e in events if e["old"])
    new_events = sum(1 for e in events if e["new"])

    items = []
    for _, r in singles.iterrows():
        base = str(r["base"]).strip()
        hits = [e for e in events if base in e["new"]]
        dropped = [e for e in events if base in e["new"] and base not in e["old"]]
        items.append({
            "name": r["name"], "base": base, "mid": r["mid"], "status": r["status"],
            "activity_hits": [{"date": e["date"], "title": e["title"], "city": e["city"]} for e in hits],
            "old_dropped": [{"date": e["date"], "title": e["title"], "city": e["city"]} for e in dropped],
            "old_dropped_count": len(dropped),
        })

    b = json.loads((DATA / "activity_master.json").read_text(encoding="utf-8"))
    b_songs = set()
    b_hits = {str(r["base"]): [] for _, r in singles.iterrows()}
    for row in b.get("rows", []):
        for s in row.get("songs") or []:
            b_songs.add(s)
            if s in b_hits:
                b_hits[s].append({"date": row.get("date"), "title": row.get("title")})
    for it in items:
        it["b_activity_hits"] = b_hits.get(it["base"], [])

    result = {
        "source_tracking": TRACK.name,
        "source_activity": ACT.name,
        "single_items": len(singles),
        "single_names": len(set(singles["base"])),
        "A_events_old": old_events, "A_events_new": new_events,
        "A_songs_old": len(old_songs), "A_songs_new": len(new_songs),
        "B_n_with_songs": b.get("n_with_songs"),
        "B_songs": len(b.get("song_event_counts") or b_songs),
        "items": items,
    }
    (DATA / "graph" / "single_char_regression.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# 单字歌名全量回归（5 名 / 11 版本）", "",
          f"> A 事件 {old_events} → {new_events}｜A 曲目 {len(old_songs)} → {len(new_songs)}；"
          f"B 带曲目事件 {b.get('n_with_songs')}｜B 曲目 {len(b.get('song_event_counts') or b_songs)}", "",
          "| 歌名 | mid | 状态 | A 命中活动 | 旧规则丢掉 |",
          "|---|---|---|---:|---:|"]
    for it in items:
        md.append(f"| {it['name']} | `{it['mid']}` | {it['status']} | {len(it['activity_hits'])} | {it['old_dropped_count']} |")
    md += ["", "## 明细", ""]
    for it in items:
        md.append(f"### {it['name']}（{it['mid']}）")
        if not it["activity_hits"]:
            md.append("- A 活动表无命中（该曲只在曲库/其他链路）")
        for h in it["activity_hits"]:
            flag = " **旧规则丢掉**" if h in it["old_dropped"] else ""
            md.append(f"- {h['date']} {h['title']}（{h['city']}）{flag}")
        if it["b_activity_hits"]:
            md.append(f"- B activity_master 命中 {len(it['b_activity_hits'])} 场")
        md.append("")
    (DATA / "graph" / "single_char_regression.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"单字 {len(singles)} 版本 / {len(set(singles['base']))} 名")
    print(f"A 事件 {old_events} -> {new_events}；A 曲目 {len(old_songs)} -> {len(new_songs)}")
    print(f"B 带曲目事件 {b.get('n_with_songs')}；B 曲目 {len(b.get('song_event_counts') or b_songs)}")
    for it in items:
        print(f"  {it['name']}: A命中 {len(it['activity_hits'])}，旧丢掉 {it['old_dropped_count']}，B命中 {len(it['b_activity_hits'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
