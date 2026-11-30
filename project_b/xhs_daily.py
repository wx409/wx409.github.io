#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xhs_daily.py —— 小红书每日唯一入口（把 6 个零散任务收敛成 1 次、1 份预算）

原来会碰小红书的 6 个计划任务：
  wx409_xhs_watch_daily      监控关键词
  wx409_propagation_watch_daily  传播监测（含小红书）
  wx409_social_daily         社媒自动抓取（含小红书官方号）
  wx409_show_social_am/pm    演出日社媒抓取（含小红书）
  wx409_show_feedback_daily  演出反馈（含小红书）

现在：这些任务保持 Disabled，统一由本脚本一次跑完；
     每步都过 XhsGuard（串行锁 / 8 秒限速 / 日配额 40 / 风控熔断 24h）。

用法：
  python -X utf8 project_b/xhs_daily.py
  python -X utf8 project_b/xhs_daily.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
TEMP = ROOT / "temp"
LOG = TEMP / "xhs_daily.log"
PY = sys.executable
XHS_PROXY = Path(r"E:\wx\私有工具\xhs_proxy")

sys.path.insert(0, str(ROOT / "project_b"))
from xhs_guard import XhsGuard  # noqa: E402


def log(msg: str) -> None:
    TEMP.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def recent_show():
    """近 3 天有演出就返回 (date, city, title)，否则 None。"""
    p = ROOT / "data" / "coverage_index.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    today = date.today()
    for s in sorted(d.get("shows") or [], key=lambda x: str(x.get("date")), reverse=True):
        try:
            dd = date.fromisoformat(str(s.get("date"))[:10])
        except Exception:
            continue
        if today - timedelta(days=3) <= dd <= today:
            return str(s["date"])[:10], str(s.get("city") or ""), str(s.get("tour") or "")
    return None


def build_steps():
    steps = [
        ("官方账号抓取", [PY, "-X", "utf8", str(XHS_PROXY / "fetch_xhs_user.py")]),
        ("监控关键词", [PY, "-X", "utf8", str(ROOT / "project_b" / "xhs_watch.py")]),
        ("传播监测(小红书)", [PY, "-X", "utf8", str(ROOT / "project_b" / "propagation_watch.py"),
                          "--mode", "links"]),
    ]
    show = recent_show()
    if show:
        d, city, title = show
        steps.append(("演出反馈(近3天)", [PY, "-X", "utf8",
                                       str(ROOT / "project_b" / "collect_show_feedback.py"),
                                       "--date", d, "--city", city,
                                       "--title", title or city, "--skip-bili"]))
    return steps


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    log("=== 小红书每日入口启动 ===")
    steps = build_steps()
    log(f"计划 {len(steps)} 步：" + " / ".join(n for n, _ in steps))

    g = XhsGuard()
    with g:
        why = g.paused()
        if why:
            log(f"{why} → 本次不抓取（等 cookie 恢复后自动继续）")
            return 0
        if not g.allowed():
            log("配额限制 → 本次不抓取")
            return 0
        for name, cmd in steps:
            target = Path(cmd[3]) if len(cmd) > 3 else None
            if target and not target.exists():
                log(f"跳过 {name}：{target} 不存在")
                continue
            if args.dry_run:
                log("  [dry-run] " + " ".join(Path(c).name if i < 2 else c for i, c in enumerate(cmd)))
                continue
            log(f"开始 {name}")
            try:
                r = g.run([str(c) for c in cmd], timeout=1800)
            except subprocess.TimeoutExpired:
                log(f"  {name} 超时")
                continue
            for t in (r.stdout or "").strip().splitlines()[-2:]:
                log("  " + t[:200])
            if g.paused():
                log(f"  {name} 命中风控，终止后续步骤")
                break
    log("=== 小红书每日入口结束 ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
