#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""song_growth_watcher.py —— 成长线自动更新守护

监控这些文件的变化（每 60 秒检查一次 mtime）：
  data/最优音频清单.xlsx        ← 任何新素材登记
  data/quality_batch.jsonl      ← 夜间基线跑完逐步写入
  data/quality_studio.jsonl
  E:\...\王晰巡演歌单长表_单一事实源.xlsx  ← 新场次登记

一旦发现变化（且稳定 90 秒），自动运行 song_growth.py 重新生成：
  growth.html / data/song_growth.json / data/成长线_音质.md

用法：
  python -X utf8 project_b/song_growth_watcher.py            # 前台守护
  python -X utf8 project_b/song_growth_watcher.py --once     # 只跑一次（等价于直接生成）
  停止：Ctrl+C 或 taskkill
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMP = ROOT / "temp"
LOG = TEMP / "song_growth_watch.log"
LOCK = TEMP / "song_growth_watcher.lock"
PY = sys.executable
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402

WATCH = [
    ROOT / "data" / "最优音频清单.xlsx",
    ROOT / "data" / "quality_batch.jsonl",
    ROOT / "data" / "quality_studio.jsonl",
    Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"),
]


def log(msg: str) -> None:
    TEMP.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def snapshot() -> dict:
    out = {}
    for p in WATCH:
        try:
            st = p.stat()
            out[str(p)] = (round(st.st_mtime, 3), st.st_size)
        except Exception:
            out[str(p)] = None
    return out


def run_growth() -> None:
    log("检测到变化，重新生成成长线…")
    r = subprocess.run([PY, "-X", "utf8", str(ROOT / "project_b" / "song_growth.py")],
                       capture_output=True, text=True)
    tail = (r.stdout or "").strip().splitlines()[-2:]
    for line in tail:
        log("  " + line)
    if r.returncode != 0:
        log("  失败：" + (r.stderr or "")[-300:])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=60)
    args = ap.parse_args()

    # P0 严格限用：旧 growth.html 已隔离；守护/--once 直达路径不得再启动旧生成器回灌旧声学页。
    if legacy.is_quarantined_path(ROOT / "growth.html", ROOT):
        legacy.enforce(ROOT)
        try:
            log("growth.html 已隔离为严格 STUB；跳过旧成长线生成器启动/重建")
        except Exception:
            pass
        print("growth.html 已隔离为严格 quarantine STUB；跳过旧成长线生成器")
        return 0

    if args.once:
        run_growth()
        return 0

    if LOCK.exists():
        try:
            old = int(LOCK.read_text(encoding="utf-8").strip() or "0")
            import psutil
            if old and psutil.pid_exists(old):
                log(f"已有守护进程 PID={old}，退出")
                return 0
        except Exception:
            pass
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    log(f"守护启动 PID={os.getpid()}，监控 {len(WATCH)} 个文件")

    last = snapshot()
    pending_since = None
    try:
        while True:
            time.sleep(args.interval)
            cur = snapshot()
            if cur != last:
                last = cur
                pending_since = time.time()
                continue
            if pending_since and (time.time() - pending_since) >= 90:
                run_growth()
                pending_since = None
    except KeyboardInterrupt:
        log("手动停止")
    finally:
        LOCK.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
