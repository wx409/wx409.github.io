#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""overnight_quality.py —— 夜间全自动音质基线编排（Python 版，替代 .ps1）

步骤：等 S 级 → B站/微博 → 录音室 → 工作室点歌转写 → 汇总 → 刷新报告
特性：单实例锁、断点由各批次自己的 done 文件保证、所有输出写 temp/overnight_quality.log
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
PY = sys.executable
TEMP = ROOT / "temp"
LOG = TEMP / "overnight_quality.log"
LOCK = TEMP / "overnight_quality.lock"
DONE = TEMP / "overnight_quality.DONE"
DATA = ROOT / "data"
STUDIO_AUD = Path(r"E:\wx\王晰巡演_最优音频")
TALK = Path(r"E:\wx\论文素材_王晰作传\现场talk")


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def batch_running() -> bool:
    try:
        import psutil
    except Exception:
        return False
    for pr in psutil.process_iter(["cmdline"]):
        try:
            cl = " ".join(pr.info.get("cmdline") or [])
        except Exception:
            continue
        if "audio_baseline_batch" in cl or "studio_baseline_batch" in cl:
            return True
    return False


def wait_idle(max_hours: float = 12) -> None:
    started = time.time()
    while batch_running():
        time.sleep(60)
        mins = (time.time() - started) / 60
        if int(mins) % 15 == 0 and int(mins) > 0:
            live = sum(1 for _ in (DATA / "quality_batch_done.jsonl").open(encoding="utf-8")) if (DATA / "quality_batch_done.jsonl").exists() else 0
            stu = sum(1 for _ in (DATA / "quality_studio_done.jsonl").open(encoding="utf-8")) if (DATA / "quality_studio_done.jsonl").exists() else 0
            log(f"  waiting: live={live} studio={stu} elapsed={int(mins)}min")
        if (time.time() - started) > max_hours * 3600:
            log("wait timeout")
            return


def run(script: str, args: list[str]) -> int:
    cmd = [PY, "-X", "utf8", str(ROOT / "project_b" / script)] + args
    log("run: " + " ".join(Path(c).name if i < 2 else c for i, c in enumerate(cmd)))
    env = dict(os.environ)
    env["HF_HUB_OFFLINE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    with LOG.open("a", encoding="utf-8") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
    return r.returncode


def count_lines(p: Path) -> int:
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0


def main() -> int:
    TEMP.mkdir(parents=True, exist_ok=True)
    if LOCK.exists():
        try:
            old = int(LOCK.read_text(encoding="utf-8").strip() or "0")
        except Exception:
            old = 0
        alive = False
        if old:
            try:
                import psutil
                alive = psutil.pid_exists(old) and psutil.Process(old).is_running()
            except Exception:
                alive = False
        if alive:
            log(f"another instance PID={old}, exit")
            return 0
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    log(f"=== night quality pipeline start PID={os.getpid()} ===")

    # 1) S 级
    if not batch_running():
        if count_lines(DATA / "quality_batch_done.jsonl") < 900:
            log("start live S")
            run("audio_baseline_batch.py", ["--limit", "0", "--tiers", "S"])
    wait_idle()
    log("live S done")

    # 2) B站/微博
    log("start live B")
    run("audio_baseline_batch.py", ["--limit", "0", "--tiers", "B"])
    wait_idle()
    log("live B done")

    # 3) 录音室
    log("start studio")
    run("studio_baseline_batch.py", ["--limit", "0"])
    wait_idle()
    log("studio done")

    # 4) 工作室点歌转写
    log("transcribe studio clips")
    for f in STUDIO_AUD.rglob("*微博工作室*.flac"):
        tour = f.parent.parent.name
        out = TALK / tour
        out.mkdir(parents=True, exist_ok=True)
        run("转写talk批次.py", ["--files", str(f), "--out", str(out)])
    log("transcribe done")

    # 5) 汇总与报告
    log("summary")
    run("quality_summary.py", [])
    log("refresh reports")
    run("refresh_reports.py", [])
    run("update_readme.py", [])

    log(f"=== ALL DONE live={count_lines(DATA / 'quality_batch_done.jsonl')} "
        f"studio={count_lines(DATA / 'quality_studio_done.jsonl')} ===")
    DONE.write_text("done\n", encoding="utf-8")
    LOCK.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
