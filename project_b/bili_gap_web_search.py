#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_gap_web_search.py —— 逐曲 B站 网页搜索补缺口（按歌名+城市+正文判定）

针对仍有缺口的场次，对每首缺口曲目：
  query 依次用：王晰 <城市> <曲名> / 王晰 <巡演名> <城市> <曲名> / 王晰 <曲名> <城市>
  filter：标题或简介含曲名；标题含本城市（或至少不含别的城市）；排除混剪/跨场
  取最高音轨 → 入 <巡次>/<日期_城市>/[B站-<UP>]<曲名>.flac

用法：
  python -X utf8 project_b/bili_gap_web_search.py --city 广州 --tour 一巡 --limit 20
  python -X utf8 project_b/bili_gap_web_search.py --tour 五巡 --limit 10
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
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"
from ingest_filters import excluded  # noqa: E402

CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
          "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
          "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")
TOURWORD = {"一巡": ("Cherish", "珍晰", "一巡"), "二巡": ("歌颂", "二巡"), "三巡": ("图景", "三巡"),
            "四巡": ("肆益", "四巡"), "五巡": ("吾", "五巡"), "六巡": ("回", "六巡"), "签唱会": ("签唱",)}


def norm(s):
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/？！!?]+", "", str(s or "")).lower()


def search(kw, h, pages=2):
    out = []
    for pn in range(1, pages + 1):
        q = urllib.parse.quote(kw)
        url = (f"https://api.bilibili.com/x/web-interface/search/type?search_type=video"
               f"&keyword={q}&order=click&page={pn}")
        j = AB.get(url, h)
        res = ((j or {}).get("data") or {}).get("result") or []
        if not res:
            break
        for v in res:
            t = re.sub(r"<[^>]+>", "", v.get("title") or "").strip()
            desc = re.sub(r"<[^>]+>", "", v.get("description") or "").strip()
            out.append({"bv": v.get("bvid"), "title": t, "desc": desc, "up": v.get("author") or "B站"})
        time.sleep(1.5)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tour", default="一巡")
    ap.add_argument("--city", default="")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    gap = [m for m in cov["missing"] if m["tour"] == args.tour]
    if args.city:
        gap = [m for m in gap if m["city"].startswith(args.city)]
    print(f"{args.tour}{args.city} 缺口 {len(gap)} 首", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    h = AB.headers()
    got = 0
    for m in gap:
        if got >= args.limit:
            break
        song, city, d8 = m["song"], m["city"].split("（")[0], m["date"]
        words = TOURWORD.get(args.tour, ())
        queries = [f"王晰 {city} {song}", f"王晰 {d8[:4]} {city} {song}", f"王晰 {song} {city}"]
        if words:
            queries.insert(1, f"王晰 {words[0]} {city} {song}")
        picked = None
        for q in queries:
            for it in search(q, h):
                t = it["title"]; blob = norm(t + it["desc"])
                if not it["bv"] or norm(song) not in blob:
                    continue
                why = excluded(t)
                if why:
                    continue
                others = [c for c in CITIES if c in t and c != city]
                if others and city not in t:
                    continue
                picked = it
                break
            if picked:
                break
        if not picked:
            print(f"  {d8} {city}《{song}》: 无候选", flush=True)
            continue
        q2 = AB.streams(picked["bv"], h)
        if not q2 or not q2.get("a_url"):
            continue
        print(f"  {d8} {city}《{song}》← {picked['bv']} {q2.get('a_kbps')}kbps {picked['title'][:34]}", flush=True)
        if args.dry_run:
            got += 1
            continue
        dst_dir = AB.AUD_ROOT / args.tour / f"{d8}_{city}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        safe_song = re.sub(r'[\\/:*?"<>|]', "_", song)[:60]
        safe_up = re.sub(r'[\\/:*?"<>|]', '_', str(picked['up']))[:16]
        dst = dst_dir / f"[B站-{safe_up}]{safe_song}.flac"
        tmp = AB.STAGE / f"{picked['bv']}.m4a"
        try:
            req = urllib.request.Request(q2["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("    下载失败", e, flush=True); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        row = {"巡次": args.tour, "日期": d8, "城市": city, "来源": f"B站-{picked['up']}",
               "级别": f"A(B站 {q2.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{picked['bv']}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": q2.get("dur"), "BV": picked["bv"]}
        ws.append([row.get(k) for k in cols])
        wb.save(AB.XLSX)
        got += 1
        time.sleep(1)
    wb.save(AB.XLSX)
    print(f"\n补到 {got} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())