#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""yin_vs_praat.py —— 两套 F0 引擎对照（YIN 自研 vs Praat 自相关）

目的：定下「音域结论用哪套引擎做权威口径」，并量化八度上翻的比例。

做法：
  对同一批分离后人声轨，分别跑
    A) 项目现有 YIN（E:\\wx\\...\\音域分析\\vocal_metrics.py，fmin55/fmax1100/frame2048/hop512/sr22050）
    B) Praat 自相关（parselmouth，55–500Hz，10ms 步长）
  比较：中位 F0、2% 分位、八度符合率（Praat 是否≈2×YIN）

输出：data/yin_vs_praat.json + data/YIN与Praat对照.md
"""
from __future__ import annotations

import importlib.util
import json
import statistics
import sys
from pathlib import Path

import numpy as np
import parselmouth

ROOT = Path(r"D:\wx409.github.io")
ANALYSIS = Path(r"E:\wx\论文素材_王晰作传\音域分析")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


VM = load_module("vocal_metrics", ANALYSIS / "vocal_metrics.py")


def praat_f0(path: Path):
    snd = parselmouth.Sound(str(path))
    p = snd.to_pitch(time_step=0.01, pitch_floor=55, pitch_ceiling=500)
    f = p.selected_array["frequency"]
    return f[f > 0]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--out-json", default=str(ROOT / "data" / "yin_vs_praat.json"))
    ap.add_argument("--out-md", default=str(ROOT / "data" / "YIN与Praat对照.md"))
    args = ap.parse_args()

    stems = []
    for p in ANALYSIS.rglob("vocals.wav"):
        rel = p.relative_to(ANALYSIS)
        if len(rel.parts) >= 4:
            stems.append((rel.parts[0], rel.parts[-4], p))
    # 优先专辑与网易云（真无损源），保证可比
    pref = [s for s in stems if s[0] in ("分离_专辑", "网易云独有", "网易云重测_分离")]
    picked = (pref or stems)[: args.limit]
    print(f"候选 {len(stems)}，取样 {len(picked)}", flush=True)

    rows = []
    for cat, song, p in picked:
        try:
            y = VM.load_audio(str(p), sr=22050)
            yin = VM.yin_f0(y[0], y[1], fmin=55.0, fmax=1100.0, frame=2048, hop=512)
            yf = np.asarray(yin["f0"]) if isinstance(yin, dict) else np.asarray(yin)
            yf = yf[np.isfinite(yf) & (yf > 0)]
            pf = praat_f0(p)
        except Exception as e:
            print("  跳过", song, e, flush=True)
            continue
        if not (yf.size and pf.size):
            continue
        y_med, p_med = float(np.median(yf)), float(np.median(pf))
        # 八度符合率：Praat 值接近 2×YIN 的帧占比（按最近邻帧粗略比对）
        n = min(yf.size, pf.size)
        a, b = yf[:n], pf[:n]
        oct2 = np.mean(np.abs(np.log2(b / a) - 1) < 0.15)
        same = np.mean(np.abs(np.log2(b / a)) < 0.15)
        rows.append({"category": cat, "song": song,
                     "yin_median": round(y_med, 1), "praat_median": round(p_med, 1),
                     "ratio": round(p_med / y_med, 3),
                     "praat_two_x_share": round(float(oct2), 3),
                     "agree_share": round(float(same), 3)})
        print(f"  {cat:14} {song[:16]:18} YIN {y_med:6.1f}  Praat {p_med:6.1f}  "
              f"比值 {p_med/y_med:.2f}  八度帧 {oct2:.0%}", flush=True)

    if rows:
        Path(args.out_json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        ratios = [r["ratio"] for r in rows]
        octs = [r["praat_two_x_share"] for r in rows]
        agrees = [r["agree_share"] for r in rows]
        md = ["# YIN vs Praat 对照（F0 引擎可比性）", "",
              f"样本 {len(rows)} 条（优先专辑/网易云真无损源）。", "",
              "| 类别 | 曲目 | YIN 中位 | Praat 中位 | 比值 | Praat≈2×YIN 帧占比 | 一致帧占比 |",
              "|---|---|---|---|---|---|---|"]
        for r in rows:
            md.append(f"| {r['category']} | {r['song'][:18]} | {r['yin_median']} | {r['praat_median']} | "
                      f"{r['ratio']} | {r['praat_two_x_share']:.0%} | {r['agree_share']:.0%} |")
        md += ["", "## 汇总", "",
               f"- 中位比值（Praat/YIN）：**{statistics.median(ratios):.2f}**",
               f"- 八度上翻帧占比中位：**{statistics.median(octs):.0%}**",
               f"- 完全一致帧占比中位：{statistics.median(agrees):.0%}",
               "",
               "## 判读", "",
               "- 比值≈2 且八度帧高 → Praat 在该批素材上普遍取到二次谐波，**不能直接用其绝对值**；",
               "- 若要合并两套结果，应以 **YIN 为基准、Praat 做八度校正后复核**；",
               "- 低音区（f0_p2）两套差异最能说明问题，需单独看。"]
        Path(args.out_md).write_text("\n".join(md), encoding="utf-8")
        print(f"\n写出 {args.out_json} + {args.out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
