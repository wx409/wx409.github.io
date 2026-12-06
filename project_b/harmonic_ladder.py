"""harmonic_ladder.py —— 谐波梯检验：判断 61.8Hz 是独立低音层，还是上八度成分

原理
----
若存在一个真实的 61.8Hz 周期性声源，其谐波列为：
    61.8, 123.6, 185.4, 247.2, 309.0, 370.8, 432.6, 494.4  （奇次 + 偶次齐全）

若实际声源是 123.6Hz（B2），其谐波列只有：
    123.6, 247.2, 370.8, 494.4                              （只有偶次）

因此关键判据是**奇次谐波（61.8 / 185.4 / 309 / 432.6）的相对强度**：
  - 奇次与偶次接近 → 存在真实的 61.8Hz 低音层
  - 奇次显著低于偶次 → 只有上八度成分，61.8 是半频/次谐波读数

在三条信号上分别测：混音、分离人声、分离伴奏。
因为 demucs 可能把 61.8 层划到伴奏轨——只在人声轨上测会漏。
"""
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

BASE = r"E:\wx\lunwen_verify"
MV_RAW = r"E:\wx\论文素材_王晰作传\音域分析\场次音频\_核验素材_20260911_多听有益B1\录音室MV_BV1zG411f72T_BV1zG411f72T.wav"
QQ_RAW = BASE + r"\qq_mtv.wav"
QQ_VOC = BASE + r"\sep\htdemucs\qq_mtv\vocals.wav"
QQ_NOV = BASE + r"\sep\htdemucs\qq_mtv\no_vocals.wav"
MV_VOC = BASE + r"\sep\htdemucs\录音室MV_BV1zG411f72T_BV1zG411f72T\vocals.wav"
MV_NOV = BASE + r"\sep\htdemucs\录音室MV_BV1zG411f72T_BV1zG411f72T\no_vocals.wav"

F0 = 61.8
HALF = 0.45   # 窗口半宽（秒）

EVENTS = [
    ("QQ 160.1s", 160.25, {"混音": QQ_RAW, "人声轨": QQ_VOC, "伴奏轨": QQ_NOV}),
    ("QQ 205.2s", 205.40, {"混音": QQ_RAW, "人声轨": QQ_VOC, "伴奏轨": QQ_NOV}),
    ("MV 153.0s", 153.15, {"混音": MV_RAW, "人声轨": MV_VOC, "伴奏轨": MV_NOV}),
    ("MV 198.2s", 198.35, {"混音": MV_RAW, "人声轨": MV_VOC, "伴奏轨": MV_NOV}),
]


def amp_at(f, p, freq):
    if freq <= 0 or freq >= f[-1]:
        return None
    i = int(np.searchsorted(f, freq))
    if i < 1 or i >= len(f) - 1:
        return None
    y = np.log(np.maximum(p[i - 1:i + 2], 1e-30))
    den = (y[0] - 2 * y[1] + y[2])
    d = 0.5 * (y[0] - y[2]) / den if abs(den) > 1e-12 else 0.0
    d = float(np.clip(d, -0.5, 0.5))
    return float(y[1] - 0.25 * (y[0] - y[2]) * d)


def ladder(path, center):
    info = sf.info(path)
    sr = info.samplerate
    t0 = max(0.0, center - HALF)
    n = int(2 * HALF * sr)
    x, sr = sf.read(path, start=int(t0 * sr), frames=n, dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    if len(x) < 4096:
        return {"error": "window too short"}
    nperseg = min(8192, len(x))
    f, p = signal.welch(x, fs=sr, window="hann", nperseg=nperseg,
                        noverlap=nperseg // 2, detrend="constant")
    levels = {}
    for k in range(1, 9):
        v = amp_at(f, p, k * F0)
        levels[k] = round(10 * v / np.log(10), 1) if v is not None else None   # ln→dB(功率)
    vals = [levels[k] for k in range(1, 9) if levels[k] is not None]
    top = max(vals) if vals else None
    rel = {k: (round(levels[k] - top, 1) if levels[k] is not None and top is not None else None)
           for k in levels}
    odd = [rel[k] for k in (1, 3, 5, 7) if rel[k] is not None]
    even = [rel[k] for k in (2, 4, 6, 8) if rel[k] is not None]
    delta = round(float(np.mean(odd) - np.mean(even)), 1) if odd and even else None
    return {
        "sr": sr, "nperseg": nperseg,
        "abs_db": levels, "rel_to_max_db": rel,
        "odd_mean_rel": round(float(np.mean(odd)), 1) if odd else None,
        "even_mean_rel": round(float(np.mean(even)), 1) if even else None,
        "odd_minus_even_db": delta,
    }


res = {}
for label, center, sigs in EVENTS:
    res[label] = {"center_s": center, "f0": F0, "half_window_s": HALF, "signals": {}}
    for name, path in sigs.items():
        try:
            res[label]["signals"][name] = ladder(path, center)
        except Exception as exc:
            res[label]["signals"][name] = {"error": f"{type(exc).__name__}: {exc}"}

Path(__file__).with_name("harmonic_ladder.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

# 控制台可读表
lines = ["# 谐波梯检验（F0=61.8Hz 假设）", "",
         "`奇−偶` = 奇次谐波均值 − 偶次谐波均值（相对最强谐波的 dB）。",
         "接近 0 → 存在真实 61.8Hz 低音层；显著为负 → 只有上八度成分。", ""]
for label, d in res.items():
    lines.append(f"## {label}（窗 ±{HALF}s）")
    lines.append("")
    lines.append("| 信号 | k1 61.8 | k2 123.6 | k3 185.4 | k4 247.2 | k5 309.0 | k6 370.8 | 奇−偶 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for name, L in d["signals"].items():
        if "error" in L:
            lines.append(f"| {name} | ERROR {L['error']} | | | | | | |")
            continue
        r = L["rel_to_max_db"]
        lines.append("| " + " | ".join([
            name,
            str(r.get(1)), str(r.get(2)), str(r.get(3)),
            str(r.get(4)), str(r.get(5)), str(r.get(6)),
            str(L["odd_minus_even_db"]),
        ]) + " |")
    lines.append("")
Path(__file__).with_name("harmonic_ladder.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
