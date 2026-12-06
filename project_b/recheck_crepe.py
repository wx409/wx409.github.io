#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recheck_crepe.py —— 最终版现场低音复核：demucs 分离 + CREPE（torchcrepe）音高

为什么换 CREPE：
  pyin / YIN / parselmouth 在 55–60Hz 附近会出现次谐波锁定，把伴奏低频或半频当成人声。
  CREPE 用 CNN 直接回归 f0，并带 periodicity 置信度，对低男声更稳。

输出：
  E:\\wx\\论文素材_王晰作传\\音域分析\\复核_CREPE_20261206.csv
  ...\\复核_CREPE_20261206.md
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import librosa
import numpy as np
import torch
import torchcrepe

ROOT = Path(r"E:\wx\论文素材_王晰作传")
DATA = Path(r"D:\wx409.github.io\data")
WAV_ROOT = ROOT / "音域分析" / "场次音频" / "wav"
OUT_CSV = ROOT / "音域分析" / "复核_CREPE_20261206.csv"
OUT_MD = ROOT / "音域分析" / "复核_CREPE_20261206.md"
TMP = Path(tempfile.mkdtemp(prefix="wxx_crepe_"))
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def find_audio(song: str, ver: str) -> Path | None:
    p = WAV_ROOT / song / f"{ver}.wav"
    if p.exists():
        return p
    for q in WAV_ROOT.rglob(f"{ver}.wav"):
        return q
    return None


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
            best = {"hz": m, "median": float(np.median(vals)),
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

    per = {}
    for r in live:
        s = str(r.get("song")).strip()
        if s not in both:
            continue
        old = float((r.get("metrics") or {}).get("low_hz") or 0)
        ver = str(r.get("version") or "")
        wav = find_audio(s, ver)
        if not wav:
            continue
        if s not in per or old < per[s][0]:
            per[s] = (old, r, ver, wav)

    print(f"同曲 {len(both)} 首｜待复核 {len(per)} 个版本（每首取原读数最低）", flush=True)
    files = [str(v[3]) for v in per.values()]
    print("人声分离中…", flush=True)
    res = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-d", "cuda",
                          "-o", str(TMP / "sep")] + files, capture_output=True, text=True,
                         encoding="utf-8", errors="ignore")
    if res.returncode != 0:
        print("demucs 失败:", (res.stderr or "")[-300:])
        return 1

    results = []
    for s, (old, row, ver, wav) in per.items():
        voc = TMP / "sep" / "htdemucs" / wav.stem / "vocals.wav"
        b = crepe_low(voc) if voc.exists() else None
        results.append({"song": s, "version": ver, "date": row.get("date"), "old_hz": old,
                        "vocal_hz": round(b["hz"], 1) if b else None,
                        "median": round(b["median"], 1) if b else None,
                        "start": round(b["start"], 2) if b else None,
                        "end": round(b["end"], 2) if b else None,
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
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["song", "version", "date", "old_hz", "vocal_hz",
                                          "median", "start", "end", "dur", "status"])
        w.writeheader()
        for x in results:
            w.writerow(x)
    ok = [x for x in results if x["vocal_hz"]]
    ok.sort(key=lambda x: x["vocal_hz"])
    md = ["# 现场低音复核（demucs + CREPE）", "",
          f"- 复核版本：{len(ok)} 个（每首取原读数最低的现场版本）",
          f"- 现场人声更低：{lower}｜基本一致：{equal}｜现场人声更高：{higher}", "",
          "| 歌曲 | 原读数 | CREPE 人声最低 | 开始-结束 | 时长 |", "|---|---|---|---|---|"]
    for x in ok:
        md.append(f"| {x['song']} | {x['old_hz']} | {x['vocal_hz']} | {x['start']}-{x['end']}s | {x['dur']}s |")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"完成：{len(ok)}｜更低 {lower} / 一致 {equal} / 更高 {higher}")
    print("最低 8 首:")
    for x in ok[:8]:
        print(f"  {x['song']} {x['vocal_hz']}Hz @{x['start']}s（原 {x['old_hz']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
