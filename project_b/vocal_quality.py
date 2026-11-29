#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vocal_quality.py —— Praat 级音质指标（parselmouth），补齐现有 YIN 之外的维度

输出（每条音频）：
  f0 中位/最低/最高（Praat 自相关法，与 YIN 不同引擎，可交叉校验）
  HNR（谐噪比，dB）、CPP（倒谱峰突出度，dB）、jitter（局部）、shimmer（局部）
  F1–F3 中位（LPC/formant，用于元音空间）
  响度（RMS dBFS，用于相对动态）

用法：
  python -X utf8 project_b/vocal_quality.py --file <音频>
  python -X utf8 project_b/vocal_quality.py --dir "E:\wx\王晰巡演_最优音频\一巡\20190908_深圳" --limit 5
  python -X utf8 project_b/vocal_quality.py --dir ... --out data/vocal_quality.json
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call


def analyze(path: Path) -> dict:
    snd = parselmouth.Sound(str(path))
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=55, pitch_ceiling=500)
    f0 = pitch.selected_array["frequency"]
    f0 = f0[f0 > 0]
    res = {"file": path.name, "dur_s": round(snd.duration, 1)}
    if f0.size:
        res.update(f0_median=round(float(np.median(f0)), 1),
                   f0_min=round(float(np.percentile(f0, 2)), 1),
                   f0_max=round(float(np.percentile(f0, 98)), 1))
    # HNR / CPP
    try:
        harm = snd.to_harmonicity_cc(minimum_pitch=55.0, time_step=0.01)
        vals = harm.values[harm.values > -200]
        res["hnr_db"] = round(float(np.median(vals)), 2) if vals.size else None
    except Exception:
        res["hnr_db"] = None
    try:
        # CPP：逐帧实倒谱，在 0.7–12 ms 倒谱域找峰值，突出度 = 峰值 - 中位基线
        x = snd.values
        if x.ndim > 1:
            x = x.mean(axis=0)
        sr = int(snd.sampling_frequency)
        win = int(0.04 * sr); hop = int(0.01 * sr)
        vals = []
        for i in range(0, max(0, len(x) - win), hop):
            fr = x[i:i + win] * np.hanning(win)
            spec = np.abs(np.fft.rfft(fr, n=2 * win)) + 1e-12
            ceps = np.fft.irfft(np.log(spec))
            q_lo, q_hi = int(0.0007 * sr), int(0.012 * sr)
            seg = ceps[q_lo:q_hi]
            if seg.size == 0:
                continue
            peak = float(np.max(seg)); base = float(np.median(seg))
            if peak > 0 and base > 0:
                vals.append(20 * np.log10(peak / base))
        res["cpp_db"] = round(float(statistics.median(vals)), 2) if vals else None
    except Exception:
        res["cpp_db"] = None
    # jitter / shimmer（需 PointProcess）
    try:
        pp = call(snd, "To PointProcess (periodic, cc)", 55, 1100)
        res["jitter_local"] = round(float(call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3)), 5)
        res["shimmer_local"] = round(float(call([snd, pp], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6)), 5)
    except Exception:
        res["jitter_local"] = res["shimmer_local"] = None
    # formants
    try:
        fm = snd.to_formant_burg(max_number_of_formants=5, maximum_formant=5000, time_step=0.01)
        f1, f2, f3 = [], [], []
        for t in np.arange(0.1, snd.duration - 0.1, 0.05):
            a = fm.get_value_at_time(1, t)
            b = fm.get_value_at_time(2, t)
            c = fm.get_value_at_time(3, t)
            if a and a == a:
                f1.append(a)
            if b and b == b:
                f2.append(b)
            if c and c == c:
                f3.append(c)
        res.update(f1_med=round(float(np.median(f1)), 1) if f1 else None,
                   f2_med=round(float(np.median(f2)), 1) if f2 else None,
                   f3_med=round(float(np.median(f3)), 1) if f3 else None)
    except Exception:
        res.update(f1_med=None, f2_med=None, f3_med=None)
    # RMS
    samples = snd.values[0] if snd.values.ndim > 1 else snd.values
    rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
    res["rms_dbfs"] = round(20 * np.log10(rms + 1e-12), 2)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="")
    ap.add_argument("--dir", default="")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    files = []
    if args.file:
        files = [Path(args.file)]
    elif args.dir:
        d = Path(args.dir)
        files = sorted([p for p in d.rglob("*") if p.suffix.lower() in (".flac", ".wav")])[: args.limit]
    if not files:
        print("没有输入文件"); return 1

    rows = []
    for p in files:
        try:
            r = analyze(p)
        except Exception as e:
            print(f"  跳过 {p.name}: {e}")
            continue
        rows.append(r)
        print(f"  {p.name[:46]:48} {r.get('dur_s','?'):>6}s  "
              f"f0中位 {r.get('f0_median','?')}  HNR {r.get('hnr_db','?')}dB  CPP {r.get('cpp_db','?')}dB  "
              f"F1 {r.get('f1_med','?')} F2 {r.get('f2_med','?')}")

    if args.out and rows:
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n写出 {args.out}（{len(rows)} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
