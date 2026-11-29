#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""suspect_unperformed.py —— 找「疑似未唱」：多份整场录像里都没有的曲目

依据（用户 2026-11-29）：如果某场有 ≥2 份独立整场/半场录像（分P 或整段），
而歌单里的某首歌在任何一份里都找不到，那很可能是**歌单记录有误（当天没唱）**。

输出：
  data/疑似未唱.md / .json
  每场列出：缺的曲目、该场可用的整场录像数、判定（疑似未唱 / 仅缺音源）
不修改长表，只出报告，供人工确认后再回写。
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
AUD = Path(r"E:\wx\王晰巡演_最优音频")
TOURS = ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会")


def norm(s):
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def main():
    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = cov.get("missing") or []
    by_show = defaultdict(list)
    for m in miss:
        by_show[(m["tour"], m["date"], m["city"])].append(m["song"])

    rows = []
    for (tour, d8, city), songs in sorted(by_show.items(), key=lambda kv: -len(kv[1])):
        folder = AUD / tour / f"{d8}_{city}"
        files = list(folder.glob("*.flac")) if folder.exists() else []
        # 该场的「整场类」录像：文件名含全场/全程/上半场/下半场/完整，或时长≥20min 的分P
        # 真正的「整场来源」：同一个 UP 主贡献了该场 ≥8 首（说明他上传的是整场地毯式内容）
        from collections import Counter
        upc = Counter()
        for p in files:
            m = re.match(r"^\[B站-([^\]]+)\]", p.stem)
            if m:
                upc[m.group(1)] += 1
        full_like = [u for u, n in upc.items() if n >= 8]
        miss_songs = [s for s in songs if not any(norm(s) in norm(f) for f in [p.stem for p in files])]
        suspect = bool(miss_songs) and len(full_like) >= 2
        rows.append({"tour": tour, "date": d8, "city": city,
                     "missing": len(songs), "still_missing": miss_songs,
                     "full_sources": len(full_like), "suspect_unperformed": suspect})

    md = ["# 疑似未唱（歌单记录可能与实际不符）", "",
          "> 判据：该场有 ≥2 份整场/半场录像，但歌单里的某些曲目在所有文件里都找不到",
          "", "| 巡次 | 日期 | 城市 | 缺 | 整场来源数 | 判定 | 缺的曲目 |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        verdict = "**疑似未唱**" if r["suspect_unperformed"] else "仅缺音源"
        md.append(f"| {r['tour']} | {r['date']} | {r['city']} | {r['missing']} | {r['full_sources']} | {verdict} | "
                  f"{'、'.join(r['still_missing'][:8])} |")
    (DATA / "疑似未唱.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "疑似未唱.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    sus = [r for r in rows if r["suspect_unperformed"]]
    print(f"缺口场次 {len(rows)}；判为疑似未唱 {len(sus)} 场")
    for r in sus:
        print(f"  {r['tour']} {r['date']} {r['city']}：{len(r['still_missing'])} 首（整场来源 {r['full_sources']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
