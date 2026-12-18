#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""月度平台目录刷新：采集四平台目录 → 重建 songs.html → 审计 → 提交推送。"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd, check=True):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    if check and r.returncode != 0:
        raise SystemExit(r.returncode)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-collect", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()
    if not args.skip_collect:
        run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "collect_platform_catalog.py"), "--qishui"])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "build_songs_page.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "build_nav.py")])
    run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "audit_nav.py")])
    files = ["data/platform_catalog.json", "data/platform_catalog_summary.json",
             "data/qishui_seed_ids.json", "data/music_platforms.json", "songs.html"]
    run(["git", "add", "--", *files])
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if r.returncode == 0:
        print("平台目录无变化，跳过提交")
        return 0
    run(["git", "commit", "-m", "data: 月度多平台曲目目录刷新"])
    if not args.no_push:
        run(["git", "pull", "--rebase", "--autostash", "origin", "main"])
        run(["git", "push", "origin", "main"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
