#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""weibo_gap_search.py —— 用微博补一巡缺口（关键词 + 日期邻近判定）

用户思路（2026-11-29）：微博有大量散落视频，搜「王晰 珍晰 <城市> <曲名>」，
再按发布日期判断是否属于该场次（演出后几天到几周，也可能是多年后补传）。

流程：
  1 读一巡缺口曲目（song_coverage_status.json）
  2 微博搜索 API（m.weibo.cn container）搜「王晰 <曲名>」，可加城市
  3 过滤：正文含曲名；正文/日期里有年份或城市与该场对上
  4 取微博里的视频直链 → 下载 → 抽 FLAC → 一巡/<日期_城市>/[微博-<作者>]<曲名>.flac
  5 登 Excel（来源=微博-<作者>，备注写「微博补录」）

用法：
  python -X utf8 project_b/weibo_gap_search.py --limit 8 --dry-run
  python -X utf8 project_b/weibo_gap_search.py --limit 8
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
FFMPEG = AB.FFMPEG
STAGE = AB.STAGE
AUD = AB.AUD_ROOT

COOKIE_FILE = Path(r"E:\wx\私有工具\weibo_cookies.txt")


def headers():
    ck = COOKIE_FILE.read_text(encoding="utf-8", errors="ignore").strip()
    ck = re.sub(r"^(Cookie:|cookie:)\s*", "", ck).replace("\n", "; ").strip()
    return {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
            "Cookie": ck, "Referer": "https://m.weibo.cn/"}


def search(q, h, page=1, timeout=30):
    url = ("https://m.weibo.cn/api/container/getIndex?containerid="
           + urllib.parse.quote(f"100103type=1&q={q}") + f"&page_type=searchall&page={page}")
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def parse_created(s):
    try:
        return datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y")
    except Exception:
        return None


def video_url(mb):
    pi = mb.get("page_info") or {}
    mi = pi.get("media_info") or {}
    for k in ("stream_url", "stream_url_hd", "mp4_720p_mp4", "mp4_hd_url", "mp4_sd_url"):
        if mi.get(k):
            return mi[k]
    for item in (mi.get("playback_list") or []):
        u = ((item.get("play_info") or {}).get("url"))
        if u:
            return u
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=6)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--pages", type=int, default=2)
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = [m for m in cov["missing"] if m["tour"] == "一巡"]
    if not miss:
        print("一巡无缺口"); return 0
    print(f"一巡缺口 {len(miss)} 首", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    h = headers()
    done = 0
    for m in miss:
        if done >= args.limit:
            break
        song, city, d8 = m["song"], m["city"].split("（")[0], m["date"]
        year = d8[:4]
        queries = [f"王晰 {song}", f"王晰 {city} {song}"]
        found = None
        for q in queries:
            for pn in range(1, args.pages + 1):
                try:
                    j = search(q, h, pn)
                except Exception as e:
                    print("  搜索失败", q, e, flush=True); break
                for c in ((j.get("data") or {}).get("cards") or []):
                    mb = c.get("mblog") or {}
                    if not mb:
                        continue
                    txt = re.sub(r"<[^>]+>", "", mb.get("text") or "")
                    if song not in txt:
                        continue
                    u = video_url(mb)
                    if not u:
                        continue
                    created = parse_created(mb.get("created_at") or "")
                    # 判定：正文/年份/城市 任一与场次对上
                    reason = ""
                    if year in txt or year in (mb.get("created_at") or ""):
                        reason = f"正文含年份 {year}"
                    elif city and city in txt:
                        reason = f"正文含城市 {city}"
                    elif created and abs((created.replace(tzinfo=None) - datetime.strptime(d8, "%Y%m%d")).days) <= 60:
                        reason = f"发布 {created:%Y-%m-%d} 邻近"
                    if not reason:
                        continue
                    found = {"url": u, "text": txt[:60], "author": (mb.get("user") or {}).get("screen_name") or "微博",
                             "created": str(created)[:10] if created else "", "reason": reason, "id": mb.get("id")}
                    break
                if found:
                    break
                time.sleep(2)
            if found:
                break
        if not found:
            print(f"  {d8} {city}《{song}》: 微博无合适视频", flush=True)
            continue
        print(f"  {d8} {city}《{song}》← @{found['author']} {found['created']}（{found['reason']}）", flush=True)
        if args.dry_run:
            done += 1
            continue
        dst_dir = AUD / "一巡" / f"{d8}_{city}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|]', "_", song)[:60]
        safe_author = re.sub(r'[\\/:*?"<>|]', '_', str(found['author']))[:16]
        dst = dst_dir / f"[微博-{safe_author}]{safe}.flac"
        tmpv = STAGE / f"weibo_{found['id']}.mp4"
        try:
            req = urllib.request.Request(found["url"], headers={"User-Agent": h["User-Agent"], "Referer": "https://m.weibo.cn/"})
            with urllib.request.urlopen(req, timeout=180) as r, tmpv.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("    下载失败", e, flush=True); continue
        rr = subprocess.run([str(FFMPEG), "-y", "-loglevel", "error", "-i", str(tmpv), "-vn", "-c:a", "flac", str(dst)],
                            capture_output=True)
        if rr.returncode != 0:
            print("    抽音轨失败", flush=True); continue
        row = {"巡次": "一巡", "日期": d8, "城市": city, "来源": f"微博-{found['author']}",
               "级别": "档案(微博补录)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://weibo.com/detail/{found['id']}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": "", "BV": "",
               "备注": "微博补录，音源为微博视频"}
        ws.append([row.get(k) for k in cols])
        wb.save(AB.XLSX)
        done += 1
        time.sleep(2)
    wb.save(AB.XLSX)
    print(f"\n微博补录 {done} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())