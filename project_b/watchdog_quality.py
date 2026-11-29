#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""watchdog_quality.py —— 夜间守护：编排挂了就重启，跑到 DONE 为止

每 10 分钟检查一次：
  - DONE 标记存在 → 退出
  - 编排进程（overnight_quality.py）还活着 → 继续睡
  - 都不满足 → 重新拉起编排
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
TEMP = ROOT / "temp"
LOG = TEMP / "watchdog_quality.log"
DONE = TEMP / "overnight_quality.DONE"
PY = sys.executable


def log(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def orch_alive() -> bool:
    try:
        import psutil
    except Exception:
        return False
    for pr in psutil.process_iter(["cmdline"]):
        try:
            cl = " ".join(pr.info.get("cmdline") or [])
        except Exception:
            continue
        if "overnight_quality.py" in cl:
            return True
    return False


def start_orch() -> None:
    try:
        subprocess.Popen([PY, "-X", "utf8", str(ROOT / "project_b" / "overnight_quality.py")],
                         creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log("restarted orchestrator")
    except Exception as e:
        log(f"restart failed: {e}")


def main() -> int:
    log(f"watchdog start PID={os.getpid()}")
    for _ in range(6 * 24):  # 最长 24 小时
        if DONE.exists():
            log("DONE found, watchdog exit")
            return 0
        if not orch_alive():
            log("orchestrator not running -> restart")
            start_orch()
        time.sleep(600)
    log("watchdog timeout")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
