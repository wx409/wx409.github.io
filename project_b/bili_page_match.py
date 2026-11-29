#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_page_match.py —— 用「分P名」匹配缺口曲目（标题里没有曲名也能找到）

之前漏掉的一大类：UP 主把整场切成多个 P，P 名就是曲名，但**总标题只写城市/日期**。
按标题匹配永远找不到，按分P名就能精准命中。

流程：
  1 遍历候选投稿（temp/up_missing.json，或 --bvs 文件）
  2 取 view → pages；只有 1P 的跳过（标题匹配已做过）
  3 每个 P 名归一化后与缺口曲目比对
  4 命中且日期核对通过 → 直接抓该 P 的音轨（cid）→ FLAC → 登 Excel

用法：
  python -X utf8 project_b/bili_page_match.py --tour-filter 一巡 --limit 40
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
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


def norm(s):
    return re.sub(r"[\s，,。、·・\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def title_date(text):
    for pat in (r"(20\d{2})(\d{2})(\d{2})", r"(20\d{2})[.\-_/年](\d{1,2})[.\-_/月](\d{1,2})"):
        for m in re.finditer(pat, str(text)):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 2000 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y}{mo:02d}{d:02d}"
    return ""


def verify(bv, title, d8, h, tol=120):
    td = title_date(title)
    if td:
        return td == d8
    j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
    pub = ((j or {}).get("data") or {}).get("pubdate") or 0
    if not pub:
        return False
    delta = abs((datetime.fromtimestamp(pub) - datetime.strptime(d8, "%Y%m%d")).days)
    return delta <= tol


def audio_of(bv, cid, h):
    j = AB.get(f"https://api.bilibili.com/x/player/playurl?bvid={bv}&cid={cid}&qn=127&fnval=4048&fourk=1", h)
    dash = ((j or {}).get("data") or {}).get("dash") or {}
    pool = []
    if dash.get("flac") and dash["flac"].get("audio"):
        pool.append(dash["flac"]["audio"])
    if dash.get("dolby"):
        pool += dash["dolby"].get("audio") or []
    pool += dash.get("audio") or []
    if not pool:
        return None
    best = max(pool, key=lambda a: int(a.get("bandwidth") or 0))
    return {"url": best.get("baseUrl") or best.get("base_url"),
            "kbps": round(int(best.get("bandwidth") or 0) / 1000)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tour-filter", default="一巡")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = [m for m in cov["missing"] if m["tour"] == args.tour_filter]
    if not miss:
        print("无缺口"); return 0
    # 按 (日期, 城市) 归组
    from collections import defaultdict
    by_show = defaultdict(list)
    for m in miss:
        by_show[(m["date"], m["city"].split("（")[0])].append(m["song"])

    cands = json.loads((ROOT / "temp" / "up_missing.json").read_text(encoding="utf-8"))["missing"]
    cands = [c for c in cands if "王晰" in (c.get("title") or "")]
    print(f"缺口 {len(miss)} 首 / {len(by_show)} 场；候选投稿 {len(cands)}", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    h = AB.headers()
    hits = 0
    for c in cands:
        if hits >= args.limit:
            break
        bv, title = c["bv"], c.get("title") or ""
        j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        d = (j or {}).get("data") or {}
        pages = d.get("pages") or []
        if len(pages) < 2:
            continue
        owner = (d.get("owner") or {}).get("name") or "B站"
        for p in pages:
            part = p.get("part") or ""
            pn = norm(part)
            if len(pn) < 2:
                continue
            for (d8, city), songs in by_show.items():
                if city and city not in title and city not in part:
                    continue
                match = next((s for s in songs if norm(s) == pn or (len(pn) >= 3 and pn in norm(s))), None)
                if not match:
                    continue
                if not verify(bv, title, d8, h):
                    continue
                q = audio_of(bv, p.get("cid"), h)
                if not q:
                    break
                print(f"  {d8} {city}《{match}》← {bv} P{p.get('page')} {part[:30]} {q['kbps']}kbps", flush=True)
                if args.dry_run:
                    hits += 1
                    break
                dst_dir = AB.AUD_ROOT / args.tour_filter / f"{d8}_{city}"
                dst_dir.mkdir(parents=True, exist_ok=True)
                safe_owner = re.sub(r'[\\/:*?"<>|]', '_', str(owner))[:20]
                safe_part = re.sub(r'[\\/:*?"<>|]', '_', str(part))[:70]
                dst = dst_dir / f"[B站-{safe_owner}]{safe_part}.flac"
                tmp = AB.STAGE / f"{bv}_P{p.get('page')}.m4a"
                try:
                    req = urllib.request.Request(q["url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
                    with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                        while True:
                            b = r.read(1 << 20)
                            if not b:
                                break
                            f.write(b)
                except Exception as e:
                    print("    下载失败", e, flush=True); break
                rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp), "-vn", "-c:a", "flac", str(dst)],
                                    capture_output=True)
                if rr.returncode != 0:
                    break
                row = {"巡次": args.tour_filter, "日期": d8, "城市": city, "来源": f"B站-{owner}",
                       "级别": f"A(B站分P {q['kbps']}kbps)", "文件名": dst.name, "目标路径": str(dst),
                       "原始路径": f"https://www.bilibili.com/video/{bv}?p={p.get('page')}",
                       "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
                       "采样率": "", "位深": "", "码率kbps": None, "时长秒": p.get("duration"), "BV": bv}
                ws.append([row.get(k) for k in cols])
                wb.save(AB.XLSX)
                hits += 1
                songs.remove(match)
                break
        time.sleep(2)
    wb.save(AB.XLSX)
    print(f"\n按分P名命中 {hits} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())