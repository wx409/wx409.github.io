"""traj_sweep.py —— 逐帧扫频拟合，画 B1 事件前后的 F0 轨迹

为什么不用 CREPE：本机 torchcrepe 在 model 加载处卡死（权重在包内 assets，
但加载路径去拉网络），无法在合理时间内返回。
本方法不依赖任何权重，且与项目的 CREPE 结果在同一处吻合（61.75 vs 61.8–61.9）。

方法
----
每帧 4096 点汉宁窗（44.1k 下 93ms），hop 1024（23ms），FFT 补零到 32768（Δf≈1.35Hz）。
对候选 F0（45–320Hz，步长 0.5）计算 k=1..5 次谐波处功率的平均 dB，取最大者。
用**平均**而非求和，避免偏向谐波更多的低 F0。
"""
import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import soundfile as sf

BASE = r"E:\wx\lunwen_verify"
MV_VOC = BASE + r"\sep\htdemucs\录音室MV_BV1zG411f72T_BV1zG411f72T\vocals.wav"
QQ_VOC = BASE + r"\sep\htdemucs\qq_mtv\vocals.wav"
HERE = Path(__file__).parent

WIN, HOP, NFFT = 4096, 1024, 32768
F0_GRID = np.arange(45.0, 320.0, 0.5)
HALF = 2.5
EVENTS = [
    ("QQ_160.1", QQ_VOC, 160.25),
    ("QQ_205.2", QQ_VOC, 205.40),
    ("MV_153.0", MV_VOC, 153.15),
    ("MV_198.2", MV_VOC, 198.35),
]


def load(path, center, half=HALF):
    info = sf.info(path)
    sr = info.samplerate
    t0 = max(0.0, center - half)
    n = int(2 * half * sr)
    x, sr = sf.read(path, start=int(t0 * sr), frames=n, dtype="float64", always_2d=True)
    return x.mean(axis=1), sr, t0


def frames(x):
    idx = np.arange(0, max(1, len(x) - WIN), HOP)
    w = np.hanning(WIN)
    seg = np.stack([x[i:i + WIN] * w for i in idx])
    return seg, idx


def sweep(seg, sr):
    S = np.abs(np.fft.rfft(seg, n=NFFT, axis=1)) ** 2          # (nframes, nbins)
    S = S.T                                                    # (nbins, nframes)
    df = sr / NFFT
    nb = S.shape[0]
    best = np.full(S.shape[1], -1e9)
    arg = np.zeros(S.shape[1], dtype=int)
    for ci, f0 in enumerate(F0_GRID):
        bins = [int(round(k * f0 / df)) for k in range(1, 6)]
        if max(bins) >= nb:
            break
        vals = 10 * np.log10(np.maximum(S[bins, :], 1e-30)).mean(axis=0)
        m = vals > best
        best[m] = vals[m]
        arg[m] = ci
    return F0_GRID[arg], best


def slope_cents(t, f0, a, b):
    m = (t >= a) & (t <= b) & np.isfinite(f0) & (f0 > 0)
    if m.sum() < 4:
        return None
    y = 1200 * np.log2(f0[m] / 61.8)
    return float(np.polyfit(t[m], y, 1)[0])


def run(label, path, center):
    x, sr, t0 = load(path, center)
    seg, idx = frames(x)
    f0, conf = sweep(seg, sr)
    t = t0 + (idx + WIN / 2) / sr

    rms = np.sqrt((seg ** 2).mean(axis=1))
    active = rms > (np.median(rms) * 0.25)
    low = active & (f0 >= 45) & (f0 < 70)

    # 最长低音段
    best_i, best_n, i = 0, 0, 0
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]:
                j += 1
            if j - i > best_n:
                best_i, best_n = i, j - i
            i = j
        else:
            i += 1

    res = {"label": label, "sr": sr, "frames": int(len(t)),
           "active_frames": int(active.sum()), "low_frames": int(low.sum())}
    if best_n >= 3:
        st, en = float(t[best_i]), float(t[best_i + best_n - 1])
        pre = (t >= st - 0.35) & (t < st) & active
        post = (t > en) & (t <= en + 0.35) & active
        res.update({
            "low_start": round(st, 3), "low_end": round(en, 3),
            "low_dur": round(en - st + HOP / sr, 3),
            "low_median_hz": round(float(np.median(f0[low])), 2),
            "pre_median_hz": round(float(np.median(f0[pre])), 1) if pre.any() else None,
            "post_median_hz": round(float(np.median(f0[post])), 1) if post.any() else None,
            "slope_in_cents_per_s": slope_cents(t, f0, st - 0.35, st),
            "slope_out_cents_per_s": slope_cents(t, f0, en, en + 0.35),
        })

    fig, ax = plt.subplots(figsize=(11, 3.4), dpi=110)
    ax.plot(t[active], f0[active], ".", ms=2.5, color="#444", label="F0（扫频拟合）")
    ax.plot(t[low], f0[low], ".", ms=4.5, color="#d62728", label="45–70 Hz")
    ax.axhline(61.8, ls="--", lw=0.9, color="#1f77b4", label="61.8 Hz")
    ax.set_ylim(40, 330); ax.set_xlim(t[0], t[-1])
    ax.set_xlabel("time (s)"); ax.set_ylabel("F0 (Hz)")
    ax.set_title(f"{label}  F0 轨迹（扫频拟合，±{HALF}s）")
    ax.legend(loc="upper right", fontsize=8); ax.grid(alpha=0.25)
    fig.tight_layout(); fig.savefig(HERE / f"traj_{label}.png"); plt.close(fig)
    return res


results = [run(*e) for e in EVENTS]
(HERE / "traj_sweep.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

L = ["# B1 事件 F0 轨迹（逐帧扫频拟合）", "",
     "判据：嗓音下行到极低音通常滑下去（进入斜率显著为负），器乐点音平进平出。", "",
     "| 事件 | 起点 | 终点 | 时长 | 低音中位 | 进入前中位 | 离开后中位 | 进入斜率 | 离开斜率 |",
     "|---|---|---|---|---|---|---|---|---|"]
for r in results:
    if "low_start" not in r:
        L.append(f"| {r['label']} | 未检出 | | | | | | | |")
        continue
    L.append("| {label} | {low_start}s | {low_end}s | {low_dur}s | {low_median_hz} | {pre_median_hz} | "
             "{post_median_hz} | {slope_in_cents_per_s} | {slope_out_cents_per_s} |".format(**r))
L += ["", "斜率单位：音分/秒。−1200 ≈ 每秒下降一个八度。"]
(HERE / "traj_sweep.md").write_text("\n".join(L) + "\n", encoding="utf-8")
