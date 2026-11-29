#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""report_gap.py —— 生成「缺口登记.md」：每场缺多少、原因、本地已有什么

数据来源：
  data/song_coverage_status.json   逐曲覆盖（哪场缺哪几首）
  data/audio_gap_reason.json       每场缺口的判定原因（clip_only / not_found / setlist_mismatch …）
  E:\\wx\\王晰巡演_最优音频          本地实际文件（整场/分P/切片计数）
输出：
  data/缺口登记.md（人看）
  data/缺口登记.json（程序用，含每场缺的曲名清单）
"""
from __future__ import annotations

import json
import sys
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
AUD = Path(r"E:\wx\王晰巡演_最优音频")
FFPROBE = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffprobe.exe")


def dur_min(p):
    try:
        r = subprocess.run([str(FFPROBE), "-v", "quiet", "-show_format", "-of", "json", str(p)],
                           capture_output=True, text=True, timeout=30)
        return float((json.loads(r.stdout or "{}").get("format") or {}).get("duration") or 0) / 60
    except Exception:
        return 0.0


def main():
    sys.path.insert(0, str(ROOT / "project_b"))
    import gap_attempts
    att = gap_attempts.load()
    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = cov.get("missing") or []
    by_show = defaultdict(list)
    for m in miss:
        by_show[(m["tour"], m["date"], m["city"])].append(m["song"])

    reasons = {}
    rp = DATA / "audio_gap_reason.json"
    if rp.exists():
        for x in json.loads(rp.read_text(encoding="utf-8")):
            reasons[(x["tour"], x["date"], x["city"])] = x.get("reason", "")

    rows = []
    for (tour, d8, city), songs in sorted(by_show.items(), key=lambda kv: -len(kv[1])):
        folder = AUD / tour / f"{d8}_{city}"
        whole = clips = 0
        if folder.exists():
            for f in folder.glob("*.flac"):
                (whole := whole) if False else None
                if dur_min(f) >= 20:
                    whole += 1
                else:
                    clips += 1
        rows.append({"tour": tour, "date": d8, "city": city, "missing": len(songs),
                     "songs": songs, "whole": whole, "clips": clips,
                     "reason": reasons.get((tour, d8, city), ""),
                     "status": (att.get(f"{tour} {d8} {city}") or {}).get("status", "retry"),
                     "attempts": (att.get(f"{tour} {d8} {city}") or {}).get("attempts", 0)})

    md = ["# 一到六巡音频缺口登记", "",
          f"> 更新：{__import__('datetime').datetime.now():%Y-%m-%d %H:%M}",
          f"> 缺口：**{len(miss)} 首 / {len(by_show)} 场**（另有 ~1081 首已有音频）", "",
          "| 巡次 | 日期 | 城市 | 缺口 | 本地整场 | 本地切片 | 原因 | 状态 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        st = "暂缺（已搁置）" if r.get("status") == "shelved" else f"重试 {r.get('attempts',0)} 次"
        md.append(f"| {r['tour']} | {r['date']} | {r['city']} | {r['missing']} | {r['whole']} | {r['clips']} | {r['reason']} | {st} |")
    md += ["", "## 每场缺的曲目", ""]
    for r in rows:
        md.append(f"### {r['tour']} {r['date']} {r['city']}（{r['missing']} 首）")
        md.append("")
        md.append("、".join(r["songs"][:40]))
        md.append("")
    (DATA / "缺口登记.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "缺口登记.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写出 data/缺口登记.md；缺口 {len(miss)} 首 / {len(by_show)} 场")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
