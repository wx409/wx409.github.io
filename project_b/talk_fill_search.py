#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""talk_fill_search.py —— 按「城市 + talk」搜索补 talk（二巡到六巡优先，一巡随缘）

用户口径（2026-11-29）：一巡 talk 随缘；二巡到六巡要补齐。

流程：
  1 读 data/talk覆盖.json，取出无 talk 的场次
  2 每个场次搜：王晰 <城市> talk / 王晰 <城市> talk点歌 / 王晰 <巡次名> <城市> talk
  3 过滤：标题含王晰 + talk/点歌 + 城市；日期核对（标题日期 或 投稿时间 ±120 天）
  4 取最高音轨 → FLAC → <巡次>/<日期_城市>/[B站-<UP>]talk_<城市>.flac → 登 Excel
用法：
  python -X utf8 project_b/talk_fill_search.py --tours 二巡,四巡 --limit 15
  python -X utf8 project_b/talk_fill_search.py --tours 一巡 --limit 5     # 随缘
"""
from __future__ import annotations

import argparse
import json
sys_path_ok = True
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
from xlsx_safe import save_xlsx  # noqa: E402


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"
AUD = AB.AUD_ROOT
STAGE = AB.STAGE
TOURWORD = {"一巡": "Cherish珍晰", "二巡": "二巡", "三巡": "图景", "四巡": "肆益", "五巡": "吾", "六巡": "沉响与长歌"}


def search(kw, h):
    q = urllib.parse.quote(kw)
    url = f"https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword={q}&order=click"
    j = AB.get(url, h)
    out = []
    for v in (((j or {}).get("data") or {}).get("result") or []):
        t = re.sub(r"<[^>]+>", "", v.get("title") or "").strip()
        out.append({"bv": v.get("bvid"), "title": t, "up": v.get("author") or "B站"})
    return out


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
        return td == d8, f"标题 {td}"
    j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
    pub = ((j or {}).get("data") or {}).get("pubdate") or 0
    if not pub:
        return False, "无日期"
    pdt = datetime.fromtimestamp(pub)
    delta = abs((pdt - datetime.strptime(d8, "%Y%m%d")).days)
    return delta <= tol, f"投稿 {pdt:%Y-%m-%d} 差 {delta} 天"


def owner_of(bv, h):
    j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
    return ((j or {}).get("data") or {}).get("owner", {}).get("name") or "B站"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tours", default="二巡,三巡,四巡,五巡,六巡")
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    tours = [x.strip() for x in args.tours.split(",") if x.strip()]

    rows = json.loads((DATA / "talk覆盖.json").read_text(encoding="utf-8"))
    miss = [r for r in rows if not r["has_talk"] and r["tour"] in tours]
    print(f"待补 talk 场次 {len(miss)}（{','.join(tours)}）", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    have_bv = {str(r[idx["BV"]] or "") for r in ws.iter_rows(min_row=2, values_only=True)}

    h = AB.headers()
    done = 0
    for r in miss:
        if done >= args.limit:
            break
        tour, d8, city = r["tour"], r["date"], r["city"]
        words = TOURWORD.get(tour, tour)
        cands, seen = [], set()
        for kw in (f"王晰 {city} talk", f"王晰 {city} talk点歌", f"王晰 {words} {city} talk"):
            for c in search(kw, h):
                if not c["bv"] or c["bv"] in seen or c["bv"] in have_bv:
                    continue
                t = c["title"]
                if "王晰" not in t or city not in t:
                    continue
                if "talk" not in t.lower() and "点歌" not in t:
                    continue
                # 排除非巡演场次（签唱会/音乐节/商演/发布会），避免张冠李戴
                if any(w in t for w in ("签唱会", "音乐节", "商演", "发布会", "见面会", "路演")):
                    continue
                seen.add(c["bv"]); cands.append(c)
            time.sleep(2)
            if cands:
                break
        picked = None
        for c in cands:
            ok, why = verify(c["bv"], c["title"], d8, h)
            if ok:
                picked = c
                print(f"  {tour} {d8} {city} ← {c['bv']}（{why}）{c['title'][:40]}", flush=True)
                break
        if not picked:
            print(f"  {tour} {d8} {city}: 无合格候选", flush=True)
            continue
        q = AB.streams(picked["bv"], h)
        if not q or not q.get("a_url"):
            continue
        print(f"     音轨 {q.get('a_kbps')}kbps {q.get('dur')}s", flush=True)
        if args.dry_run:
            done += 1
            continue
        dst_dir = AUD / tour / f"{d8}_{city}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"[B站-{owner_of(picked['bv'], h)}]talk_{city}.flac"
        tmp = STAGE / f"{picked['bv']}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as f:
                while True:
                    b = resp.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("     下载失败", e, flush=True); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp), "-vn", "-c:a", "flac", str(dst)],
                            capture_output=True)
        if rr.returncode != 0:
            continue
        pr = subprocess.run([str(AB.FFPROBE), "-v", "quiet", "-show_streams", "-select_streams", "a:0",
                             "-of", "json", str(dst)], capture_output=True, text=True)
        try:
            a = (json.loads(pr.stdout or "{}").get("streams") or [{}])[0]
        except Exception:
            a = {}
        row = {"巡次": tour, "日期": d8, "城市": city, "来源": f"B站-{owner_of(picked['bv'], h)}",
               "级别": f"A(B站 talk {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{picked['bv']}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": a.get("sample_rate"), "位深": a.get("bits_per_raw_sample"),
               "码率kbps": round(int(a.get("bit_rate") or 0) / 1000) or None,
               "时长秒": q.get("dur"), "BV": picked["bv"]}
        ws.append([row.get(c) for c in cols])
        wb.save(AB.XLSX)
        done += 1
        time.sleep(1)
    wb.save(AB.XLSX)
    print(f"\n补 talk {done} 条", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())