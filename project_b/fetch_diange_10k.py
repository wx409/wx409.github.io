#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_diange_10k.py —— 收全「B站播放 ≥ 1 万」的点歌视频

规则：
  1 搜索多组关键词，按播放量取前若干页
  2 只要点歌相关（标题含「点歌」或「点歌part」），播放 ≥ 阈值
  3 排除反应/混剪/合集他人/其他歌手主导
  4 能解析出日期+城市的 → <巡次>/<日期_城市>/；解析不出的 → 未标注/高播放点歌/
  5 同一 BV 只下一次；音频取最高码率

用法：
  python -X utf8 project_b/fetch_diange_10k.py --min-play 10000
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"
BAD = re.compile(r'[\\/:*?"<>|]')
CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆",
          "长沙", "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨",
          "海口", "珠海", "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南",
          "福州", "南昌", "贵阳", "兰州", "大连")
REJECT = ("反应", "reaction", "混剪", "周深", "傲日其愣", "合集", "翻唱他人", "教学", "reaction")
TOUR_RANGE = [("一巡", 20190101, 20200131), ("二巡", 20200901, 20210331),
              ("三巡", 20210601, 20230630), ("四巡", 20231001, 20240630),
              ("五巡", 20240901, 20260228), ("六巡", 20260401, 20261231)]


def search(kw, h, pages=3):
    out = []
    for pn in range(1, pages + 1):
        q = urllib.parse.quote(kw)
        j = AB.get(f"https://api.bilibili.com/x/web-interface/search/type?search_type=video"
                   f"&keyword={q}&order=click&page={pn}", h)
        res = ((j or {}).get("data") or {}).get("result") or []
        if not res:
            break
        for v in res:
            out.append({"bv": v.get("bvid"), "title": re.sub(r"<[^>]+>", "", v.get("title") or ""),
                        "play": v.get("play") or 0, "up": v.get("author") or "B站",
                        "dur": v.get("duration")})
        time.sleep(1.2)
    return out


def parse_place(title: str):
    m = re.search(r"(20\d{2})[.\-/]?(\d{2})[.\-/]?(\d{2})", title)
    d8 = ""
    if m:
        d8 = m.group(1) + m.group(2) + m.group(3)
    else:
        m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)", title)
        if m and 19 <= int(m.group(1)) <= 26:
            d8 = "20" + m.group(0)
    city = next((c for c in CITIES if c in title), "")
    tour = ""
    for t, lo, hi in TOUR_RANGE:
        if d8 and lo <= int(d8) <= hi:
            tour = t
            break
    if not tour:
        for t in ("一二三四五六", "一巡", "二巡", "三巡", "四巡", "五巡", "六巡"):
            pass
        for t in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡"):
            if t in title:
                tour = t
                break
    return tour, d8, city


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-play", type=int, default=10000)
    ap.add_argument("--max", type=int, default=40)
    args = ap.parse_args()

    h = AB.headers()
    seen = {}
    for kw in ("王晰 点歌", "王晰 点歌part", "王晰 点歌 现场", "王晰 清唱 点歌",
               "王晰 敕勒歌", "王晰 青藏高原", "王晰 点歌合集"):
        for it in search(kw, h, 3):
            if it["bv"] and it["bv"] not in seen:
                seen[it["bv"]] = it
        print(f"  搜素「{kw}」累计 {len(seen)} 条", flush=True)

    pool = [v for v in seen.values()
            if v["play"] >= args.min_play and "点歌" in v["title"]
            and not any(x in v["title"] for x in REJECT)]
    pool.sort(key=lambda v: -v["play"])
    pool = pool[: args.max]
    print(f"≥{args.min_play} 播放且为点歌的候选 {len(pool)} 条", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    have = {str(r[ws[cols.index("原始路径")]-1] or "") for r in []}
    have = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        have.add(str(row[cols.index("原始路径")] or ""))
    got = 0
    for it in pool:
        bv = it["bv"]
        if any(bv in x for x in have):
            continue
        tour, d8, city = parse_place(it["title"])
        if tour and d8 and city:
            d = AB.AUD_ROOT / tour / f"{d8}_{city}"
        else:
            d = AB.AUD_ROOT / "未标注" / "高播放点歌"
        d.mkdir(parents=True, exist_ok=True)
        songs = re.findall(r"【([^】]{2,18})】", it["title"])
        label = "+".join(songs[:3]) if songs else "点歌"
        if not label.strip("+"):
            label = "点歌"
        dst = d / f"[B站-{BAD.sub('_', it['up'])[:14]}]点歌_{BAD.sub('_', label)[:40]}.flac"
        if dst.exists():
            continue
        q = AB.streams(bv, h)
        if not q or not q.get("a_url"):
            continue
        tmp = AB.STAGE / f"{bv}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=240) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("  下载失败", bv, e); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        ws.append([tour or "未标注", d8 or "", city or "城市未知", f"B站-{it['up']}",
                   f'A(B站 {q.get("a_kbps")}kbps)', dst.name, str(dst),
                   f"https://www.bilibili.com/video/{bv}",
                   round(dst.stat().st_size / 1048576, 1), "flac", "", "", None, q.get("dur"), bv,
                   f"高播放点歌（{it['play']:,} 播放）：{it['title'][:40]}"])
        wb.save(ROOT / "data" / "最优音频清单.xlsx")
        got += 1
        print(f"  ✓ {it['play']:>7,} {bv} → {(tour or '未标注')}/{d8}_{city or '未知'} | {it['title'][:40]}", flush=True)
    print(f"\n共收 {got} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
