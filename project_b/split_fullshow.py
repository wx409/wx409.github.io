#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""split_fullshow.py —— 把整场录像的音频按「掌声/静音间隙」切成单曲，并按歌单顺序命名

思路（不依赖人工听）：
  1 50ms 帧求 RMS(dB)
  2 掌声/静音 = 能量低于 10% 分位且持续 ≥2.5s → 作为切点
  3 段长 ≥45s 视为「一首歌」；<20s 视为碎段合并；20–45s 视为 talk（保留但不命名）
  4 若歌曲段数与歌单（去嘉宾）不一致：把最短的相邻两段合并，直到数量相等
  5 按歌单顺序命名输出 flac

用法：
  python -X utf8 project_b/split_fullshow.py --wav temp/fullshow/上海20191103.wav \
      --date 2019-11-03 --city 上海 --tour 一巡 --out "E:\wx\王晰巡演_最优音频\一巡\20191103_上海"
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(r"D:\wx409.github.io")
FFMPEG = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe")
SETLIST = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")


def load_setlist(date8: str):
    from openpyxl import load_workbook
    wb = load_workbook(SETLIST, read_only=True, data_only=True)
    ws = wb["合并长表"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c or "") for c in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    songs = []
    for r in rows[1:]:
        if re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8] != date8:
            continue
        note = str(r[idx["备注"]] or "")
        name = str(r[idx["曲目"]] or "").strip()
        if "嘉宾" in note or name.startswith("嘉宾"):
            continue
        songs.append(name)
    return songs


def gaps_from_energy(y: np.ndarray, sr: int):
    hop = int(0.05 * sr)
    n = len(y) // hop
    e = np.array([np.sqrt(np.mean(y[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    db = 20 * np.log10(e + 1e-12)
    thr = np.percentile(db, 10)
    quiet = db < thr
    # 找连续 quiet 段
    runs = []
    i = 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * 0.05 >= 2.5:
                runs.append(((i + j) / 2 * 0.05, (j - i) * 0.05))
            i = j
        else:
            i += 1
    return runs, float(thr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--city", required=True)
    ap.add_argument("--tour", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-song", type=float, default=45.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    y, sr = sf.read(args.wav, dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    dur = len(y) / sr
    gaps, thr = gaps_from_energy(y, sr)
    cuts = [0.0] + [g[0] for g in gaps] + [dur]
    segs = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
    segs = [(a, b) for a, b in segs if b - a >= 3.0]

    songs = load_setlist(re.sub(r"\D", "", args.date))
    print(f"总时长 {dur/60:.1f} 分钟；检测到间隙 {len(gaps)} 个；粗切 {len(segs)} 段；歌单 {len(songs)} 首")

    # 长段视为歌
    long_segs = [(a, b) for a, b in segs if b - a >= args.min_song]
    talk_segs = [(a, b) for a, b in segs if 20 <= b - a < args.min_song]
    print(f"长段(≥{args.min_song:.0f}s) {len(long_segs)} 个；talk 段 {len(talk_segs)} 个")

    # 数量对齐：多了合并最短相邻，少了放宽阈值重切（不做复杂处理，直接报错）
    while len(long_segs) > len(songs):
        d = [long_segs[i + 1][1] - long_segs[i][0] for i in range(len(long_segs) - 1)]
        i = int(np.argmin(d))
        long_segs[i] = (long_segs[i][0], long_segs[i + 1][1])
        del long_segs[i + 1]
    if len(long_segs) < len(songs):
        print("！段数少于歌单，退回最小段长 30s 重试")
        long_segs = [(a, b) for a, b in segs if b - a >= 30.0]
        while len(long_segs) > len(songs):
            d = [long_segs[i + 1][1] - long_segs[i][0] for i in range(len(long_segs) - 1)]
            i = int(np.argmin(d))
            long_segs[i] = (long_segs[i][0], long_segs[i + 1][1])
            del long_segs[i + 1]
        if len(long_segs) < len(songs):
            print(f"！仍不足（{len(long_segs)} < {len(songs)}），放弃自动切分")
            return 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = []
    for (a, b), song in zip(long_segs, songs):
        safe = re.sub(r'[\\\\/:*?\"<>|]', '_', song)
        dst = out / f"[整场分曲]{safe}.flac"
        report.append({"song": song, "start": round(a, 1), "end": round(b, 1), "dur": round(b - a, 1), "file": str(dst)})
        print(f"  {song[:18]:20} {a/60:5.1f}–{b/60:5.1f} 分钟  ({b-a:.0f}s)")
        if args.dry_run:
            continue
        subprocess.run([str(FFMPEG), "-y", "-loglevel", "error",
                        "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", args.wav,
                        "-c:a", "flac", str(dst)], capture_output=True)
    (ROOT / "data" / f"split_{args.date}_{args.city}.json").write_text(
        json.dumps({"dur_min": round(dur / 60, 1), "songs": report}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"写出 data/split_{args.date}_{args.city}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
