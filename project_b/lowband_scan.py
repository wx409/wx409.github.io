# -*- coding: utf-8 -*-
"""lowband_scan.py —— 40–70Hz 低带命中批处理（harmonic_ladder 的批量化）

命中条件（每帧）：
  1. 40–70Hz 内有局部峰 f0（不在带边）；
  2. 2f0、3f0 附近各有局部峰，且与 f0 的整数倍偏差 <4%；
  3. 三次谐波中至少两个与最强谐波相差不超过 12/15 dB；
  4. 最强谐波高于该帧 40–300Hz 中位数 10 dB；
  5. 基频弱于较强的高次谐波至少 2 dB（基频缺失型）。

命中帧合并为事件（允许 2 帧断点，≥0.2s）。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal as ss

FMIN, FMAX = 40.0, 70.0
NPERSEG = 8192
HOP = 1600
MIN_DUR = 0.2
GAP_TOL = 2


def runs_of(mask, gap_tol=GAP_TOL):
    out = []
    i, n = 0, len(mask)
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j = i
        while j < n:
            if mask[j]:
                j += 1
                continue
            k = j
            while k < n and k - j <= gap_tol and not mask[k]:
                k += 1
            if k < n and mask[k] and k - j <= gap_tol:
                j = k + 1
            else:
                break
        out.append((i, j))
        i = j
    return out


def _peak_near(P, f, freq, reach=2):
    idx = np.searchsorted(f, freq)
    idx = np.clip(idx, reach, len(f) - reach - 1)
    t = np.arange(P.shape[1])
    vals = np.maximum.reduce([P[idx + d, t] for d in range(-reach, reach + 1)])
    # 取最大值对应的 bin（用于频率偏差检查）
    stack = np.stack([P[idx + d, t] for d in range(-reach, reach + 1)], axis=0)
    which = stack.argmax(axis=0) - reach
    peak_bin = idx + which
    return vals, f[peak_bin], peak_bin


def _amp_at(f, p, freq):
    if freq <= 0 or freq >= f[-1]:
        return None
    i = int(np.searchsorted(f, freq))
    if i < 1 or i >= len(f) - 1:
        return None
    y = np.log(np.maximum(p[i - 1:i + 2], 1e-30))
    den = y[0] - 2 * y[1] + y[2]
    d = 0.5 * (y[0] - y[2]) / den if abs(den) > 1e-12 else 0.0
    d = float(np.clip(d, -0.5, 0.5))
    return float(y[1] - 0.25 * (y[0] - y[2]) * d)


def _odd_even(P, f, ti, f0):
    """事件中帧的奇次−偶次谐波差（dB）。真低音层接近 0；八度伪影显著为负。"""
    p = P[:, ti]
    levels = []
    for k in range(1, 7):
        v = _amp_at(f, p, k * f0)
        levels.append(10 * v / np.log(10) if v is not None else None)
    odd = [levels[k] for k in (0, 2, 4) if levels[k] is not None]
    even = [levels[k] for k in (1, 3, 5) if levels[k] is not None]
    if not odd or not even:
        return None
    return round(float(np.mean(odd) - np.mean(even)), 1)


def scan(path, fmin=FMIN, fmax=FMAX, min_dur=MIN_DUR, odd_even_min=-3.0,
         mid_db=3.0, max_rel_db=12.0, f0_max=66.0, max_dur=1.0):

    x, sr = sf.read(path, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    f, t, Z = ss.stft(x, fs=sr, window='hann', nperseg=NPERSEG,
                      noverlap=NPERSEG - HOP, detrend='constant')
    P = np.abs(Z) ** 2
    band = (f >= 40) & (f <= 300)
    f, P = f[band], P[band]
    lo = (f >= fmin) & (f <= fmax)
    f_lo, P_lo = f[lo], P[lo]
    T = P.shape[1]
    ar = np.arange(T)

    i0 = P_lo.argmax(axis=0)
    f0 = f_lo[i0]
    L0 = P_lo[i0, ar]

    local_peak = ((i0 > 0) & (i0 < len(f_lo) - 1) &
                  (P_lo[i0, ar] >= P_lo[np.maximum(i0 - 1, 0), ar]) &
                  (P_lo[i0, ar] >= P_lo[np.minimum(i0 + 1, len(f_lo) - 1), ar]))

    L2, f2, b2 = _peak_near(P, f, 2 * f0)
    L3, f3, b3 = _peak_near(P, f, 3 * f0)

    dev2 = np.abs(f2 - 2 * f0) / np.maximum(2 * f0, 1e-9)
    dev3 = np.abs(f3 - 3 * f0) / np.maximum(3 * f0, 1e-9)
    maxH = np.maximum.reduce([L0, L2, L3])
    floor = np.median(P, axis=0)
    mid = (f >= 100) & (f <= 400)
    midE = P[mid].max(axis=0)
    mid_ok = midE > (np.median(midE) * 10 ** (mid_db / 10))
    song_max = float(maxH.max())
    level_ok = maxH > song_max * 10 ** (-max_rel_db / 10)

    hit = (local_peak &
           (f0 > fmin + 2) & (f0 < fmax - 2) & (f0 < f0_max) &
           (L2 > maxH * 10 ** (-12 / 10)) &
           (L3 > maxH * 10 ** (-15 / 10)) &
           (maxH > floor * 10 ** (10 / 10)) &
           (L0 < np.maximum(L2, L3) * 10 ** (-2 / 10)) &
           (dev2 < 0.04) & (dev3 < 0.04) &
           mid_ok & level_ok)

    events = []
    for a, b in runs_of(hit):
        dur = (b - a) * HOP / sr
        if dur < min_dur or dur > max_dur:
            continue
        ti = a + (b - a) // 2
        oe = _odd_even(P, f, ti, float(np.median(f0[a:b])))
        if oe is None or oe < odd_even_min:
            continue
        events.append(dict(
            t_start=round(float(t[a]), 2), dur_s=round(float(dur), 2),
            f0_hz=round(float(np.median(f0[a:b])), 1),
            odd_minus_even_db=oe, n_frames=int(b - a)))
    return dict(file=str(path), duration_s=round(len(x) / sr, 1),
                n_hits=len(events), events=events)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True)
    ap.add_argument('--out', default='')
    args = ap.parse_args()
    res = scan(Path(args.file))
    out = Path(args.out) if args.out else Path(args.file).with_suffix('.lowband.json')
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(res['file'], res['n_hits'], res['events'][:5])


if __name__ == '__main__':
    main()
