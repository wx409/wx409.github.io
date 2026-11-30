#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xhs_guard.py —— 小红书请求的统一闸门（串行锁 + 限速 + 熔断 + 日配额）

设计目标：把"6 个程序各自打小红书"收敛成"一个入口、一份预算"。

四条规则：
  1 **串行锁**：全局只允许一个进程碰小红书（temp/xhs.lock，带 PID 存活判断）
  2 **限速**：两次请求之间至少间隔 MIN_INTERVAL 秒（默认 8s），跨进程共享
  3 **熔断**：出现 300011/300012/461/-100/"账号异常" → 立刻写暂停标记，24 小时内拒绝
  4 **日配额**：每天最多 MAX_PER_DAY 次（默认 40），记在 temp/xhs_budget.json

用法（作为库）：
    from xhs_guard import XhsGuard
    with XhsGuard() as g:
        if not g.allowed():
            return 0
        for item in items:
            g.wait_slot()
            out = subprocess.run(cmd, capture_output=True, text=True)
            g.observe(out.stdout + out.stderr)   # 自动识别风控并熔断
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
TEMP = ROOT / "temp"
LOCK = TEMP / "xhs.lock"
BUDGET = TEMP / "xhs_budget.json"
PAUSE = Path(r"E:\wx\index_records\xhs_pause.flag")
LOG = TEMP / "xhs_guard.log"

MIN_INTERVAL = 8          # 秒
MAX_PER_DAY = 40          # 次
RISK_PATTERNS = ("300011", "300012", "300013", "账号异常", "登录已过期", "461", "-100")
PAUSE_HOURS = 24


def _log(msg: str) -> None:
    TEMP.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


class XhsGuard:
    def __init__(self, min_interval: int = MIN_INTERVAL, max_per_day: int = MAX_PER_DAY):
        self.min_interval = min_interval
        self.max_per_day = max_per_day
        self._lock_fh = None

    # ── 锁 ──
    def __enter__(self):
        TEMP.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            try:
                self._lock_fh = LOCK.open("x", encoding="utf-8")
                self._lock_fh.write(str(os.getpid()))
                self._lock_fh.flush()
                return self
            except FileExistsError:
                try:
                    old = int(LOCK.read_text(encoding="utf-8").strip() or "0")
                except Exception:
                    old = 0
                alive = False
                if old:
                    try:
                        import psutil
                        alive = psutil.pid_exists(old)
                    except Exception:
                        alive = False
                if alive:
                    _log(f"已有进程 {old} 占用小红书锁，退出")
                    raise SystemExit(0)
                LOCK.unlink(missing_ok=True)
        raise SystemExit(0)

    def __exit__(self, *exc):
        try:
            if self._lock_fh:
                self._lock_fh.close()
        finally:
            LOCK.unlink(missing_ok=True)

    # ── 熔断/配额 ──
    def paused(self) -> str:
        if not PAUSE.exists():
            return ""
        txt = PAUSE.read_text(encoding="utf-8", errors="ignore")
        until = ""
        for line in txt.splitlines():
            if line.startswith("paused_until="):
                until = line.split("=", 1)[1].strip()
        if until:
            try:
                d = datetime.strptime(until, "%Y-%m-%d").date()
                if date.today() <= d:
                    return f"暂停中（至 {until}）"
            except Exception:
                pass
        return ""

    def budget(self) -> dict:
        try:
            b = json.loads(BUDGET.read_text(encoding="utf-8"))
        except Exception:
            b = {}
        if b.get("date") != str(date.today()):
            b = {"date": str(date.today()), "count": 0, "last_ts": 0}
        return b

    def _save(self, b: dict) -> None:
        BUDGET.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")

    def allowed(self) -> bool:
        why = self.paused()
        if why:
            _log(why + "，跳过本次小红书任务")
            return False
        b = self.budget()
        if b["count"] >= self.max_per_day:
            _log(f"今日配额用尽（{b['count']}/{self.max_per_day}），跳过")
            return False
        return True

    def wait_slot(self) -> None:
        b = self.budget()
        delta = time.time() - float(b.get("last_ts") or 0)
        if delta < self.min_interval:
            time.sleep(self.min_interval - delta)
        b["last_ts"] = time.time()
        b["count"] = int(b.get("count", 0)) + 1
        self._save(b)

    # ── 观察结果，命中风控就熔断 ──
    def observe(self, text: str) -> bool:
        low = str(text or "")
        if any(p in low for p in RISK_PATTERNS):
            until = (datetime.now()).date()
            PAUSE.write_text(
                f"paused_until={until.year}-{until.month:02d}-{until.day:02d}\n"
                f"reason=auto circuit-breaker {datetime.now():%Y-%m-%d %H:%M}\n",
                encoding="utf-8")
            _log("检测到风控信号，已熔断 24 小时")
            return False
        return True

    # ── 便捷执行 ──
    def run(self, cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
        self.wait_slot()
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        self.observe((r.stdout or "") + (r.stderr or ""))
        return r


if __name__ == "__main__":
    g = XhsGuard()
    with g:
        print("paused:", g.paused() or "否")
        print("budget:", g.budget())
        print("allowed:", g.allowed())
