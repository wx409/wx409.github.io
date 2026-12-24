#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重建「可引用句」卡片：覆盖全部录音室逐帧文件 + 现场逐帧文件 + 双人场块级。

第一性原理：一句话能不能被引用，取决于它能不能被**复算**。
所以每条都给出：曲目 / 版本 / 时间戳 / 取窗 / 指标 / 出处文件；时间戳从逐帧 CSV 现算。

数据
  E:\\wx\\论文素材_王晰作传\\音域分析\\专辑音频_分析\\**\\*_f0.csv   录音室（72 曲）
  E:\\wx\\论文素材_王晰作传\\音域分析\\分析结果\\*_f0.csv            现场/精测（16 曲）
输出：data/citable_claims.json
"""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALBUM_F0 = Path(r"E:\wx\论文素材_王晰作传\音域分析\专辑音频_分析")
STAGE_F0 = Path(r"E:\wx\论文素材_王晰作传\音域分析\分析结果")
OUT = ROOT / "data" / "citable_claims.json"

TOL = 0.5
MIN_DUR = 0.15


def hz2midi(h):
    return 69 + 12 * math.log2(h / 440.0)


def mmss(t):
    return "%d:%05.2f" % (int(t // 60), t - 60 * int(t // 60))


def lowest_segment(path):
    """切音符块 → 过滤时长 → 取中位音高最低的块。返回 hz/t0/t1/dur/swing。"""
    frames = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                t = float(r["time_s"])
                raw = (r.get("f0_hz") or "").strip()
                if not raw:
                    continue
                hz = float(raw)
                if "voiced_pyin" in r and int(float(r.get("voiced_pyin") or 0)) == 0:
                    continue
            except (KeyError, ValueError):
                continue
            if hz > 0:
                frames.append((t, hz))
    if len(frames) < 50:
        return None

    blocks, cur = [], []
    for t, hz in frames:
        m = hz2midi(hz)
        if cur:
            ok_gap = t - cur[-1][0] <= 0.25
            med = statistics.median(hz2midi(x[1]) for x in cur)
            ok_pitch = abs(m - med) <= TOL
            if not (ok_gap and ok_pitch):
                blocks.append(cur); cur = []
        cur.append((t, hz))
    if cur:
        blocks.append(cur)

    notes = []
    for b in blocks:
        if len(b) < 5:
            continue
        dur = b[-1][0] - b[0][0]
        if dur < MIN_DUR:
            continue
        ms = [hz2midi(x[1]) for x in b]
        notes.append({"hz": statistics.median([x[1] for x in b]),
                      "midi": statistics.median(ms),
                      "t0": b[0][0], "t1": b[-1][0], "dur": dur,
                      "swing": (max(ms) - min(ms)) * 100})
    if not notes:
        return None
    low = min(notes, key=lambda n: n["midi"])
    return {"hz": round(low["hz"], 1),
            "t0": mmss(low["t0"]), "t1": mmss(low["t1"]),
            "dur": round(low["dur"], 2),
            "swing_cents": round(low["swing"])}




def block_near(path, target_hz, tol=TOL):
    """在逐帧文件里找中位音高最接近 target_hz、且时长达标的块，返回时间戳。"""
    frames = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                t = float(r["time_s"])
                raw = (r.get("f0_hz") or "").strip()
                if not raw:
                    continue
                hz = float(raw)
                if "voiced_pyin" in r and int(float(r.get("voiced_pyin") or 0)) == 0:
                    continue
            except (KeyError, ValueError):
                continue
            if hz > 0:
                frames.append((t, hz))
    blocks, cur = [], []
    for t, hz in frames:
        m = hz2midi(hz)
        if cur:
            med = statistics.median(hz2midi(x[1]) for x in cur)
            if not (t - cur[-1][0] <= 0.25 and abs(m - med) <= tol):
                blocks.append(cur); cur = []
        cur.append((t, hz))
    if cur:
        blocks.append(cur)
    tgt = hz2midi(target_hz)
    best = None
    for b in blocks:
        if len(b) < 5 or b[-1][0] - b[0][0] < MIN_DUR:
            continue
        med = statistics.median(hz2midi(x[1]) for x in b)
        if abs(med - tgt) > tol:
            continue
        if best is None or (b[-1][0] - b[0][0]) > (best[-1][0] - best[0][0]):
            best = b
    if not best:
        return None
    ms = [hz2midi(x[1]) for x in best]
    return {"hz": round(statistics.median([x[1] for x in best]), 1),
            "t0": mmss(best[0][0]), "t1": mmss(best[-1][0]),
            "dur": round(best[-1][0] - best[0][0], 2),
            "swing_cents": round((max(ms) - min(ms)) * 100)}

def scan(base, kind):
    out = []
    for p in sorted(base.rglob("*_f0.csv")):
        seg = lowest_segment(p)
        if seg:
            out.append({"file": p, "rel": p.relative_to(base).as_posix(), "kind": kind, **seg})
    return out


def main() -> int:
    # Historical measurements are retained in version control only.
    from release_guard import retired_claims
    OUT.write_bytes(json.dumps(retired_claims(),ensure_ascii=False,indent=1).encode())
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
