#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quality_baseline.py —— 王晰音质基线（Praat 指标，跑在分离后人声轨上）

为什么必须在分离轨上跑：
  实测混音 HNR 只有 2–6 dB（几乎全是伴奏/房间声），分离轨可达 12 dB 以上；
  F0 在混音上还会锁到乐器（同曲 157Hz vs 185Hz）。见 docs/声学分析程序评审_20261130.md §8。

指标（parselmouth 0.4.7）：
  F0 中位/2%分位（Praat 自相关，与 YIN 不同引擎，可交叉校验）
  HNR（dB）、jitter(local)、shimmer(local)、F1/F2/F3 中位、RMS(dBFS)

输出：
  data/quality_baseline.json   每条一条记录
  data/音质基线.md              按类别汇总（中位/IQR/样本数）

用法：
  python -X utf8 project_b/quality_baseline.py --limit 40          # 抽样
  python -X utf8 project_b/quality_baseline.py --limit 0           # 全量（慢）
  python -X utf8 project_b/quality_baseline.py --category 场次音频
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call

sys.path.insert(0, r"D:\wx409.github.io")
try:
    from lib import paths as LP
except Exception:
    LP = None

ROOT = Path(r"D:\wx409.github.io")
ANALYSIS = LP.ANALYSIS if LP else Path(r"E:\wx\论文素材_王晰作传\音域分析")


def index_stems():
    """返回 [(类别, 曲名, vocals.wav)]；类别取 音域分析 下第一层目录名。"""
    out = []
    for p in ANALYSIS.rglob("vocals.wav"):
        try:
            rel = p.relative_to(ANALYSIS)
        except ValueError:
            continue
        parts = rel.parts
        if len(parts) < 4:
            continue
        cat = parts[0]
        # <曲名>/htdemucs/input_ascii/vocals.wav → 曲名 = -4
        song = parts[-4] if len(parts) >= 4 else p.stem
        out.append((cat, song, p))
    return out


def metrics(path: Path) -> dict:
    snd = parselmouth.Sound(str(path))
    rec = {"dur_s": round(snd.duration, 1)}
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=55, pitch_ceiling=500)
    f0 = pitch.selected_array["frequency"]
    f0 = f0[f0 > 0]
    if f0.size:
        rec["f0_median"] = round(float(np.median(f0)), 1)
        rec["f0_p2"] = round(float(np.percentile(f0, 2)), 1)
    try:
        harm = snd.to_harmonicity_cc(minimum_pitch=55.0, time_step=0.01)
        vals = harm.values[harm.values > -200]
        rec["hnr_db"] = round(float(np.median(vals)), 2) if vals.size else None
    except Exception:
        rec["hnr_db"] = None
    try:
        pp = call(snd, "To PointProcess (periodic, cc)", 55, 500)
        rec["jitter_local"] = round(float(call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3)), 5)
        rec["shimmer_local"] = round(float(call([snd, pp], "Get shimmer (local)",
                                                0, 0, 0.0001, 0.02, 1.3, 1.6)), 5)
    except Exception:
        rec["jitter_local"] = rec["shimmer_local"] = None
    try:
        fm = snd.to_formant_burg(max_number_of_formants=5, maximum_formant=5000, time_step=0.01)
        vals = {1: [], 2: [], 3: []}
        for t in np.arange(0.1, snd.duration - 0.1, 0.05):
            for k in vals:
                v = fm.get_value_at_time(k, t)
                if v and v == v:
                    vals[k].append(v)
        for k, key in ((1, "f1"), (2, "f2"), (3, "f3")):
            rec[f"{key}_med"] = round(float(np.median(vals[k])), 1) if vals[k] else None
    except Exception:
        rec.update(f1_med=None, f2_med=None, f3_med=None)
    x = snd.values
    x = x.mean(axis=0) if x.ndim > 1 else x
    rms = float(np.sqrt(np.mean(np.square(x)))) if x.size else 0.0
    rec["rms_dbfs"] = round(20 * np.log10(rms + 1e-12), 2)
    return rec


def summarize(rows):
    keys = ["f0_median", "f0_p2", "hnr_db", "jitter_local", "shimmer_local",
            "f1_med", "f2_med", "f3_med", "rms_dbfs"]
    by = defaultdict(list)
    for r in rows:
        by[r["category"]].append(r)
    lines = ["# 音质基线（Praat 指标 · 分离后人声轨）", "",
             "> 口径：htdemucs vocals 轨；Praat 自相关 F0(55–500Hz)、HNR(CC)、jitter/shimmer(local)、"
             "Burg 共振峰。混音上的同类指标不可比（HNR 仅 2–6dB）。", "",
             "| 类别 | n | " + " | ".join(keys) + " |",
             "|---|---|" + "---|" * len(keys)]
    for cat, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        cells = []
        for k in keys:
            v = [r[k] for r in rs if r.get(k) is not None]
            cells.append(f"{statistics.median(v):.2f}" if v else "—")
        lines.append(f"| {cat} | {len(rs)} | " + " | ".join(cells) + " |")
    lines += ["", "## 说明", "",
              "- 中位数而非均值，避免极值干扰",
              "- `f0_p2` 是 2% 分位，近似“这首歌的最低稳定音”",
              "- jitter/shimmer 越小越稳；HNR 越大越干净",
              "- 该表只描述**已分离的样本**，全量需对新增素材跑 demucs 后再补"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--category", default="")
    ap.add_argument("--out-json", default=str(ROOT / "data" / "quality_baseline.json"))
    ap.add_argument("--out-md", default=str(ROOT / "data" / "音质基线.md"))
    args = ap.parse_args()

    stems = index_stems()
    if args.category:
        stems = [s for s in stems if args.category in s[0]]
    print(f"分离轨 {len(stems)} 条；取样上限 {args.limit or '全部'}", flush=True)

    # 按类别轮询取样，保证每类都有
    by_cat = defaultdict(list)
    for c, song, p in stems:
        by_cat[c].append((song, p))
    picked = []
    if args.limit:
        per = max(1, args.limit // max(1, len(by_cat)))
        for c, items in by_cat.items():
            picked += [(c, s, p) for s, p in items[:per]]
        picked = picked[: args.limit]
    else:
        picked = [(c, s, p) for c, items in by_cat.items() for s, p in items]

    rows = []
    for c, song, p in picked:
        try:
            m = metrics(p)
        except Exception as e:
            print(f"  跳过 {song}: {e}", flush=True)
            continue
        rows.append({"category": c, "song": song, "path": str(p), **m})
        print(f"  {c:12} {song[:20]:22} HNR {m.get('hnr_db')} dB  F0 {m.get('f0_median')}  "
              f"F1 {m.get('f1_med')} F2 {m.get('f2_med')}", flush=True)

    if rows:
        Path(args.out_json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        Path(args.out_md).write_text(summarize(rows), encoding="utf-8")
        print(f"\n写出 {args.out_json}（{len(rows)} 条）+ {args.out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
