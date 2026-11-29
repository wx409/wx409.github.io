#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_target_fetch.py —— 按「UP 空间关键词」或「收藏夹」定向抓缺口曲目

场景（用户 2026-11-29）：
  - 某 UP 主补档了一巡某场（如 厦门/大连），用空间内关键词搜索更快
  - 还有两个收藏夹专门收集缺失曲目

两种模式：
  --space-mid 417218821 --keyword 厦门 --tour 一巡 --date 20191221 --city 厦门
  --fav 4783517554 --tour 一巡 --date 20191221 --city 厦门
  （--date/--city 缺省时按标题解析）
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
AU = load("au", str(ROOT / "project_b" / "bili_up_audit.py"))
AB.VIDEO_POLICY = "none"
CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
          "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
          "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")


def norm(s):
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def space_kw(mid, kw, h, pages=2):
    out = []
    for pn in range(1, pages + 1):
        try:
            mk = AU._wbi_mixin(AB.DL)
            q = AU._wbi_sign({"mid": mid, "keyword": kw, "ps": 50, "pn": pn, "order": "pubdate"}, mk)
            j = AB.get(f"https://api.bilibili.com/x/space/wbi/arc/search?{q}", h)
        except Exception as e:
            print("  wbi 失败", e, flush=True); break
        vl = ((j or {}).get("data") or {}).get("list") or {}
        vl = vl.get("vlist") or []
        if not vl:
            break
        out += vl
        time.sleep(2)
    return out


def fav_items(fid, h, pages=3):
    out = []
    for pn in range(1, pages + 1):
        url = (f"https://api.bilibili.com/x/v3/fav/resource/list?media_id={fid}"
               f"&platform=web&ps=20&pn={pn}&keyword=&order=mtime&type=0&tid=0")
        j = AB.get(url, h)
        medias = ((j or {}).get("data") or {}).get("medias") or []
        if not medias:
            break
        for m in medias:
            out.append({"bvid": m.get("bvid"), "title": m.get("title") or "",
                        "author": (m.get("upper") or {}).get("name") or "B站"})
        time.sleep(2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--space-mid", default="")
    ap.add_argument("--keyword", default="")
    ap.add_argument("--fav", default="")
    ap.add_argument("--tour", default="一巡")
    ap.add_argument("--date", default="")
    ap.add_argument("--city", default="")
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    need = [m for m in cov["missing"] if m["tour"] == args.tour]
    if args.date:
        need = [m for m in need if m["date"] == args.date]
    if args.city:
        need = [m for m in need if m["city"].startswith(args.city)]
    print(f"目标缺口 {len(need)} 首", flush=True)
    if not need:
        return 0

    h = AB.headers()
    if args.space_mid:
        vids = space_kw(args.space_mid, args.keyword, h)
        print(f"空间关键词「{args.keyword}」命中 {len(vids)} 条", flush=True)
        items = [{"bvid": v.get("bvid"), "title": v.get("title") or "", "author": args.space_mid} for v in vids]
    elif args.fav:
        items = fav_items(args.fav, h)
        print(f"收藏夹 {args.fav} 共 {len(items)} 条", flush=True)
    else:
        print("需要 --space-mid 或 --fav"); return 1

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    got = 0
    for it in items:
        if got >= args.limit:
            break
        bv, title = it["bvid"], it["title"]
        if not bv:
            continue
        t = norm(title)
        for m in list(need):
            sk = norm(m["song"])
            if not sk or sk not in t:
                continue
            # 城市校验：标题含本场城市，或至少没有别的城市
            city = m["city"].split("（")[0]
            others = [c for c in CITIES if c in title and c != city]
            if others and city not in title:
                continue
            q = AB.streams(bv, h)
            if not q or not q.get("a_url"):
                continue
            print(f"  {m['date']} {city}《{m['song']}》← {bv} {q.get('a_kbps')}kbps {str(it.get('author'))[:12]}", flush=True)
            if args.dry_run:
                got += 1
                need.remove(m)
                break
            dst_dir = AB.AUD_ROOT / args.tour / f"{m['date']}_{city}"
            dst_dir.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r'[\\/:*?"<>|]', "_", str(it.get("author") or "B站"))[:16]
            safe_song = re.sub(r'[\\/:*?"<>|]', '_', str(m['song']))
            dst = dst_dir / f"[B站-{safe}]{safe_song}.flac"
            tmp = AB.STAGE / f"{bv}.m4a"
            try:
                req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
                with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
            except Exception as e:
                print("    下载失败", e, flush=True); break
            rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                                 "-vn", "-c:a", "flac", str(dst)], capture_output=True)
            if rr.returncode != 0:
                break
            row = {"巡次": args.tour, "日期": m["date"], "城市": city,
                   "来源": f"B站-{it.get('author')}", "级别": f"A(B站 {q.get('a_kbps')}kbps)",
                   "文件名": dst.name, "目标路径": str(dst),
                   "原始路径": f"https://www.bilibili.com/video/{bv}",
                   "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
                   "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv}
            ws.append([row.get(c) for c in cols])
            wb.save(AB.XLSX)
            got += 1
            need.remove(m)
            break
        time.sleep(1)
    wb.save(AB.XLSX)
    print(f"\n定向补到 {got} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())