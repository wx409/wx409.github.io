#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recheck_live_vocals.py —— 现场读数复核（人声分离后重新找最低稳定音）

只复核“每首歌原读数最低的那个现场版本”（59 首各 1 个），一次批量 demucs（模型只加载一次）。

输出：
  E:\\wx\\论文素材_王晰作传\\音域分析\\复核_现场人声_20261205.csv
  ...\\复核_现场人声_20261205.md
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(r"E:\wx\论文素材_王晰作传")
DATA = Path(r"D:\wx409.github.io\data")
WAV_ROOT = ROOT / "音域分析" / "场次音频" / "wav"
OUT_CSV = ROOT / "音域分析" / "复核_现场人声_20261205.csv"
OUT_MD = ROOT / "音域分析" / "复核_现场人声_20261205.md"
TMP = Path(tempfile.mkdtemp(prefix="wxx_recheck_"))
PY = sys.executable


def find_audio(song: str, ver: str) -> Path | None:
    p = WAV_ROOT / song / f"{ver}.wav"
    if p.exists():
        return p
    for q in WAV_ROOT.rglob(f"{ver}.wav"):
        return q
    return None


def analyze(voc: Path) -> dict | None:
    y, sr = librosa.load(voc, sr=22050, mono=True)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
    f0, vf, _ = librosa.pyin(y, fmin=55, fmax=300, sr=sr, frame_length=2048, hop_length=256)
    t = librosa.times_like(f0, sr=sr, hop_length=256)
    thr = np.percentile(rms, 60)
    idx = np.where(vf & (rms > thr) & np.isfinite(f0))[0]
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
        m = float(np.nanmin(vals))
        if best is None or m < best["hz"]:
            best = {"hz": m, "median": float(np.nanmedian(vals)),
                    "start": float(t[a]), "end": float(t[b]), "dur": float(dur)}
    return best


def main() -> int:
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
    both = {s for s in studio if any(str(x.get("song")).strip() == s for x in live)}

    # 每首歌取“原读数最低”的现场版本
    per = {}
    for r in live:
        s = str(r.get("song")).strip()
        if s not in both:
            continue
        hz = float((r.get("metrics") or {}).get("low_hz") or 0)
        ver = str(r.get("version") or "")
        wav = find_audio(s, ver)
        if not wav:
            continue
        if s not in per or hz < per[s][0]:
            per[s] = (hz, r, ver, wav)

    print(f"同曲 {len(both)} 首｜有音频 {len(per)} 个版本（每首取原读数最低）")
    files = [str(v[3]) for v in per.values()]

    # 批量分离（一次加载模型）
    print("人声分离中…", flush=True)
    r = subprocess.run([PY, "-m", "demucs", "--two-stems=vocals", "-d", "cuda", "-o", str(TMP / "sep")] + files,
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        print("demucs 失败:", (r.stderr or "")[-300:])
        return 1

    results = []
    for s, (old, row, ver, wav) in per.items():
        voc = TMP / "sep" / "htdemucs" / wav.stem / "vocals.wav"
        if not voc.exists():
            results.append({"song": s, "version": ver, "date": row.get("date"), "old_hz": old,
                            "vocal_hz": None, "status": "无分离结果"})
            continue
        b = analyze(voc)
        if not b:
            results.append({"song": s, "version": ver, "date": row.get("date"), "old_hz": old,
                            "vocal_hz": None, "status": "未找到稳定低音"})
        else:
            results.append({"song": s, "version": ver, "date": row.get("date"), "old_hz": old,
                            "vocal_hz": round(b["hz"], 1), "median": round(b["median"], 1),
                            "start": round(b["start"], 1), "end": round(b["end"], 1),
                            "dur": round(b["dur"], 2), "status": "ok"})

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["song", "version", "date", "old_hz", "vocal_hz",
                                          "median", "start", "end", "dur", "status"])
        w.writeheader()
        for x in results:
            w.writerow(x)

    ok = [x for x in results if x["status"] == "ok"]
    lower = equal = higher = 0
    for x in ok:
        st = min(studio[x["song"]])
        if x["vocal_hz"] < st - 0.5: lower += 1
        elif x["vocal_hz"] > st + 0.5: higher += 1
        else: equal += 1
    md = ["# 现场读数复核（人声分离后）", "",
          f"- 复核版本：{len(ok)} 个（每首取原读数最低的现场版本）",
          f"- 同曲总数：{len(both)} 首",
          f"- 现场人声更低：{lower}｜基本一致：{equal}｜现场人声更高：{higher}", "",
          "| 歌曲 | 版本 | 原读数 | 人声最低 | 时间 | 时长 |", "|---|---|---|---|---|---|"]
    for x in sorted(ok, key=lambda y: y["vocal_hz"]):
        md.append(f"| {x['song']} | {x['version']} | {x['old_hz']} | {x['vocal_hz']} | {x['start']}-{x['end']}s | {x['dur']}s |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n完成：{len(ok)} 个｜更低 {lower} / 一致 {equal} / 更高 {higher}")
    print("写出", OUT_CSV.name, "/", OUT_MD.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
