#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refresh_reports.py —— 一条命令刷新所有派生报告（避免"数据更新了、报告还停在旧值"）

顺序：
  1 song_coverage_audit.py   → data/song_coverage_status.json（真相源）
  2 gap_reason.py            → data/audio_gap_reason.json（每场缺的原因）
  3 report_gap.py            → data/缺口登记.md / .json
  4 talk_audit.py            → data/talk覆盖.md / .json
  5 song_timeline.py         → data/成长线_同曲跨年.md
  6 bili_bv_index.py         → data/bili_bv_index.md
  7 bili_ledger.py           → data/BV台账.md

以后任何抓取/归档动作结束，都调用这一个脚本，报告就不会再滞后。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
STEPS = ["song_coverage_audit.py", "gap_reason.py", "report_gap.py",
         "talk_audit.py", "song_timeline.py", "bili_bv_index.py", "bili_ledger.py"]


def main():
    bad = []
    for s in STEPS:
        p = ROOT / "project_b" / s
        if not p.exists():
            print(f"[skip] {s} 不存在", flush=True)
            continue
        print(f"[run ] {s}", flush=True)
        r = subprocess.run([sys.executable, "-X", "utf8", str(p)], cwd=str(ROOT))
        if r.returncode != 0:
            bad.append(s)
    print("全部刷新完成" + (f"；失败：{bad}" if bad else ""), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
