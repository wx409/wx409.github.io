#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_voice_status.py —— 生成 voice.html 的「数据源更新状态」JSON

问题：voice.html 是手写长页，页面里的数字来自几份汇总 JSON；
      如果汇总没重跑，页面会“看起来”在更新（每天重建）但数字是旧的。
做法：把每份数据源的最后更新时间写进 data/voice_sources_status.json，
      页面顶部用一小块状态条显示，读者一眼知道数据新旧。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "voice_sources_status.json"

SOURCES = [
    ("vocal_measurements.json", "逐曲测量总表"),
    ("archive_vocal.json", "10/43 曲精测结论"),
    ("archive_vocal_albums.json", "录音室全量实测"),
    ("archive_dynamic_range.json", "低音区动态范围"),
    ("quality_batch.jsonl", "巡演现场声学批次"),
]


def main() -> int:
    rows = []
    for name, label in SOURCES:
        p = DATA / name
        if not p.exists():
            rows.append({"file": name, "label": label, "updated": None, "note": "缺失"})
            continue
        mt = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
        note = ""
        if name == "quality_batch.jsonl":
            try:
                n = sum(1 for _ in p.open("r", encoding="utf-8", errors="ignore"))
                note = f"{n} 条"
            except Exception:
                note = ""
        rows.append({"file": name, "label": label, "updated": mt, "note": note})
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    stale = [r["label"] for r in rows if not r["updated"] or r["updated"] < cutoff]
    payload = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
               "sources": rows, "stale": stale}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写出 {OUT.name}；过期数据源 {len(stale)} 个: {stale}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
