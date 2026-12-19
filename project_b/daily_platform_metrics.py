#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日平台官方互动快照：采集 → 构建歌曲页 → 审计 → 提交推送。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(r.returncode)


def main() -> int:
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "collect_platform_metrics.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "build_platform_metrics_changes.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "platform_event_effects.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "build_songs_page.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "build_nav.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "audit_nav.py")])
    files = ["data/platform_metrics", "data/platform_metrics_latest.json",
             "data/platform_metrics_changes.json", "data/platform_event_effects.json", "songs.html"]
    run(["git", "add", "--", *files])
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if r.returncode == 0:
        print("平台互动快照无变化，跳过提交")
        return 0
    run(["git", "commit", "-m", "data: 每日平台官方互动快照"])
    run(["git", "pull", "--rebase", "--autostash", "origin", "main"])
    run(["git", "push", "origin", "main"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
