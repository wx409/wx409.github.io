#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_lowc_ranking.py —— Low C 触达榜（用现有逐帧 F0 底账，不重新解码音频）

数据源：E:\\wx\\论文素材_王晰作传\\音域分析\\**\\*_f0.csv
        列：time_s, f0_hz, midi, aperiodicity（YIN 逐帧，项目既有管线产出）
算法：
  1 取 f0_hz 有效帧（>0；aperiodicity 只作参考）
  2 找连续段：相邻帧音高抖动 <1 半音、持续 ≥0.30 秒、至少 8 帧
  3 每首取最低的这样的段，记录（频率, 起始秒, 时长）
  4 按频率升序排名；55–90Hz 才进榜，<55Hz 单列「待核（疑次谐波）」

输出：data/LowC触达榜.md / .json
"""
from __future__ import annotations

import csv
import json
import re
import math
import statistics
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
ANALYSIS = Path(r"E:\wx\论文素材_王晰作传\音域分析")
LOWC = 65.406
E2 = 82.407


def song_of(p: Path) -> str:
    stem = re.sub(r"_f0$", "", p.stem)
    stem = re.sub(r"_\d{6,}$", "", stem)
    return stem.strip()


def source_of(p: Path) -> str:
    parts = p.parts
    for key, label in (("专辑音频_分析", "录音室"), ("分析结果_专辑", "录音室"),
                       ("分析结果", "存档分曲"), ("场次音频", "现场")):
        if key in parts:
            return label
    return "其它"


def lowest_note(csv_path: Path):
    rows = []
    try:
        with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
            rd = csv.DictReader(f)
            for r in rd:
                f0 = r.get("f0_hz") or ""
                ap = r.get("aperiodicity") or ""
                try:
                    f0v = float(f0)
                    apv = float(ap) if ap not in ("", "nan") else 1.0
                except Exception:
                    continue
                if f0v > 0:
                    rows.append((float(r["time_s"]), f0v))
    except Exception:
        return None
    if len(rows) < 10:
        return None
    best = None
    i = 0
    n = len(rows)
    while i < n:
        j = i + 1
        base = rows[i][1]
        while j < n and abs(12 * math.log2(rows[j][1] / base)) < 1.0 \
                and (rows[j][0] - rows[j - 1][0]) < 0.08:
            j += 1
        seg = rows[i:j]
        dur = seg[-1][0] - seg[0][0] if len(seg) > 1 else 0
        if dur >= 0.30 and len(seg) >= 8:
            freqs = [x[1] for x in seg]
            fmin = min(freqs)
            if best is None or fmin < best[0]:
                k = freqs.index(fmin)
                best = (fmin, seg[k][0], dur)
        i = j if j > i else i + 1
    return best


def main():
    csvs = [p for p in ANALYSIS.rglob("*_f0.csv")
            if not any(x in str(p) for x in ("_v2tmp", "out\\wx", "听辨样本"))]
    print(f"逐帧底账 {len(csvs)} 份")
    per_song = {}
    for p in csvs:
        note = lowest_note(p)
        if not note:
            continue
        fmin, t0, dur = note
        song = song_of(p)
        rec = {"song": song, "freq": round(fmin, 1), "ts": round(t0, 2), "dur": round(dur, 2),
               "source": source_of(p), "csv": str(p.relative_to(ANALYSIS))}
        cur = per_song.get(song)
        if cur is None or rec["freq"] < cur["freq"]:
            per_song[song] = rec
    ranked = sorted([x for x in per_song.values() if 55.0 <= x["freq"] <= 90.0],
                    key=lambda x: x["freq"])
    suspicious = sorted([x for x in per_song.values() if x["freq"] < 55.0], key=lambda x: x["freq"])
    print(f"参与 {len(per_song)} 首；入榜 {len(ranked)}；低于 55Hz 待核 {len(suspicious)}")

    lines = ["# Low C 触达榜（按最低可持续音排序）", "",
             f"> 数据源：项目既有 YIN 逐帧底账（{len(csvs)} 份 `*_f0.csv`）；"
             "判据：连续 voiced 帧、抖动 <1 半音、持续 ≥0.30 秒、至少 8 帧。",
             f"> Low C = {LOWC} Hz（C2）；E2 = {E2} Hz。低于 Low C 即“在男低音标志音以下”。", "",
             "| # | 曲目 | 最低可持续音 | 时间戳 | 时长 | 来源 | 底账文件 |",
             "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(ranked[:30], 1):
        lines.append(f"| {i} | {r['song'][:20]} | {r['freq']} Hz | "
                     f"{int(r['ts']//60):02d}:{r['ts']%60:05.2f} | {r['dur']:.2f}s | {r['source']} | {r['csv'][:44]} |")
    lines += ["", "## 待核（低于 55Hz，疑次谐波/低频噪声）", ""]
    if suspicious:
        lines += ["| 曲目 | 读数 | 时间戳 | 底账 |", "|---|---|---|---|"]
        for r in suspicious[:10]:
            lines.append(f"| {r['song'][:20]} | {r['freq']} Hz | {int(r['ts']//60):02d}:{r['ts']%60:05.2f} | {r['csv'][:44]} |")
    else:
        lines.append("无")
    lines += ["", "## 怎么读与边界", "",
              "- 这里量的是「最低可持续音」，不是「偶尔一帧的触达音」；低于 55Hz 的一律列入待核。",
              "- 时间戳来自底账的绝对秒数，允许 ±0.2 秒浮动；引用时请连口径一起写。",
              "- 同一首歌可能有多个版本（录音室/现场），表中取最低的那一版，并在「来源」列标注。"]
    (ROOT / "data" / "LowC触达榜.md").write_text("\n".join(lines), encoding="utf-8")
    (ROOT / "data" / "LowC触达榜.json").write_text(json.dumps(
        {"ranked": ranked, "suspicious": suspicious, "lowc": LOWC, "e2": E2},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("写出 data/LowC触达榜.md / .json")
    for r in ranked[:12]:
        print(f"  {r['song'][:18]:20} {r['freq']:>5} Hz  {int(r['ts']//60):02d}:{r['ts']%60:05.2f}  {r['dur']:.2f}s  {r['source']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
