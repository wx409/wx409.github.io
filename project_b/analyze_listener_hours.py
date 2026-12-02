#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_listener_hours.py —— 分析「当前收听人数」的全天曲线，给峰值时段

输入：data/listener_hourly.jsonl
输出：data/listener_hourly_report.md / .json
   · 按小时汇总（所有曲目合计、每曲中位）
   · 每半小时窗口的均值排名 → 推荐「展示时刻」
   · 与 23:5x 采集点对比（说明为什么不能只看日表）
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path

DATA = Path(r"D:\wx409.github.io\data")
OUT_MD = DATA / "listener_hourly_report.md"
OUT_JSON = DATA / "listener_hourly_report.json"


def main() -> int:
    rows = []
    p = DATA / "listener_hourly.jsonl"
    if not p.exists():
        print("没有 listener_hourly.jsonl")
        return 1
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(ln))
        except Exception:
            pass
    if not rows:
        print("样本为空")
        return 1

    by_hour = defaultdict(list)
    by_half = defaultdict(list)
    by_song = defaultdict(list)
    for r in rows:
        h = int(r["hour"])
        minute = int(r["ts"][-2:])
        slot = f"{h:02d}:{'00' if minute < 30 else '30'}"
        by_hour[h].append(r["listeners"])
        by_half[slot].append(r["listeners"])
        by_song[r.get("song") or r["mid"]].append(r["listeners"])

    def agg(d):
        return {k: {"n": len(v), "mean": round(statistics.mean(v), 1),
                    "max": max(v), "median": statistics.median(v)}
                for k, v in d.items()}

    # 按曲目做 z 分数，消除“不同歌基数不同”的偏差
    import math
    per_song_hour = defaultdict(lambda: defaultdict(list))
    for r in rows:
        per_song_hour[r.get("song") or r["mid"]][int(r["hour"])].append(r["listeners"])
    z_by_hour = defaultdict(list)
    for song, hv in per_song_hour.items():
        means = {h: statistics.mean(v) for h, v in hv.items()}
        if len(means) < 3:
            continue
        mu = statistics.mean(means.values())
        sd = statistics.pstdev(means.values()) or 1
        for h, m in means.items():
            z_by_hour[h].append((m - mu) / sd)
    z_rank = sorted(((h, len(v), round(statistics.mean(v), 2)) for h, v in z_by_hour.items()),
                    key=lambda x: -x[2])

    hours = agg(by_hour)
    halfs = agg(by_half)
    songs = agg(by_song)
    best = sorted(halfs.items(), key=lambda kv: -kv[1]["mean"])[:8]

    lines = ["# 当前收听人数 · 全天曲线分析", "",
             f"样本：{len(rows)} 条，覆盖 {len(hours)} 个整点 / {len(halfs)} 个半小时窗口，{len(songs)} 首歌", "",
             "## 半小时窗口排行（按均值）", "", "| 窗口 | 样本 | 均值 | 最高 |", "|---|---|---|---|"]
    for slot, v in best:
        lines.append(f"| {slot} | {v['n']} | {v['mean']} | {v['max']} |")
    lines += ["", "## 按小时（跨曲目 z 分数校正，越高代表该时段相对该歌的常态更热）", "",
              "| 小时 | 曲目数 | 平均 z |", "|---|---|---|"]
    for h, n, z in z_rank:
        lines.append(f"| {h:02d} | {n} | {z} |")
    lines += ["", "## 按小时", "", "| 小时 | 样本 | 均值 | 最高 |", "|---|---|---|---|"]
    for h in sorted(hours):
        v = hours[h]
        lines.append(f"| {h:02d} | {v['n']} | {v['mean']} | {v['max']} |")
    lines += ["", "## 每首歌的峰值", "", "| 曲目 | 样本 | 均值 | 最高 |", "|---|---|---|---|"]
    for s, v in sorted(songs.items(), key=lambda kv: -kv[1]["max"])[:10]:
        lines.append(f"| {s} | {v['n']} | {v['mean']} | {v['max']} |")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    OUT_JSON.write_text(json.dumps({"samples": len(rows), "hours": hours, "half_hours": halfs,
                                    "songs": songs, "best_windows": best}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"样本 {len(rows)} 条；最佳窗口：{best[0][0] if best else '—'}（均值 {best[0][1]['mean'] if best else '—'}）")
    print("写出", OUT_MD.name, "/", OUT_JSON.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
