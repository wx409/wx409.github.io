#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""apply_one_upgrade.py —— 应用单条升级（长沙 your man 127→319），并清掉低码率旧版"""
from __future__ import annotations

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


def main():
    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    h = AB.headers()

    bv, song, d8, city = "BV1bJ411Y7BD", "Your Man", "20191215", "长沙"
    q = AB.streams(bv, h)
    if not q or not q.get("a_url"):
        print("无音轨"); return 1
    d = AB.AUD_ROOT / "一巡" / f"{d8}_{city}"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"[B站-将至(485389682)]{BAD.sub('_', song)}.flac"
    tmp = AB.STAGE / f"{bv}.m4a"
    req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
    with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                         "-vn", "-c:a", "flac", str(dst)], capture_output=True)
    if rr.returncode != 0:
        print("转码失败"); return 1
    row = {"巡次": "一巡", "日期": d8, "城市": city, "来源": "B站-将至(485389682)",
           "级别": f"A(B站 {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
           "原始路径": f"https://www.bilibili.com/video/{bv}",
           "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
           "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv,
           "备注": "升级自 127kbps 旧版"}
    ws.append([row.get(c) for c in cols])
    print(f"新增 {dst.name} {q.get('a_kbps')}kbps")

    # 删掉同曲低码率旧版
    for r in list(ws.iter_rows(min_row=2)):
        nm = str(r[idx["文件名"]].value or "")
        p = Path(str(r[idx["目标路径"]].value or ""))
        if p == dst:
            continue
        if norm_eq(nm, song) and str(r[idx["日期"]].value or "").replace("-", "") == d8 and p.exists():
            m = re.search(r"(\d+)\s*kbps", str(r[idx["级别"]].value or ""))
            if m and int(m.group(1)) < q.get("a_kbps", 0):
                try:
                    p.unlink()
                except Exception:
                    pass
                r[idx["备注"]].value = f"已删除（升级为 {q.get('a_kbps')}kbps）"
                r[idx["码率kbps"]].value = None
                print(f"  删除旧版 {p.name}")
    wb.save(AB.XLSX)
    return 0


def norm_eq(name, song):
    n = re.sub(r"^\[[^\]]+\]", "", Path(name).stem)
    return re.sub(r"[\s_\-]+", "", n).lower() == re.sub(r"[\s_\-]+", "", song).lower()


if __name__ == "__main__":
    raise SystemExit(main())
