#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""find_song_in_fullshow.py —— 用「色度（chroma）滑动匹配」在整场录音里找一首歌

为什么不用转写：Whisper 对「唱」的识别很差（30 分钟只出 871 字，几乎全是说话），
歌词匹配不可靠。改用音高类别（chroma）做旋律指纹：

  1 参考音：一首已知的该曲录音（单曲文件）
  2 目标音：整场录音（或整场的某几段）
  3 两边都算 12 维 chroma（0.5 秒一帧），参考做归一化后滑动相关
  4 输出相似度最高的若干时间点（含相似度分值）

用法：
  python -X utf8 project_b/find_song_in_fullshow.py --ref <参考音频> --target <整场音频> [--top 5]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf


def load_mono(path: Path, sr: int = 22050) -> np.ndarray:
    y, s = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if s != sr:
        # 简单线性重采样（够用：只做指纹）
        n = int(len(y) * sr / s)
        idx = np.linspace(0, len(y) - 1, n)
        y = np.interp(idx, np.arange(len(y)), y)
    return y.astype(np.float32)


def chroma(y: np.ndarray, sr: int = 22050, hop: float = 0.5, win: float = 1.0) -> np.ndarray:
    h = int(hop * sr)
    w = int(win * sr)
    out = []
    for i in range(0, max(1, len(y) - w), h):
        fr = y[i:i + w] * np.hanning(w)
        spec = np.abs(np.fft.rfft(fr)) ** 2
        freqs = np.fft.rfftfreq(len(fr), 1 / sr)
        mask = (freqs >= 60) & (freqs <= 2000)
        f = freqs[mask]
        p = spec[mask]
        midi = 69 + 12 * np.log2(np.maximum(f, 1e-6) / 440.0)
        pc = np.mod(np.round(midi).astype(int), 12)
        ch = np.zeros(12)
        for k in range(12):
            ch[k] = p[pc == k].sum()
        n = np.linalg.norm(ch)
        out.append(ch / n if n > 0 else ch)
    return np.array(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--max-ref-sec", type=float, default=120.0)
    args = ap.parse_args()

    ref = load_mono(Path(args.ref))[: int(args.max_ref_sec * 22050)]
    tgt = load_mono(Path(args.target))
    print(f"参考 {len(ref)/22050/60:.1f} 分钟 | 目标 {len(tgt)/22050/60:.1f} 分钟")

    c_ref = chroma(ref)
    c_tgt = chroma(tgt)
    n = len(c_ref)
    if n < 4 or len(c_tgt) < n:
        print("素材太短"); return 2

    # 滑动归一化相关（逐帧点积，参考已单位化）
    scores = []
    for i in range(len(c_tgt) - n):
        seg = c_tgt[i:i + n]
        norms = np.linalg.norm(seg, axis=1) + 1e-9
        sim = float(np.mean(np.sum(seg * c_ref, axis=1) / norms))
        scores.append(sim)
    scores = np.array(scores)

    # 找局部峰
    peaks = []
    for i in range(1, len(scores) - 1):
        if scores[i] >= scores[i - 1] and scores[i] >= scores[i + 1]:
            peaks.append((float(scores[i]), i * 0.5))
    peaks.sort(reverse=True)

    print("Top 匹配（相似度, 起点秒 → mm:ss）:")
    shown = 0
    for s, t in peaks:
        print(f"  {s:.3f}  {t:7.1f}s  ({int(t//60):02d}:{int(t%60):02d})")
        shown += 1
        if shown >= args.top:
            break
    if peaks and peaks[0][0] < 0.5:
        print("提示：最高相似度 <0.5，可能未唱或录音差异过大")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
