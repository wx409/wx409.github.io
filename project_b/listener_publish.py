# -*- coding: utf-8 -*-
"""Publish listener-hourly probe outputs under the shared CORE/dashboard publish lock.

Replaces the blind git add/commit/push lines in run_listener_evening.bat.
Only the explicit three listener output paths are staged; it never uses git add -A.
Waits for an active CORE publish lock (default up to 1800s) instead of racing it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
if str(PB) not in sys.path:
    sys.path.insert(0, str(PB))
from publish_lock import publish_lock, PublishLockBusy  # noqa: E402
from publish_guard import PublishGuardError, ensure_remote_main  # noqa: E402

FILES = [
    "data/listener_hourly.jsonl",
    "data/listener_hourly_report.md",
    "data/listener_hourly_report.json",
]


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(r.stderr or r.stdout)[-300:]}")
    return r


def main() -> int:
    wait = float(os.environ.get("WX409_LISTENER_PUBLISH_WAIT", "1800"))
    try:
        with publish_lock("listener:evening_publish", wait=wait):
            branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            if branch != "main":
                raise RuntimeError(f"Expected main, got {branch}")
            parent = git("rev-parse", "HEAD").stdout.strip()
            tracked = set(git("ls-files", "-z", "--", *FILES).stdout.split("\0")) - {""}
            paths = [p for p in FILES if p in tracked and (ROOT / p).is_file()]
            if not paths:
                print("[listener-publish] no tracked output files")
                return 0
            ensure_remote_main(ROOT,{parent})
            if git('diff','--cached','--name-only').stdout:
                raise RuntimeError("index busy")
            git("add", "--", *paths)
            staged_raw = git("diff", "--cached", "--name-only", "-z").stdout
            staged = [x for x in staged_raw.split("\0") if x]
            if not staged:
                print("[listener-publish] no changes")
                return 0
            extra = sorted(set(staged) - set(paths))
            if extra:
                raise RuntimeError(f"refusing to commit unrelated staged paths: {extra}")
            git("-c", "user.name=wx409", "-c", "user.email=wx409@users.noreply.github.com",
                "commit", "--only", "-m", "data: 收听人数小时采样", "--", *paths)
            new_head = git("rev-parse", "HEAD").stdout.strip()
            # Remote must still be this new commit's parent; never race unknown remote work.
            try:
                ensure_remote_main(ROOT, {parent})
            except PublishGuardError as e:
                print(f"[listener-publish] committed locally {new_head[:12]} but remote guard failed: {e}; not pushing")
                return 3
            from publish_guard import push_checked
            push_checked(ROOT,parent,new_head,paths)
            print(f"[listener-publish] pushed {new_head[:12]}")
            return 0
    except PublishLockBusy as e:
        print(f"[listener-publish] publish lock timeout, no commit/push: {e}")
        return 4
    except Exception as e:
        print(f"[listener-publish] failed closed: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
