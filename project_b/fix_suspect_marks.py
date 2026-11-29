#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_suspect_marks.py —— 用户 2026-11-29 更正：几首「疑似未唱」其实唱了

抓取（挑音质好的）：
  杭州 20190607《跟着你到天边》  BV1o4411A7C1  313kbps（另一版 132kbps，弃）
  杭州 20190607 串场 talk +《小燕子》《葫芦娃》 BV164411T7Pr 194kbps
  大连 20190720《再见我的爱人》  BV1ft411E7DW  103kbps（仅此一版）
  大连 20190720《亲爱的中国我的爱》BV1kt411c7iM 316kbps
  广州 20190804《再见我的爱人》  BV1oC4y1s7uV 314kbps（已入库，跳过）

长表更正：
  删除「疑似未唱」标注：杭州 跟着你到天边 / 小燕子 / 葫芦娃；大连 再见我的爱 / 亲爱的中国我的爱
  保留待核：杭州 再见我的爱（用户确认「好像确实没唱」）
"""
from __future__ import annotations

import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
XLSX = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")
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

ITEMS = [
    ("BV1o4411A7C1", "一巡", "20190607", "杭州", "跟着你到天边", ""),
    ("BV164411T7Pr", "一巡", "20190607", "杭州", "串场_小燕子_葫芦娃_两只老虎", ""),
    ("BV1ft411E7DW", "一巡", "20190720", "大连", "再见我的爱人", "低码率(103kbps)，仅此一版"),
    ("BV1kt411c7iM", "一巡", "20190720", "大连", "亲爱的中国，我的爱", ""),
]

REMOVE_MARKS = [
    ("2019-06-07", "跟着你到天边"),
    ("2019-06-07", "小燕子"),
    ("2019-06-07", "葫芦娃"),
    ("2019-07-20", "再见我的爱（Goodbye My Love）"),
    ("2019-07-20", "亲爱的中国，我的爱"),
]


def fetch(bv, tour, d8, city, song, note, h, ws, cols, idx):
    q = AB.streams(bv, h)
    if not q or not q.get("a_url"):
        print("  无音轨", bv); return 0
    d = AB.AUD_ROOT / tour / f"{d8}_{city}"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"[B站-补正]{BAD.sub('_', song)}.flac"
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
        print("  下载失败", bv, e); return 0
    rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                         "-vn", "-c:a", "flac", str(dst)], capture_output=True)
    if rr.returncode != 0:
        return 0
    row = {"巡次": tour, "日期": d8, "城市": city, "来源": "B站-补正",
           "级别": f'A(B站 {q.get("a_kbps")}kbps)', "文件名": dst.name, "目标路径": str(dst),
           "原始路径": f"https://www.bilibili.com/video/{bv}",
           "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
           "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv,
           "备注": ("用户更正：该场确实演唱" + (f"；{note}" if note else ""))}
    ws.append([row.get(c) for c in cols])
    print(f"  ✓ {city} {song} {q.get('a_kbps')}kbps")
    return 1


def main():
    import shutil
    from datetime import datetime
    from openpyxl import load_workbook
    bak = XLSX.with_name(XLSX.stem + f".bak_{datetime.now():%Y%m%d_%H%M}" + XLSX.suffix)
    shutil.copy2(XLSX, bak)

    wb = load_workbook(XLSX)
    ws = wb["合并长表"]
    head = [c.value for c in ws[1]]
    idx = {h: i for i, h in enumerate(head)}
    n = 0
    for r in ws.iter_rows(min_row=2):
        d = str(r[idx["日期"]].value or "")[:10]
        song = str(r[idx["曲目"]].value or "").strip()
        if (d, song) in REMOVE_MARKS:
            note = str(r[idx["备注"]].value or "")
            note = re.sub(r"；?疑似未唱（[^）]*）", "", note)
            r[idx["备注"]].value = note or None
            if "状态" in idx:
                r[idx["状态"]].value = "已确认演唱（用户更正 2026-11-29）"
            n += 1
    wb.save(XLSX)
    print(f"长表更正 {n} 行（删除疑似未唱标记）", flush=True)

    wb2 = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws2 = wb2["最优音频"]
    cols = [c.value for c in ws2[1]]
    idx2 = {c: i for i, c in enumerate(cols)}
    h = AB.headers()
    got = 0
    for bv, tour, d8, city, song, note in ITEMS:
        # 已存在同名文件则跳过
        existing = list((AB.AUD_ROOT / tour / f"{d8}_{city}").glob(f"*{song}*.flac")) if (AB.AUD_ROOT / tour / f"{d8}_{city}").exists() else []
        if existing:
            print(f"  已有 {city} {song}，跳过", flush=True)
            continue
        got += fetch(bv, tour, d8, city, song, note, h, ws2, cols, idx2)
    wb2.save(ROOT / "data" / "最优音频清单.xlsx")
    print(f"抓取入库 {got} 条", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
