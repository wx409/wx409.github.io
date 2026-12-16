#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""studio_measure_crepe.py —— 录音室全量低音测量（A 级口径）

流程：每首录音室音频 → demucs 分离人声 → CREPE 取 f0 → 找持续 ≥0.3s 的最低稳定音
输出：
  E:\\wx\\论文素材_王晰作传\\音域分析\\录音室低音全量_CREPE_20261206.csv
  ...\\录音室低音全量_CREPE_20261206.md

校验：X自选集《多听有益》应为 B1≈61.7Hz；《静止了的夜晚》应为 B1≈61.5Hz。
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import librosa
import numpy as np
import torch
import torchcrepe

ROOT = Path(r"E:\wx\论文素材_王晰作传")
ALB = ROOT / "专辑"
SINGLE = ROOT / "单曲音频"
OUT_CSV = ROOT / "音域分析" / "录音室低音全量_CREPE_20261206.csv"
OUT_MD = ROOT / "音域分析" / "录音室低音全量_CREPE_20261206.md"
TMP = Path(r"E:\wx\lunwen_studio")
TMP.mkdir(parents=True, exist_ok=True)
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

ALBUM_MAP = {
    # 2026-12-07 按作者标注更正：原顺序 8/9 错，且误把《多听有益》排在 01。
    # 位置文件 01–09 依次对应下面 9 首。
    # 注意：《多听有益》不在 CD 实体版内，它是单独下载的 flac，不属这张清单。
    "6.X自选集": ["偏偏", "微醺23点08分", "朝凤", "是你",
                  "猫模狗样", "不需要结果", "Crystal Store", "小河", "想游泳的星"],
    "7.不说": ["在路上", "祝我们随遇而安", "鹅毛信", "无尽的夜里", "雷美替胺", "住口", "勿扰", "明白"],
}


def crepe_low(wav: Path) -> dict | None:
    y, sr = librosa.load(wav, sr=16000, mono=True)
    f0, per = torchcrepe.predict(torch.tensor(y).unsqueeze(0), sr, fmin=45, fmax=400,
                                 model="full", decoder=torchcrepe.decode.viterbi,
                                 batch_size=1024, device=DEVICE, return_periodicity=True)
    f0 = f0[0].cpu().numpy(); per = per[0].cpu().numpy()
    t = np.arange(len(f0)) / 100.0
    idx = np.where((per > 0.6) & (f0 >= 50) & (f0 <= 400))[0]
    if len(idx) == 0:
        return None
    segs = []
    a = prev = idx[0]
    for i in idx[1:]:
        if i - prev <= 20:
            prev = i
        else:
            segs.append((a, prev)); a = prev = i
    segs.append((a, prev))
    best = None
    for a, b in segs:
        dur = t[b] - t[a]
        if dur < 0.3:
            continue
        vals = f0[a:b + 1]
        m = float(vals.min())
        if best is None or m < best["hz"]:
            best = {"hz": m, "median": float(np.median(vals)), "start": float(t[a]),
                    "end": float(t[b]), "dur": float(dur),
                    "per": float(np.median(per[a:b + 1]))}
    return best


def collect() -> list[tuple[str, str, Path]]:
    items = []
    for folder, songs in ALBUM_MAP.items():
        d = ALB / folder
        if not d.exists():
            continue
        wavs = sorted(d.glob("*.wav"))
        for i, w in enumerate(wavs):
            if i < len(songs):
                items.append((songs[i], folder, w))
    for mp3 in sorted(SINGLE.rglob("*.mp3")):
        items.append((mp3.stem, "单曲", mp3))
    return items


def main() -> int:
    items = collect()
    print("待测", len(items), "首", flush=True)
    files = [str(x[2]) for x in items]
    print("人声分离中（逐首，避免内存爆）…", flush=True)
    pending = [f for f in files if not (TMP / "sep" / "htdemucs" / Path(f).stem / "vocals.wav").exists()]
    print(f"  已完成 {len(files)-len(pending)}，剩余 {len(pending)}", flush=True)
    for i in range(0, len(pending), 8):
        chunk = pending[i:i + 8]
        r = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-d", "cuda",
                            "-o", str(TMP / "sep")] + chunk, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore")
        if r.returncode != 0:
            print("  批次失败:", (r.stderr or "")[-160:], flush=True)
        print(f"  {min(i+8, len(pending))}/{len(pending)}", flush=True)

    results = []
    for song, album, wav in items:
        voc = TMP / "sep" / "htdemucs" / wav.stem / "vocals.wav"
        b = crepe_low(voc) if voc.exists() else None
        results.append({"song": song, "album": album, "file": wav.name,
                        "low_hz": round(b["hz"], 1) if b else None,
                        "median": round(b["median"], 1) if b else None,
                        "start": round(b["start"], 2) if b else None,
                        "dur": round(b["dur"], 2) if b else None,
                        "periodicity": round(b["per"], 2) if b else None,
                        "status": "ok" if b else "未找到"})

    # 同名去重：优先专辑 wav，其次单曲
    dedup = {}
    for x in results:
        k = x["song"]
        if k not in dedup or (dedup[k]["album"] == "单曲" and x["album"] != "单曲"):
            dedup[k] = x
    rows = sorted(dedup.values(), key=lambda x: (x["low_hz"] is None, x["low_hz"] or 999))

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["song", "album", "file", "low_hz", "median",
                                          "start", "dur", "periodicity", "status"])
        w.writeheader()
        for x in rows:
            w.writerow(x)

    ok = [x for x in rows if x["low_hz"]]
    md = ["# 录音室低音全量表（demucs + CREPE）", "",
          f"- 测量曲目：{len(ok)} 首（去重后）",
          "- 口径：分离人声轨，periodicity>0.6，持续≥0.3s 的最低稳定音", "",
          "| 歌曲 | 专辑 | 最低音 | Hz | 出现时间 | 时长 | 置信度 |", "|---|---|---|---|---|---|---|"]
    for x in ok:
        md.append(f"| {x['song']} | {x['album']} | — | {x['low_hz']} | {x['start']}s | {x['dur']}s | {x['periodicity']} |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"完成 {len(ok)} 首")
    for x in ok[:10]:
        print(f"  {x['song']} {x['low_hz']}Hz @{x['start']}s ({x['album']})")
    # 校验
    for k in ("多听有益", "静止了的夜晚"):
        hit = [x for x in ok if x["song"] == k]
        print("校验", k, hit[0]["low_hz"] if hit else "缺失")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
