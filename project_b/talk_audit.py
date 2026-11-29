#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""talk_audit.py —— talk（现场串词/互动）覆盖统计 + 缺口清单

统计口径：
  有 talk = 该场次在「最优音频」里有文件名含 talk 的音频，或在「现场talk」目录有转写

输出：
  data/talk覆盖.md / .json：每场有无 talk、来源、时长、是否有转写
  并列出「无 talk」的场次，附候选来源（指定 UP 空间里带 talk 的分P）
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
AUD = Path(r"E:\wx\王晰巡演_最优音频")
TALK_TXT = Path(r"E:\wx\论文素材_王晰作传\现场talk")
TALK_SRC = Path(r"E:\wx\论文素材_王晰作传\音域分析\场次音频")
TOURS = ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会")
SPACES = {"王晰的杂货铺": None}   # mid 运行时解析


def main():
    from openpyxl import load_workbook
    wb = load_workbook(DATA / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    talk = defaultdict(list)
    for r in ws.iter_rows(min_row=2, values_only=True):
        name = str(r[idx["文件名"]] or "")
        if "talk" not in name.lower():
            continue
        tour = str(r[idx["巡次"]] or "")
        d8 = re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8]
        city = str(r[idx["城市"]] or "")
        talk[(tour, d8, city)].append({"name": name, "kbps": r[idx["码率kbps"]],
                                       "dur": r[idx["时长秒"]], "src": str(r[idx["来源"]] or "")})

    # 场次音频里的 talk wav（按目录名里的日期归属）
    src_dates = defaultdict(int)
    if TALK_SRC.exists():
        for d in TALK_SRC.glob("*talk*"):
            m = re.search(r"(20\d{2})(\d{2})(\d{2})", d.name)
            if m:
                src_dates[m.group(0)] += 1

    txt = defaultdict(int)
    if TALK_TXT.exists():
        for p in TALK_TXT.rglob("*.txt"):
            m = re.search(r"(20\d{2})(\d{2})(\d{2})", str(p))
            if m:
                txt[m.group(0)] += 1

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    rows, seen = [], set()
    for m in cov.get("missing") or []:
        seen.add((m["tour"], m["date"], m["city"]))
    # 用长表场次全集：从 coverage_index 读
    ci = json.loads((DATA / "coverage_index.json").read_text(encoding="utf-8"))
    shows = [(s.get("tour") or "", (s.get("date") or "").replace("-", ""), s.get("city") or "")
             for s in ci.get("shows") or [] if (s.get("tour") or "") in TOURS]

    for tour, d8, city in shows:
        items = talk.get((tour, d8, city), [])
        if not items and src_dates.get(d8):
            items = [{"name": f"场次音频 talk wav x{src_dates[d8]}", "dur": 0, "kbps": None}]
        has_any = bool(items) or bool(txt.get(d8))
        rows.append({"tour": tour, "date": d8, "city": city,
                     "has_talk": has_any, "files": len(items),
                     "minutes": round(sum(float(i["dur"] or 0) for i in items) / 60, 1),
                     "transcribed": txt.get(d8, 0),
                     "sample": items[0]["name"][:60] if items else ""})

    have = [r for r in rows if r["has_talk"]]
    miss = [r for r in rows if not r["has_talk"]]
    md = ["# talk 覆盖统计", "",
          f"> 场次 {len(rows)}｜有 talk {len(have)}｜无 talk {len(miss)}", "",
          "| 巡次 | 日期 | 城市 | talk 文件 | 时长(分) | 转写 |", "|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['tour']} | {r['date']} | {r['city']} | {'✅ ' + str(r['files']) if r['has_talk'] else '—'} | "
                  f"{r['minutes'] if r['has_talk'] else ''} | {r['transcribed'] or ''} |")
    md += ["", "## 无 talk 的场次", ""]
    for r in miss:
        md.append(f"- {r['tour']} {r['date']} {r['city']}")
    (DATA / "talk覆盖.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "talk覆盖.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"场次 {len(rows)}｜有 talk {len(have)}｜无 talk {len(miss)}")
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["tour"]][0] += 1
        if r["has_talk"]:
            by[r["tour"]][1] += 1
    for t in TOURS:
        if by[t][0]:
            print(f"  {t}: {by[t][1]}/{by[t][0]} 有 talk")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
