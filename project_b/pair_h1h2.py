#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pair_h1h2.py —— 用「混音 / 人声轨」同点配对切片，检验 demucs 的低频保真

为什么用配对切片而不是整曲
--------------------------
项目已有 `音域分析/听辨样本/` 下的成对切片，文件名自带音高与时间点
（如 `像雾像雨又像风_E2_81.9Hz_t93.8_混音.wav` / `..._人声轨.wav`）。
同一点、同一段、同长度的两份信号，可以直接比较**每个谐波**被分离器改动了多少。

核心指标（避免被伴奏污染）
--------------------------
    单谐波衰减   att_k = 20·log10( H_k^人声 / H_k^混音 )
    归一化衰减   rel_1 = att_1 − att_3      ← 主判据

取第 3 谐波做基准，是因为它通常已远高于任何高通截止频率，
用它抵消整体的电平差，剩下的就是**频率相关**的那部分衰减。
若分离器在低频有高通，rel_1 会在低 F0 处显著为负、高 F0 处接近 0。

旁证：H1/H2 在混音与人声轨中的差异。
生理预期：低音区 H1 应强于 H2；若人声轨该比值明显低于混音，即为缺基频。

用法
----
    python -X utf8 pair_h1h2.py --dir "E:\\wx\\...\\听辨样本" --out result.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from scipy import signal
import soundfile as sf

TARGET_SR = 22050
NPERSEG = 8192
F0_RE = re.compile(r"(\d+(?:\.\d+)?)\s*Hz")
# 文件名里的音高有两种写法：
#   像雾像雨又像风_E2_81.9Hz          → 音符与频率之间隔了下划线
#   低_静止了的夜晚_A#158.2Hz          → 音符紧贴频率（A#1 + 58.2），必须剥掉八度数字
NOTE_ADJACENT = re.compile(r"([A-G]#?)(\d)(\d+(?:\.\d+)?)$")
TRAILING_NUM = re.compile(r"(\d+(?:\.\d+)?)$")


def parse_f0(name: str) -> float | None:
    if "Hz" not in name:
        return None
    pre = name.split("Hz")[0].strip()
    m = NOTE_ADJACENT.search(pre)
    if m:
        return float(m.group(3))
    m = TRAILING_NUM.search(pre)
    if m:
        return float(m.group(1))
    m = F0_RE.search(name)
    return float(m.group(1)) if m else None


def load_mono(path: Path, target_sr: int = TARGET_SR) -> np.ndarray:
    x, sr = sf.read(str(path), dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    if sr != target_sr:
        g = math.gcd(int(target_sr), int(sr))
        x = signal.resample_poly(x, target_sr // g, sr // g)
    return x


def spectrum(x: np.ndarray):
    f, p = signal.welch(x, fs=TARGET_SR, window="hann", nperseg=min(NPERSEG, len(x)),
                        noverlap=min(NPERSEG, len(x)) // 2, detrend="constant",
                        scaling="density")
    return f, p


def amp_at(f: np.ndarray, p: np.ndarray, freq: float) -> float | None:
    """在给定频率处取幅值（sqrt of PSD），三点抛物线的对数域插值。"""
    if freq <= 0 or freq >= f[-1]:
        return None
    i = int(np.searchsorted(f, freq))
    if i < 1 or i >= len(f) - 1:
        return None
    y = np.log(np.maximum(p[i - 1:i + 2], 1e-24)) * 0.5
    den = (y[0] - 2 * y[1] + y[2])
    d = 0.5 * (y[0] - y[2]) / den if abs(den) > 1e-12 else 0.0
    d = float(np.clip(d, -0.5, 0.5))
    return float(math.exp(y[1] - 0.25 * (y[0] - y[2]) * d))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--max-f0", type=float, default=400.0,
                    help="只处理 F0 低于此值的样本（默认专注低音区，高音样本作对照请调大）")
    args = ap.parse_args(argv)

    here = Path(__file__).parent
    out_json = Path(args.out) if args.out else here / "pair_h1h2_result.json"
    root = Path(args.dir)

    mixes = [p for p in root.rglob("*_混音*.wav")]
    # 人声轨可能和混音不在同一目录（如 xxx_人声轨_20260917\），先建全局索引
    voc_index = {}
    for vp in root.rglob("*_人声轨*.wav"):
        key = vp.name.split("_人声轨")[0]
        voc_index.setdefault(key, vp)
    rows = []
    for mp in mixes:
        stem = mp.stem.split("_混音")[0]
        vp = voc_index.get(stem)
        if vp is None:
            continue
        f0 = parse_f0(mp.name)
        if f0 is None:
            continue
        if f0 > args.max_f0:
            continue
        try:
            xm, xv = load_mono(mp), load_mono(vp)
            n = min(len(xm), len(xv))
            if n < 2048:
                continue
            fm, pm = spectrum(xm[:n])
            fv, pv = spectrum(xv[:n])
            H = {}
            ok = True
            for k in (1, 2, 3, 4):
                a = amp_at(fm, pm, k * f0)
                b = amp_at(fv, pv, k * f0)
                if a is None or b is None or a <= 0 or b <= 0:
                    ok = False
                    break
                H[k] = (a, b)
            if not ok:
                continue
            att = {k: 20 * math.log10(H[k][1] / H[k][0]) for k in H}
            h1h2_mix = 20 * math.log10(H[1][0] / H[2][0])
            h1h2_voc = 20 * math.log10(H[1][1] / H[2][1])
            rows.append({
                "name": stem,
                "f0_hz": f0,
                "att_h1_db": round(att[1], 2),
                "att_h2_db": round(att[2], 2),
                "att_h3_db": round(att[3], 2),
                "rel_h1_db": round(att[1] - att[3], 2),
                "rel_h2_db": round(att[2] - att[3], 2),
                "h1h2_mix_db": round(h1h2_mix, 2),
                "h1h2_voc_db": round(h1h2_voc, 2),
                "dh1h2_db": round(h1h2_voc - h1h2_mix, 2),
            })
        except Exception as exc:
            rows.append({"name": stem, "f0_hz": f0, "error": f"{type(exc).__name__}: {exc}"})

    rows = [r for r in rows if "error" not in r]
    rows.sort(key=lambda r: r["f0_hz"])

    # 分箱汇总
    bins = [(50, 70), (70, 85), (85, 100), (100, 120), (120, 150),
            (150, 200), (200, 300), (300, 500), (500, 1200)]
    summ = []
    for lo, hi in bins:
        sub = [r for r in rows if lo <= r["f0_hz"] < hi]
        if len(sub) < 3:
            summ.append({"f0_lo": lo, "f0_hi": hi, "n": len(sub)})
            continue
        summ.append({
            "f0_lo": lo, "f0_hi": hi, "n": len(sub),
            "rel_h1_med": round(float(np.median([s["rel_h1_db"] for s in sub])), 2),
            "rel_h2_med": round(float(np.median([s["rel_h2_db"] for s in sub])), 2),
            "dh1h2_med": round(float(np.median([s["dh1h2_db"] for s in sub])), 2),
            "att_h3_med": round(float(np.median([s["att_h3_db"] for s in sub])), 2),
        })

    payload = {"dir": str(root), "n_pairs": len(rows), "rows": rows, "summary": summ}
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md = out_json.with_suffix(".md")
    L = ["# 配对切片：demucs 低频保真检验", "",
         f"样本：{len(rows)} 组（同一时点的「混音 / 人声轨」）", "",
         "**主判据 `rel_h1`** = 基频衰减 − 三次谐波衰减（dB）。",
         "取三次谐波作基准，抵消整体电平差，剩下的就是频率相关的那部分。",
         "若分离器在低频有高通：F0 越低，rel_h1 越负；高 F0 处应接近 0。", "",
         "| F0 区间 (Hz) | 组数 | rel_h1 | rel_h2 | Δ(H1/H2) | 三次谐波绝对衰减 |",
         "|---|---|---|---|---|---|"]
    for b in summ:
        if b.get("n", 0) < 3:
            L.append(f"| {b['f0_lo']}–{b['f0_hi']} | {b['n']} | 样本不足 | | | |")
        else:
            L.append(f"| {b['f0_lo']}–{b['f0_hi']} | {b['n']} | {b['rel_h1_med']} | "
                     f"{b['rel_h2_med']} | {b['dh1h2_med']} | {b['att_h3_med']} |")
    L += ["", "## 逐条明细（按 F0 升序，前 40 条）", "",
          "| 样本 | F0 | rel_h1 | Δ(H1/H2) |", "|---|---|---|---|"]
    for r in rows[:40]:
        L.append(f"| {r['name']} | {r['f0_hz']} | {r['rel_h1_db']} | {r['dh1h2_db']} |")
    md.write_text("\n".join(L) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
