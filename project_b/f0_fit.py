"""f0_fit.py —— 扫频拟合：判断这段频谱的谐波间距是 61.8 还是 123.6

做法
----
对每个候选 F0（45–140 Hz，步长 0.05），计算 k=1..6 谐波处（±1.2% 容差，容忍微漂）
的功率和，作为该 F0 的「解释力」。
谁的解释力高，这段频谱的周期就是谁。

关键对照
--------
把 50–72 Hz 段的最优与 110–135 Hz 段的最优并排比。
若 61.8 优于 123.6，说明存在真实的 61.8 周期性成分（即基频缺失型低音层）；
若 123.6 明显更优，说明只是上八度读数。
"""
import json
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

HALF = 0.45
EVENTS = [
    ("QQ 160.1s", 160.25, {"混音": QQ_RAW, "人声轨": QQ_VOC, "伴奏轨": QQ_NOV}),
    ("QQ 205.2s", 205.40, {"混音": QQ_RAW, "人声轨": QQ_VOC, "伴奏轨": QQ_NOV}),
    ("MV 153.0s", 153.15, {"混音": MV_RAW, "人声轨": MV_VOC, "伴奏轨": MV_NOV}),
    ("MV 198.2s", 198.35, {"混音": MV_RAW, "人声轨": MV_VOC, "伴奏轨": MV_NOV}),
]


def load(p, center):
    info = sf.info(p)
    sr = info.samplerate
    n = int(2 * HALF * sr)
    x, sr = sf.read(p, start=int(max(0, center - HALF) * sr), frames=n,
                    dtype="float64", always_2d=True)
    return x.mean(axis=1), sr


def score(f, p, f0, kmax=6):
    """k*F0 处取峰值功率（±1.2% 容差），取兆分贝后求和。"""
    tot = 0.0
    used = 0
    for k in range(1, kmax + 1):
        fc = k * f0
        if fc >= f[-1]:
            break
        w = max(0.012 * fc, 1.5)
        m = (f >= fc - w) & (f <= fc + w)
        if not np.any(m):
            continue
        tot += 10 * np.log10(max(p[m].max(), 1e-30))
        used += 1
    return tot / used if used else -np.inf


def best_in(f, p, lo, hi, step=0.05):
    grid = np.arange(lo, hi, step)
    vals = [score(f, p, g) for g in grid]
    i = int(np.argmax(vals))
    return round(float(grid[i]), 2), round(float(vals[i]), 2)


def analyze(path, center):
    x, sr = load(path, center)
    nperseg = min(8192, len(x))
    f, p = signal.welch(x, fs=sr, window="hann", nperseg=nperseg,
                        noverlap=nperseg // 2, detrend="constant")
    lo_f, lo_s = best_in(f, p, 50.0, 72.0)
    hi_f, hi_s = best_in(f, p, 110.0, 136.0)
    return {
        "best_low_hz": lo_f, "best_low_score_db": lo_s,
        "best_high_hz": hi_f, "best_high_score_db": hi_s,
        "low_minus_high_db": round(lo_s - hi_s, 2),
    }


res = {}
for label, center, sigs in EVENTS:
    res[label] = {}
    for name, path in sigs.items():
        try:
            res[label][name] = analyze(path, center)
        except Exception as exc:
            res[label][name] = {"error": f"{type(exc).__name__}: {exc}"}

Path(__file__).with_name("f0_fit.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

L = ["# 扫频拟合：谐波间距是 61.8 还是 123.6", "",
     "`低−高` > 0 表示 50–72Hz 的 F0 更能解释频谱（真 61.8 成分）；",
     "`低−高` < 0 表示 110–136Hz 更优（上八度读数）。", "",
     "| 事件 | 信号 | 低段最优 F0 | 其解释力 | 高段最优 F0 | 其解释力 | 低−高 |",
     "|---|---|---|---|---|---|---|"]
for label, d in res.items():
    for name, r in d.items():
        if "error" in r:
            L.append(f"| {label} | {name} | ERROR | | | | |")
            continue
        L.append(f"| {label} | {name} | {r['best_low_hz']} | {r['best_low_score_db']} | "
                 f"{r['best_high_hz']} | {r['best_high_score_db']} | {r['low_minus_high_db']} |")
Path(__file__).with_name("f0_fit.md").write_text("\n".join(L) + "\n", encoding="utf-8")
