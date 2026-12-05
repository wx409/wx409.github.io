#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recheck_vocals_parallel.py —— 对已分离的人声轨并行跑 pyin，输出最低稳定音

用法（在已有人声 stem 目录上跑）：
  python recheck_vocals_parallel.py <stem_dir>

stem_dir 结构：<...>/<版本名>/vocals.wav
输出：E:\\wx\\论文素材_王晰作传\\音域分析\\复核_现场人声_20261205.csv + .md
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(r"E:\wx\论文素材_王晰作传")
DATA = Path(r"D:\wx409.github.io\data")
OUT_CSV = ROOT / "音域分析" / "复核_现场人声_20261205.csv"
OUT_MD = ROOT / "音域分析" / "复核_现场人声_20261205.md"


def lowest(path: str):
    y, sr = librosa.load(path, sr=22050, mono=True)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
    f0, vf, _ = librosa.pyin(y, fmin=55, fmax=400, sr=sr, frame_length=2048, hop_length=256)
    t = librosa.times_like(f0, sr=sr, hop_length=256)
    thr = np.percentile(rms, 60)
    idx = np.where(vf & (rms > thr) & np.isfinite(f0) & (f0 >= 55))[0]
    segs = []
    if len(idx):
        a = prev = idx[0]
        for i in idx[1:]:
            if i - prev <= 10:
                prev = i
            else:
                segs.append((a, prev)); a = prev = i
        segs.append((a, prev))
    best = None
    for a, b in segs:
        dur = (b - a) * 256 / sr
        if dur < 0.3:
            continue
        vals = f0[a:b + 1]
        vals = vals[np.isfinite(vals) & (vals >= 55)]
        if vals.size == 0:
            continue
        m = float(vals.min())
        if best is None or m < best["hz"]:
            best = {"hz": m, "median": float(np.median(vals)),
                    "start": float(t[a]), "end": float(t[b]), "dur": float(dur)}
    return Path(path).parent.name, best


def main():
    stem_dir = Path(sys.argv[1])
    vocals = sorted(stem_dir.rglob("vocals.wav"))
    print("待分析", len(vocals), flush=True)

    rows = json.loads((DATA / "vocal_measurements.json").read_text(encoding="utf-8"))["rows"]
    studio = defaultdict(list)
    live = []
    for r in rows:
        m = r.get("metrics") or {}
        hz = m.get("low_hz")
        if not isinstance(hz, (int, float)) or hz < 58:
            continue
        if (r.get("verify") or {}).get("state") == "次谐波错误":
            continue
        s = str(r.get("song") or "").strip()
        if r.get("layer") in ("studio_album", "single"):
            studio[s].append(float(hz))
        elif r.get("layer") == "tour_live":
            live.append(r)

    with ProcessPoolExecutor(max_workers=8) as ex:
        outs = list(ex.map(lowest, [str(v) for v in vocals]))

    results = []
    for ver, b in outs:
        cand = [r for r in live if str(r.get("version") or "") == ver]
        if not cand:
            continue
        r = cand[0]
        s = str(r.get("song")).strip()
        if s not in studio:
            continue
        results.append({"song": s, "version": ver, "date": r.get("date"),
                        "old_hz": float((r.get("metrics") or {}).get("low_hz") or 0),
                        "vocal_hz": round(b["hz"], 1) if b else None,
                        "median": round(b["median"], 1) if b else None,
                        "start": round(b["start"], 1) if b else None,
                        "end": round(b["end"], 1) if b else None,
                        "dur": round(b["dur"], 2) if b else None,
                        "status": "ok" if b else "未找到稳定低音"})

    lower = equal = higher = 0
    for x in results:
        if x["vocal_hz"] is None:
            continue
        st = min(studio[x["song"]])
        if x["vocal_hz"] < st - 0.5:
            lower += 1
        elif x["vocal_hz"] > st + 0.5:
            higher += 1
        else:
            equal += 1
    print(f"复核 {len(results)} 首｜人声更低 {lower} / 一致 {equal} / 更高 {higher}")

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["song", "version", "date", "old_hz", "vocal_hz",
                                          "median", "start", "end", "dur", "status"])
        w.writeheader()
        for x in results:
            w.writerow(x)

    ok = [x for x in results if x["vocal_hz"] is not None]
    ok.sort(key=lambda x: x["vocal_hz"])
    md = ["# 现场读数复核（人声分离 + pyin）", "",
          f"- 复核版本：{len(ok)} 个（每首取原读数最低的现场版本）",
          f"- 现场人声更低：{lower}｜基本一致：{equal}｜现场人声更高：{higher}", "",
          "| 歌曲 | 原读数 | 人声最低 | 开始-结束 | 时长 |", "|---|---|---|---|---|"]
    for x in ok:
        md.append(f"| {x['song']} | {x['old_hz']} | {x['vocal_hz']} | {x['start']}-{x['end']}s | {x['dur']}s |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("写出", OUT_CSV.name, "/", OUT_MD.name)
    print("人声最低 Top5:")
    for x in ok[:5]:
        print(f"  {x['song']} {x['vocal_hz']}Hz @{x['start']}-{x['end']}s（原 {x['old_hz']}）")
    print("原读数与人声差距最大 Top5（疑似伴奏污染）:")
    d = sorted(ok, key=lambda x: x["old_hz"] - x["vocal_hz"], reverse=True)
    for x in d[:5]:
        print(f"  {x['song']} 原 {x['old_hz']} → 人声 {x['vocal_hz']}")


if __name__ == "__main__":
    main()
