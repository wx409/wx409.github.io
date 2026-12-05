#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recheck_vocals_chunked.py —— 分块 pyin 复核人声最低音（避免整段 pyin 爆内存）

用法：python recheck_vocals_chunked.py
读取 E:\\wx\\lunwen_tmp_low\\stems\\mapping.json，逐段 60s 跑 pyin，合并后找最低稳定音。
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(r"E:\wx\论文素材_王晰作传")
DATA = Path(r"D:\wx409.github.io\data")
STEM = Path(r"E:\wx\lunwen_tmp_low\stems")
OUT_CSV = ROOT / "音域分析" / "复核_现场人声_20261205.csv"
OUT_MD = ROOT / "音域分析" / "复核_现场人声_20261205.md"


def analyze(path: str):
    y, sr = librosa.load(path, sr=16000, mono=True)
    hop = 256
    f0_parts, rms_parts, t_parts = [], [], []
    chunk = 60 * sr
    offset = 0
    while offset < len(y):
        seg = y[offset:offset + chunk]
        if len(seg) < sr * 2:
            break
        rms = librosa.feature.rms(y=seg, frame_length=1024, hop_length=hop)[0]
        f0, vf, _ = librosa.pyin(seg, fmin=55, fmax=400, sr=sr, frame_length=2048, hop_length=hop)
        t = librosa.times_like(f0, sr=sr, hop_length=hop) + offset / sr
        f0 = np.where(vf, f0, np.nan)
        f0_parts.append(f0); rms_parts.append(rms); t_parts.append(t)
        offset += chunk
    if not f0_parts:
        return Path(path).stem, None
    f0 = np.concatenate(f0_parts); rms = np.concatenate(rms_parts); t = np.concatenate(t_parts)
    thr = np.percentile(rms, 60)
    idx = np.where((rms > thr) & np.isfinite(f0) & (f0 >= 56))[0]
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
        dur = (b - a) * hop / sr
        if dur < 0.3:
            continue
        vals = f0[a:b + 1]; vals = vals[np.isfinite(vals)]
        if vals.size == 0:
            continue
        m = float(vals.min())
        if best is None or m < best["hz"]:
            best = {"hz": m, "median": float(np.median(vals)),
                    "start": float(t[a]), "end": float(t[b]), "dur": float(dur)}
    return Path(path).stem, best


def main():
    mapping = json.loads((STEM / "mapping.json").read_text(encoding="utf-8"))
    files = sorted(STEM.glob("s*.wav"))
    with ProcessPoolExecutor(max_workers=4) as ex:
        outs = list(ex.map(analyze, [str(f) for f in files]))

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

    results = []
    for stem, b in outs:
        ver = mapping.get(stem)
        cand = [r for r in live if str(r.get("version") or "") == ver]
        if not cand:
            continue
        r = cand[0]; s = str(r.get("song")).strip()
        if s not in studio:
            continue
        results.append({"song": s, "version": ver, "date": r.get("date"),
                        "old_hz": float((r.get("metrics") or {}).get("low_hz") or 0),
                        "vocal_hz": round(b["hz"], 1) if b else None,
                        "median": round(b["median"], 1) if b else None,
                        "start": round(b["start"], 1) if b else None,
                        "end": round(b["end"], 1) if b else None,
                        "dur": round(b["dur"], 2) if b else None,
                        "status": "ok" if b else "未找到"})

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
    ok = [x for x in results if x["vocal_hz"]]
    ok.sort(key=lambda x: x["vocal_hz"])
    md = ["# 现场读数复核（人声分离 + 分块 pyin）", "",
          f"- 复核版本：{len(ok)} 个",
          f"- 现场人声更低：{lower}｜基本一致：{equal}｜现场人声更高：{higher}", "",
          "| 歌曲 | 原读数 | 人声最低 | 开始-结束 | 时长 |", "|---|---|---|---|---|"]
    for x in ok:
        md.append(f"| {x['song']} | {x['old_hz']} | {x['vocal_hz']} | {x['start']}-{x['end']}s | {x['dur']}s |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("写出", OUT_CSV.name, "/", OUT_MD.name)
    print("人声最低 Top6:")
    for x in ok[:6]:
        print(f"  {x['song']} {x['vocal_hz']}Hz @{x['start']}-{x['end']}s（原 {x['old_hz']}）")
    d = sorted(ok, key=lambda x: x["old_hz"] - x["vocal_hz"], reverse=True)
    print("原读数与人声差 Top6:")
    for x in d[:6]:
        print(f"  {x['song']} 原 {x['old_hz']} → 人声 {x['vocal_hz']}")


if __name__ == "__main__":
    main()
