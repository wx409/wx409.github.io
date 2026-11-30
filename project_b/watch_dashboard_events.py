#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""watch_dashboard_events.py —— 守护：dashboard_data.json 被重建后，自动补回面板校正的事件

背景：`QQ音乐大屏生成器` 会周期重建 `dashboard/dashboard_data.json`，把补算的场次冲掉。
做法：每 60 秒看一次文件 mtime；变了就等 45 秒稳定，然后：
  1 跑 project_b/fix_dashboard_events.py（补算缺的场次，面板校正口径）
  2 若文件确有变化，git 提交 + 推送（只提交 dashboard/ 下三个文件）
日志：temp/dashboard_events_watch.log
"""
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DASH = ROOT / "dashboard" / "dashboard_data.json"
ES = ROOT / "dashboard" / "event_study.json"
IDX = ROOT / "dashboard" / "index.html"
LOG = ROOT / "temp" / "dashboard_events_watch.log"
PY = sys.executable


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def run(cmd, cwd=None) -> int:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    tail = (r.stdout or "").strip().splitlines()[-2:]
    for t in tail:
        log("  " + t[:180])
    if r.returncode != 0:
        log("  失败: " + (r.stderr or "")[-300:])
    return r.returncode


def git_changed() -> bool:
    r = subprocess.run(["git", "status", "--porcelain", "dashboard/"], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return bool((r.stdout or "").strip())


def main():
    log(f"守护启动 PID={__import__('os').getpid()}")
    last = DASH.stat().st_mtime if DASH.exists() else 0
    pending = None
    while True:
        time.sleep(60)
        try:
            m = DASH.stat().st_mtime
        except Exception:
            continue
        if m != last:
            last = m
            pending = time.time()
            continue
        if pending and time.time() - pending >= 45:
            log("检测到 dashboard_data.json 重建，开始补算事件…")
            run([PY, "-X", "utf8", str(ROOT / "project_b" / "fix_dashboard_events.py")])
            if git_changed():
                run(["git", "add", "dashboard/dashboard_data.json", "dashboard/event_study.json"], cwd=str(ROOT))
                run(["git", "-c", "user.name=wx409", "-c", "user.email=wx409@users.noreply.github.com",
                     "commit", "-m", "dashboard: 守护补算面板校正事件"], cwd=str(ROOT))
                run(["git", "push", "origin", "main"], cwd=str(ROOT))
                log("已提交并推送")
            pending = None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
