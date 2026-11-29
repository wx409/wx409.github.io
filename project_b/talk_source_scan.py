#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""talk_source_scan.py —— 扫描指定 UP 的空间，找出含 talk 分P 的投稿（talk 缺口的主要来源）

默认扫描「王晰的杂货铺」以及若干常传整场的 UP；对每个多P投稿检查分P名里是否含 talk，
并把标题里的巡次/日期/城市解析出来，生成可用来源清单。

输出：data/talk来源候选.md / .json
"""
from __future__ import annotations

import json
import re
import sys
import time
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
AU = load("au", str(ROOT / "project_b" / "bili_up_audit.py"))

SEED_BV = "BV1yWQMB8EoK"          # 王晰的杂货铺 的一条投稿，用来取 mid
MAX_PAGES = 6


def owner_mid(bv, h):
    j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
    return (((j or {}).get("data") or {}).get("owner") or {}).get("mid")


def parse(text):
    m = re.search(r"(20\d{2})[.\-年]?(\d{1,2})[.\-月]?(\d{1,2})", str(text))
    d8 = f"{m.group(1)}{int(m.group(2)):02d}{int(m.group(3)):02d}" if m else ""
    tour = next((t for t in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡") if t in str(text)), "")
    if not tour:
        if "Cherish" in text or "珍晰" in text:
            tour = "一巡"
        elif "图景" in text:
            tour = "三巡"
        elif "肆益" in text:
            tour = "四巡"
        elif "吾" in text:
            tour = "五巡"
        elif "沉响与长歌" in text or "「回」" in text:
            tour = "六巡"
        elif "歌颂" in text:
            tour = "二巡"
    city = ""
    for c in ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
              "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
              "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州"):
        if c in str(text):
            city = c
            break
    return tour, d8, city


def main():
    h = AB.headers()
    mid = owner_mid(SEED_BV, h)
    print(f"目标 UP mid = {mid}", flush=True)
    vids = AU.space(AB.DL, h, mid, MAX_PAGES)
    print(f"空间抓取 {len(vids)} 条投稿", flush=True)

    cands = []
    for v in vids:
        bv = v.get("bvid")
        title = v.get("title") or ""
        j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        pages = ((j or {}).get("data") or {}).get("pages") or []
        talks = [p.get("part") for p in pages if "talk" in str(p.get("part") or "").lower()]
        if not talks:
            continue
        tour, d8, city = parse(title)
        cands.append({"bv": bv, "title": title, "pages": len(pages), "talk_parts": talks[:6],
                      "talk_count": len(talks), "tour": tour, "date": d8, "city": city})
        print(f"  {bv} {title[:36]} | talk分P {len(talks)} | {tour} {d8} {city}", flush=True)
        time.sleep(2)

    (DATA / "talk来源候选.json").write_text(json.dumps(cands, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# talk 来源候选（含 talk 分P 的投稿）", "",
          f"> UP mid {mid}｜候选 {len(cands)} 条", "",
          "| BV | 巡次 | 日期 | 城市 | 分P | talk分P数 | 标题 |", "|---|---|---|---|---|---|---|"]
    for c in sorted(cands, key=lambda x: (-x["talk_count"])):
        md.append(f"| {c['bv']} | {c['tour']} | {c['date']} | {c['city']} | {c['pages']} | "
                  f"{c['talk_count']} | {c['title'][:44]} |")
    (DATA / "talk来源候选.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\n候选 {len(cands)} 条 → data/talk来源候选.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
