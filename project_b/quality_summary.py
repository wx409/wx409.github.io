#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quality_summary.py —— 音质基线汇总：按巡次 / 年份 / 素材等级 / 来源

输入：data/quality_batch.jsonl（现场）、data/quality_studio.jsonl（录音室）
输出：data/音质汇总.md + data/音质汇总.json

用法：python -X utf8 project_b/quality_summary.py
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
KEYS = ["hnr_db", "praat_f0_median", "praat_f0_p2", "yin_f0_median",
        "jitter_local", "shimmer_local", "f1_med", "f2_med", "f3_med", "rms_dbfs"]
TITLES = {
    "hnr_db": "HNR(dB)", "praat_f0_median": "F0中位(Hz)", "praat_f0_p2": "F0 2%分位",
    "yin_f0_median": "YIN F0中位", "jitter_local": "jitter", "shimmer_local": "shimmer",
    "f1_med": "F1", "f2_med": "F2", "f3_med": "F3", "rms_dbfs": "RMS(dBFS)",
}


def load(name):
    p = DATA / name
    rows = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def table(rows, group_key, title):
    groups = defaultdict(list)
    for r in rows:
        groups[group_key(r)].append(r)
    lines = [f"### {title}", "",
             "| " + title.split("·")[0].strip() + " | n | " + " | ".join(TITLES[k] for k in KEYS) + " |",
             "|---" * (len(KEYS) + 2) + "|"]
    for g, rs in sorted(groups.items()):
        cells = []
        for k in KEYS:
            v = [r[k] for r in rs if isinstance(r.get(k), (int, float))]
            cells.append(f"{statistics.median(v):.2f}" if v else "—")
        lines.append(f"| {g} | {len(rs)} | " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def main():
    try:
        from quality_filter import clean
        kept, excluded = clean()
        rows = kept
        live = [r for r in rows if str(r.get("_file")) == "quality_batch.jsonl"]
        studio = [r for r in rows if str(r.get("_file")) == "quality_studio.jsonl"]
        print(f"清洗：保留 {len(kept)} 条，剔除 {len(excluded)} 条")
    except Exception as e:
        print("清洗层不可用，按原始数据处理:", e)
        live = load("quality_batch.jsonl")
        studio = load("quality_studio.jsonl")
        rows = live + studio
    if not rows:
        print("还没有数据"); return 1

    def year(r):
        d = str(r.get("date") or "")
        return d[:4] if len(d) >= 4 else "?"

    for r in rows:
        r["year"] = year(r)
        if "tier" not in r:
            r["tier"] = "studio"
        if not r.get("tour"):
            r["tour"] = "录音室"
        if not r.get("city"):
            r["city"] = ""

    md = ["# 王晰音质汇总（Praat 指标 · 分离人声轨）", "",
          f"数据量：现场 {len(live)} 条 + 录音室 {len(studio)} 条 = **{len(rows)} 条**", "",
          "> 口径：90 秒中段 → htdemucs 分离 → Praat（F0 55–500Hz、HNR-CC、jitter/shimmer local、Burg 共振峰）。",
          "> 中位数汇总；空值不计入。", ""]
    md += table(rows, lambda r: r.get("tour") or "录音室", "按巡次")
    md += table([r for r in rows if r.get("tier") != "studio"], lambda r: r["year"], "按年份（现场）")
    md += table(rows, lambda r: r.get("tier", "?"), "按素材等级")
    md += table([r for r in live], lambda r: str(r.get("src", ""))[:14], "按来源前缀（现场）")
    (DATA / "音质汇总.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "音质汇总.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"汇总写出 data/音质汇总.md/json（{len(rows)} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
