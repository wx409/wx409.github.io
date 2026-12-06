#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lowfreq_check.py —— 检验 demucs 人声分离是否在低频段有系统性衰减

问题
----
项目的最低音读数（如 B1 61.5 Hz）取自 demucs 分离后的人声轨。
但 demucs 是按「把人声从乐器里分出来」训练的：一个 61.5 Hz 的男低音基频，
在它看来可能更像贝斯/底鼓，从而被削弱甚至划归 bass 轨。
若存在系统性高通，那测到的就不是「他唱到多低」，而是「分离器认为这算人声有多低」。

为什么不能直接比两边的绝对能量
------------------------------
原始混音在低频段本来就有贝斯/底鼓，人声轨把它们去掉了，
所以「人声/原曲」在低频天然小于 1 —— 这个比值不能用来判断衰减。

本脚本的做法
------------
只看**基频与二次谐波的比值 H1/H2**，并按 F0 分箱。

生理预期：男低音在低音区，声道把 H1 抬得比 H2 高，H1/H2 应随 F0 下降而**上升或持平**。
若分离器在低频有高通，H1 被削、H2 不受影响，
则 H1/H2 会在某个频率处出现**向下的断层**——这是人为痕迹，不是唱法。

同时输出「人声/原曲」的低频带能量比，作辅助旁证（不作判据）。

用法
----
    python -X utf8 lowfreq_check.py --manifest pairs.json --out result.json

结果写文件，不依赖 stdout。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import signal
import soundfile as sf


TARGET_SR = 22050
NPERSEG = 8192          # Δf ≈ 2.7 Hz @ 22.05k
NOVERLAP = 6144         # hop 2048 ≈ 93 ms
NFREQ_MAX = 6000.0


# ------------------------------------------------------------ 载入与对齐

def load_mono(path: Path, target_sr: int = TARGET_SR) -> np.ndarray:
    x, sr = sf.read(str(path), dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    if sr != target_sr:
        g = math.gcd(int(target_sr), int(sr))
        x = signal.resample_poly(x, target_sr // g, sr // g)
    return x


def envelope_lag_db(a: np.ndarray, b: np.ndarray, max_lag_s: float = 2.0,
                    sr: int = TARGET_SR) -> tuple[int, float]:
    """用 10ms RMS 包络的互相关估计 b 相对 a 的时移（样本数）与相关峰值。"""
    hop = int(0.01 * sr)
    n = min(len(a), len(b)) // hop
    if n < 50:
        return 0, 0.0
    ea = np.sqrt(np.mean(a[: n * hop].reshape(n, hop) ** 2, axis=1))
    eb = np.sqrt(np.mean(b[: n * hop].reshape(n, hop) ** 2, axis=1))
    ea = (ea - ea.mean()) / (ea.std() + 1e-12)
    eb = (eb - eb.mean()) / (eb.std() + 1e-12)
    max_lag = int(max_lag_s / 0.01)
    best_lag, best = 0, -np.inf
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            u, v = ea[lag:], eb[: len(ea) - lag]
        else:
            u, v = ea[: len(ea) + lag], eb[-lag:]
        m = min(len(u), len(v))
        if m < 50:
            continue
        c = float(np.corrcoef(u[:m], v[:m])[0, 1])
        if c > best:
            best, best_lag = c, lag
    return best_lag * hop, best


# ------------------------------------------------------------ 谱

def stft_mag(x: np.ndarray, sr: int = TARGET_SR):
    f, t, Z = signal.stft(x, fs=sr, window="hann", nperseg=NPERSEG,
                          noverlap=NOVERLAP, boundary=None, padded=False,
                          detrend="constant", scaling="spectrum")
    return f, t, np.abs(Z)


def bin_at(mag: np.ndarray, freqs: np.ndarray, f: float) -> float | None:
    """在给定频率处取幅值，用 log-幅值抛物线插值提高精度。"""
    if f <= 0 or f >= freqs[-1]:
        return None
    i = int(np.searchsorted(freqs, f))
    if i < 1 or i >= len(freqs) - 1:
        return None
    y = np.log(np.maximum(mag[i - 1:i + 2], 1e-12))
    # 三点抛物线顶点
    denom = (y[0] - 2 * y[1] + y[2])
    delta = 0.5 * (y[0] - y[2]) / denom if abs(denom) > 1e-12 else 0.0
    delta = float(np.clip(delta, -0.5, 0.5))
    return float(np.exp(y[1] - 0.25 * (y[0] - y[2]) * delta))


# ------------------------------------------------------------ 单个配对

def analyze_pair(orig: Path, voc: Path, f0csv: Path, label: str) -> dict:
    xo = load_mono(orig)
    xv = load_mono(voc)

    lag, corr = envelope_lag_db(xo, xv)
    if lag > 0:
        xo = xo[lag:]
    elif lag < 0:
        xv = xv[-lag:]
    n = min(len(xo), len(xv))
    xo, xv = xo[:n], xv[:n]

    fo, to, Mo = stft_mag(xo)
    fv, tv, Mv = stft_mag(xv)

    # 读 F0
    t_list, f0_list = [], []
    with open(f0csv, "r", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            try:
                t = float(row["time_s"])
                v = row.get("f0_hz", "").strip()
                if not v:
                    continue
                f0_list.append(float(v))
                t_list.append(t)
            except (ValueError, KeyError):
                continue
    if not t_list:
        return {"label": label, "error": "no valid f0 frames"}
    t_arr = np.array(t_list)
    f0_arr = np.array(f0_list)

    recs = []
    for t, f0 in zip(t_arr, f0_arr):
        if f0 < 45 or f0 > 500:
            continue
        j_v = int(np.argmin(np.abs(tv - t)))
        j_o = int(np.argmin(np.abs(to - t)))
        # 静音门限：人声轨该帧基频处能量不能太低
        h1v = bin_at(Mv[:, j_v], fv, f0)
        h2v = bin_at(Mv[:, j_v], fv, 2 * f0)
        h3v = bin_at(Mv[:, j_v], fv, 3 * f0)
        h1o = bin_at(Mo[:, j_o], fo, f0)
        h2o = bin_at(Mo[:, j_o], fo, 2 * f0)
        h3o = bin_at(Mo[:, j_o], fo, 3 * f0)
        if None in (h1v, h2v, h3v, h1o, h2o, h3o):
            continue
        if min(h1v, h2v, h3v) <= 0 or min(h1o, h2o, h3o) <= 0:
            continue
        recs.append({
            "t": round(t, 3), "f0": round(f0, 2),
            "h1h2_voc": round(20 * np.log10(h1v / h2v), 2),
            "h1h3_voc": round(20 * np.log10(h1v / h3v), 2),
            "h1h2_org": round(20 * np.log10(h1o / h2o), 2),
            "h1h3_org": round(20 * np.log10(h1o / h3o), 2),
        })

    # 辅助旁证：低频带能量比（人声/原曲），用 Welch 全段
    f_w, p_o = signal.welch(xo, fs=TARGET_SR, nperseg=NPERSEG)
    _, p_v = signal.welch(xv, fs=TARGET_SR, nperseg=NPERSEG)

    def band_ratio(lo, hi):
        m = (f_w >= lo) & (f_w < hi)
        if not np.any(m):
            return None
        return float(10 * np.log10(max(p_v[m].sum(), 1e-20) / max(p_o[m].sum(), 1e-20)))

    return {
        "label": label,
        "align_lag_ms": round(lag / TARGET_SR * 1000, 1),
        "align_corr": round(corr, 3),
        "n_frames": len(recs),
        "band_ratio_55_85_db": band_ratio(55, 85),
        "band_ratio_1000_3000_db": band_ratio(1000, 3000),
        "frames": recs,
    }


# ------------------------------------------------------------ 分箱汇总

BINS = [(45, 65), (65, 80), (80, 95), (95, 115), (115, 140),
        (140, 175), (175, 220), (220, 300), (300, 500)]


def summarize(rows: list[dict]) -> list[dict]:
    allf = []
    for r in rows:
        for fr in r.get("frames", []):
            allf.append(fr)
    out = []
    for lo, hi in BINS:
        sub = [f for f in allf if lo <= f["f0"] < hi]
        if len(sub) < 8:
            out.append({"f0_lo": lo, "f0_hi": hi, "n": len(sub)})
            continue
        out.append({
            "f0_lo": lo, "f0_hi": hi, "n": len(sub),
            "h1h2_voc_med": round(float(np.median([s["h1h2_voc"] for s in sub])), 2),
            "h1h2_org_med": round(float(np.median([s["h1h2_org"] for s in sub])), 2),
            "h1h3_voc_med": round(float(np.median([s["h1h3_voc"] for s in sub])), 2),
            "h1h3_org_med": round(float(np.median([s["h1h3_org"] for s in sub])), 2),
        })
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    here = Path(__file__).parent
    out_json = Path(args.out) if args.out else here / "lowfreq_result.json"

    pairs = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    rows = []
    for it in pairs:
        try:
            rows.append(analyze_pair(Path(it["original"]), Path(it["vocals"]),
                                     Path(it["f0csv"]), it.get("label", "")))
        except Exception as exc:
            rows.append({"label": it.get("label", ""), "error": f"{type(exc).__name__}: {exc}"})

    payload = {"pairs": rows, "summary": summarize(rows)}
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md = out_json.with_suffix(".md")
    L = ["# 低频传递检查", "",
         "H1/H2 为基频与二次谐波的幅值比（dB）。生理预期：低音区 H1 应强于 H2（正值或接近 0）。",
         "若人声轨在某频段 H1/H2 突然大幅走低、而原曲不走低，即为分离器高通痕迹。", "",
         "| F0 区间 (Hz) | 帧数 | 人声 H1/H2 | 原曲 H1/H2 | 人声 H1/H3 | 原曲 H1/H3 |",
         "|---|---|---|---|---|---|"]
    for b in payload["summary"]:
        if b.get("n", 0) < 8:
            L.append(f"| {b['f0_lo']}–{b['f0_hi']} | {b['n']} | (样本不足) | | | |")
        else:
            L.append(f"| {b['f0_lo']}–{b['f0_hi']} | {b['n']} | {b['h1h2_voc_med']} | "
                     f"{b['h1h2_org_med']} | {b['h1h3_voc_med']} | {b['h1h3_org_med']} |")
    L += ["", "## 各曲目对齐与频带能量比（人声/原曲，dB）", "",
          "| 曲目 | 时移(ms) | 相关 | 帧数 | 55–85Hz | 1–3kHz |", "|---|---|---|---|---|---|"]
    for r in rows:
        if r.get("error"):
            L.append(f"| {r['label']} | ERROR: {r['error']} | | | | |")
        else:
            L.append(f"| {r['label']} | {r['align_lag_ms']} | {r['align_corr']} | {r['n_frames']} | "
                     f"{r['band_ratio_55_85_db']} | {r['band_ratio_1000_3000_db']} |")
    md.write_text("\n".join(L) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
