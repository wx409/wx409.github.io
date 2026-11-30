#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_by_dateshow.py —— 按「日期 + 曲名」精确补歌（标题必须带日期，防配错）

规则（这是被错配教训换来的）：
  1 query: 王晰 <YYYYMMDD> <曲名> / 王晰 <城市> <YYYY> <曲名>
  2 候选标题必须 **含日期数字**（20191103）或（城市+年份），否则丢弃
  3 排除 混剪/合集/反应/翻唱他人/五巡等其它巡次标记
  4 取最高音轨，落 <巡次>/<日期_城市>/[B站-<UP>]补_<曲名>.flac

用法：
  python -X utf8 project_b/fetch_by_dateshow.py --date 20191103 --city 上海 --tour 一巡
"""
from __future__ import annotations

import argparse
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
REJECT = ("混剪", "合集", "反应", "周深", "傲日其愣", "五巡", "四巡", "三巡", "六巡", "二巡",
          "混音师", "录音室", "翻唱他人", "cover by", "音乐节")


def search(kw, h, pages=2):
    out = []
    for pn in range(1, pages + 1):
        q = urllib.parse.quote(kw)
        j = AB.get(f"https://api.bilibili.com/x/web-interface/search/type?search_type=video"
                   f"&keyword={q}&order=click&page={pn}", h)
        res = ((j or {}).get("data") or {}).get("result") or []
        if not res:
            break
        for v in res:
            t = re.sub(r"<[^>]+>", "", v.get("title") or "")
            out.append({"bv": v.get("bvid"), "title": t, "up": v.get("author") or "B站",
                        "play": v.get("play") or 0})
        time.sleep(1.2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True, help="YYYYMMDD")
    ap.add_argument("--city", required=True)
    ap.add_argument("--tour", required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    from openpyxl import load_workbook
    import json
    cov = json.loads((ROOT / "data" / "song_coverage_status.json").read_text(encoding="utf-8"))
    songs = [m["song"] for m in cov["missing"] if m["date"] == args.date and m["city"] == args.city]
    if args.limit:
        songs = songs[: args.limit]
    if not songs:
        print("该场无缺口"); return 0
    print(f"{args.date} {args.city} 缺口 {len(songs)} 首")

    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    h = AB.headers()
    year = args.date[:4]
    got = 0
    for song in songs:
        cands = []
        for kw in (f"王晰 {args.date} {song}", f"王晰 {args.city} {year} {song}", f"王晰 {song} {args.city} {year}"):
            for it in search(kw, h):
                t = it["title"]
                if any(x in t for x in REJECT):
                    continue
                if args.date not in t and not (args.city in t and year in t):
                    continue
                if re.sub(r"[\s_\-（）()《》「」]+", "", song) not in re.sub(r"[\s_\-（）()《》「」]+", "", t):
                    continue
                cands.append(it)
            if cands:
                break
        if not cands:
            print(f"  {song}: 无合格候选（标题须含 {args.date}）")
            continue
        cands.sort(key=lambda x: -x["play"])
        it = cands[0]
        q = AB.streams(it["bv"], h)
        if not q or not q.get("a_url"):
            continue
        d = AB.AUD_ROOT / args.tour / f"{args.date}_{args.city}"
        d.mkdir(parents=True, exist_ok=True)
        dst = d / f"[B站-{BAD.sub('_', it['up'])[:14]}]补_{BAD.sub('_', song)}.flac"
        if dst.exists():
            continue
        tmp = AB.STAGE / f"{it['bv']}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("  下载失败", song, e); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        ws.append([args.tour, args.date, args.city, f"B站-{it['up']}",
                   f'A(B站 {q.get("a_kbps")}kbps)', dst.name, str(dst),
                   f"https://www.bilibili.com/video/{it['bv']}",
                   round(dst.stat().st_size / 1048576, 1), "flac", "", "", None, q.get("dur"), it["bv"],
                   f"按日期精确补（标题含 {args.date}）；播放 {it['play']}"])
        wb.save(ROOT / "data" / "最优音频清单.xlsx")
        got += 1
        print(f"  ✓ {song} ← {it['bv']} {q.get('a_kbps')}kbps | {it['title'][:44]}")
    print(f"\n补到 {got} 首")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
