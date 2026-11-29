#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""suspect_unperformed2.py —— 用「整场分P 的页面标题」核对歌单，找出疑似未唱

方法（用户 2026-11-29）：
  对每场，收集我们入库过的**多P投投稿**（原始路径带 ?p=），
  拉取这些投稿的全部分P名，拼成一个"实际演唱集合"，
  再拿歌单曲目去比对：歌单里有、但所有分P 里都没有的 → 疑似未唱。

比数文件名可靠得多：分P 名就是当期实际曲目。
输出：data/疑似未唱.md / .json
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))


def norm(s):
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/？！!?]+", "", str(s or "")).lower()


def main():
    from openpyxl import load_workbook
    wb = load_workbook(DATA / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    # 每场 -> 多P 投稿 BV 集合
    per_show_bv = defaultdict(set)
    for r in ws.iter_rows(min_row=2, values_only=True):
        raw = str(r[idx["原始路径"]] or "")
        m = re.search(r"(BV[0-9A-Za-z]+)\?p=", raw)
        if not m:
            continue
        tour = str(r[idx["巡次"]] or "")
        d8 = re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8]
        city = str(r[idx["城市"]] or "")
        if tour and d8 and city:
            per_show_bv[(tour, d8, city)].add(m.group(1))

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = defaultdict(list)
    for m in cov["missing"]:
        miss[(m["tour"], m["date"], m["city"])].append(m["song"])

    h = AB.headers()
    rows = []
    for (tour, d8, city), bvs in sorted(per_show_bv.items()):
        if (tour, d8, city) not in miss:
            continue
        parts = []
        for bv in bvs:
            j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
            for p in (((j or {}).get("data") or {}).get("pages") or []):
                parts.append(str(p.get("part") or ""))
        blob = norm("".join(parts))
        still = [s for s in miss[(tour, d8, city)] if norm(s) not in blob]
        rows.append({"tour": tour, "date": d8, "city": city, "multiP": len(bvs),
                     "parts": len(parts), "missing": miss[(tour, d8, city)],
                     "still": still, "suspect": bool(still) and len(bvs) >= 1})

    md = ["# 疑似未唱（依据：整场分P 的实际曲目）", "",
          "| 巡次 | 日期 | 城市 | 分P投稿数 | 分P总数 | 歌单缺 | 分P里也没有（疑似未唱） |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['tour']} | {r['date']} | {r['city']} | {r['multiP']} | {r['parts']} | "
                  f"{len(r['missing'])} | {'、'.join(r['still']) or '—'} |")
    (DATA / "疑似未唱.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "疑似未唱.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"有分P来源的缺口场次 {len(rows)}")
    for r in rows:
        print(f"  {r['tour']} {r['date']} {r['city']}: 分P {r['parts']} 个，分P里也没有 {len(r['still'])} 首 {r['still'][:4]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
