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
    from publish_owned import publish
    return publish("metrics")


if __name__ == "__main__":
    raise SystemExit(main())
