#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""last_two.py —— 补最后两个缺口 + 上海 20250501 签唱会"""
from __future__ import annotations

import json
import re
import subprocess
import sys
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


def fetch_one(bv, song, tour, d8, city, h, ws, cols, idx):
    q = AB.streams(bv, h)
    if not q or not q.get("a_url"):
        print("  无音轨", bv)
        return False
    d = AB.AUD_ROOT / tour / f"{d8}_{city}"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"[B站-高码率]{BAD.sub('_', song)}.flac"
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
        print("  下载失败", e)
        return False
    rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                         "-vn", "-c:a", "flac", str(dst)], capture_output=True)
    if rr.returncode != 0:
        return False
    row = {"巡次": tour, "日期": d8, "城市": city, "来源": "B站-高码率",
           "级别": f"A(B站 {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
           "原始路径": f"https://www.bilibili.com/video/{bv}",
           "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
           "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv}
    ws.append([row.get(c) for c in cols])
    print(f"  ✓ {city} {song} {q.get('a_kbps')}kbps")
    return True


def main():
    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    h = AB.headers()

    # 1) 广州《再见我的爱》314kbps
    fetch_one("BV1oC4y1s7uV", "再见我的爱（Goodbye My Love）", "一巡", "20190804", "广州", h, ws, cols, idx)
    wb.save(AB.XLSX)

    # 2) 上海 20250501 不说签唱会（收藏夹）
    import bili_target_fetch as TF
    items = TF.fav_items("4723479054", h)
    print(f"收藏夹 4723479054: {len(items)} 条")
    d = AB.AUD_ROOT / "签唱会" / "20250501_上海"
    d.mkdir(parents=True, exist_ok=True)
    got = 0
    for it in items:
        bv = it.get("bvid")
        if not bv:
            continue
        q = AB.streams(bv, h)
        if not q or not q.get("a_url"):
            continue
        title = it.get("title") or bv
        safe = BAD.sub("_", title)[:60]
        dst = d / f"[B站-{BAD.sub('_', str(it.get('author') or 'B站'))[:14]}]{safe}.flac"
        tmp = AB.STAGE / f"{bv}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception:
            continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        row = {"巡次": "签唱会", "日期": "20250501", "城市": "上海",
               "来源": f"B站-{it.get('author')}", "级别": f"A(B站 {q.get('a_kbps')}kbps)",
               "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{bv}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv}
        ws.append([row.get(c) for c in cols])
        wb.save(AB.XLSX)
        got += 1
        print(f"  签唱会 {title[:40]} {q.get('a_kbps')}kbps")
    wb.save(AB.XLSX)
    print(f"上海签唱会补 {got} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
