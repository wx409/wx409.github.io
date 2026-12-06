#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""studio_recheck_crepe.py —— 录音室全量重测（低音事件版）

改进：
- 不再要求"持续≥0.3s"，改为≥0.2s，抓短促低音点
- 输出 70Hz 以下的所有事件（时间/频率/时长/置信度）
- 对每个事件做"次谐波检查"：若同一时刻存在约 2×f0 的强基频，标记为可疑

输入：E:\\wx\\lunwen_studio\\sep\\htdemucs\\<stem>\\vocals.wav
输出：E:\\wx\\论文素材_王晰作传\\音域分析\\录音室低音事件_CREPE_20261206.csv
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import librosa
import numpy as np
import torch
import torchcrepe

ROOT = Path(r"E:\wx\论文素材_王晰作传")
ALB = ROOT / "专辑"
SINGLE = ROOT / "单曲音频"
STEM = Path(r"E:\wx\lunwen_studio")
OUT_CSV = ROOT / "音域分析" / "录音室低音事件_CREPE_20261206.csv"
OUT_MD = ROOT / "音域分析" / "录音室低音事件_CREPE_20261206.md"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

ALBUM_MAP = {
    "6.X自选集": ["多听有益", "偏偏", "不需要结果", "小河", "微醺23点08分", "是你", "Crystal Store", "猫模狗样", "朝凤"],
    "7.不说": ["在路上", "祝我们随遇而安", "鹅毛信", "无尽的夜里", "雷美替胺", "住口", "勿扰", "明白"],
}


def mapping() -> dict[str, tuple[str, str]]:
    m = {}
    for folder, songs in ALBUM_MAP.items():
        d = ALB / folder
        if not d.exists():
            continue
        for i, w in enumerate(sorted(d.glob("*.wav"))):
            if i < len(songs):
                m[w.stem] = (songs[i], folder)
    for mp3 in sorted(SINGLE.rglob("*.mp3")):
        m.setdefault(mp3.stem, (mp3.stem, "单曲"))
    return m


def events(path: Path) -> tuple[list[dict], float]:
    y, sr = librosa.load(path, sr=16000, mono=True)
    f0, per = torchcrepe.predict(torch.tensor(y).unsqueeze(0), sr, fmin=45, fmax=400,
                                 model="full", decoder=torchcrepe.decode.viterbi,
                                 batch_size=1024, device=DEVICE, return_periodicity=True)
    f0 = f0[0].cpu().numpy(); per = per[0].cpu().numpy()
    t = np.arange(len(f0)) / 100.0
    low = (per > 0.55) & (f0 >= 45) & (f0 < 70)
    idx = np.where(low)[0]
    segs = []
    if len(idx):
        a = prev = idx[0]
        for i in idx[1:]:
            if i - prev <= 10:
                prev = i
            else:
                segs.append((a, prev)); a = prev = i
        segs.append((a, prev))
    out = []
    for a, b in segs:
        dur = t[b] - t[a]
        if dur < 0.2:
            continue
        vals = f0[a:b + 1]
        m = float(vals.min())
        # 次谐波检查：同一段是否有 ~2*f0 的强帧
        sus = False
        for k in (2, 3):
            band = (f0[a:b + 1] > (k * m) * 0.97) & (f0[a:b + 1] < (k * m) * 1.03) & (per[a:b + 1] > 0.6)
            if band.mean() > 0.2:
                sus = True
        out.append({"hz": round(m, 1), "median": round(float(np.median(vals)), 1),
                    "start": round(float(t[a]), 2), "dur": round(float(dur), 2),
                    "per": round(float(np.median(per[a:b + 1])), 2), "suspect_sub": sus})
    out.sort(key=lambda x: x["hz"])
    return out, float(t[-1])


def main() -> int:
    m = mapping()
    stems = sorted((STEM / "sep" / "htdemucs").glob("*/vocals.wav"))
    print("待分析", len(stems), flush=True)
    rows = []
    for i, v in enumerate(stems, 1):
        stem = v.parent.name
        song, album = m.get(stem, (stem, "未知"))
        ev, total = events(v)
        lowest = ev[0] if ev else None
        rows.append({"song": song, "album": album, "stem": stem,
                     "low_hz": lowest["hz"] if lowest else None,
                     "low_time": lowest["start"] if lowest else None,
                     "low_dur": lowest["dur"] if lowest else None,
                     "low_suspect": lowest["suspect_sub"] if lowest else None,
                     "event_count": len(ev),
                     "events": json.dumps(ev[:5], ensure_ascii=False) if ev else ""})
        if i % 10 == 0:
            print(f"  {i}/{len(stems)}", flush=True)

    dedup = {}
    for r in rows:
        k = r["song"]
        if k not in dedup or (dedup[k]["album"] == "单曲" and r["album"] != "单曲"):
            dedup[k] = r
    rows = sorted(dedup.values(), key=lambda x: (x["low_hz"] is None, x["low_hz"] or 999))

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["song", "album", "stem", "low_hz", "low_time",
                                          "low_dur", "low_suspect", "event_count", "events"])
        w.writeheader()
        for r in rows:
            w.writerow(r)

    ok = [r for r in rows if r["low_hz"]]
    md = ["# 录音室低音事件表（CREPE，≥0.2s）", "",
          f"- 曲目：{len(ok)} 首",
          "- 低于 70Hz 的每个事件都记录；suspect=TRUE 表示疑似次谐波（同段存在约 2× 的强基频）", "",
          "| 歌曲 | 专辑 | 最低 Hz | 时间 | 时长 | 疑似次谐波 | 事件数 |", "|---|---|---|---|---|---|---|"]
    for r in ok:
        md.append(f"| {r['song']} | {r['album']} | {r['low_hz']} | {r['low_time']}s | {r['low_dur']}s | {r['low_suspect']} | {r['event_count']} |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"完成 {len(ok)} 首")
    print("最低 12 首：")
    for r in ok[:12]:
        print(f"  {r['song']} {r['low_hz']}Hz @{r['low_time']}s ({r['low_dur']}s) suspect={r['low_suspect']}")
    for k in ("多听有益", "静止了的夜晚"):
        hit = [r for r in ok if r["song"] == k]
        print("校验", k, hit[0]["low_hz"] if hit else "缺失")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
