#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only production classifier. Optional fixture-only reviewed archive test.
No production apply, no working file restoration.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROD_REPO = Path(r"D:\wx409.github.io")
REVIEWED_ARCHIVE_DIGEST_LF_SHA256 = "61cc0dd726d16f8cb8e7a67ef7a76be74c2500b71b2a9da2c13aa052b8a26486"
VOLATILE_JSON_KEYS = ("generated_at", "at", "generated")
TIMESTAMP_ONLY_RESTORE = {"data/hooks_pick.json", "data/hooks_pool.json"}
REGENERABLE_CORE_OUTPUTS = {
    "data/text_profile.json",
    "data/daily_insights.json",
    "data/daily_insights.md",
}


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=60)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).decode('utf-8', 'replace')[:300]}")
    return r


def raw_sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def lf(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def lf_sha(b: bytes) -> str:
    return hashlib.sha256(lf(b)).hexdigest()


def show_head(repo: Path, rel: str) -> bytes:
    return git(repo, "show", f"HEAD:{rel}").stdout


def load_core(repo: Path):
    spec = importlib.util.spec_from_file_location("_r35_core_runtime", repo / "project_b" / "core_runtime.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def core_allowed(repo: Path, rel: str) -> tuple[bool, str]:
    mod = load_core(repo)
    mod.ROOT = repo
    if rel in mod.COLLECTOR_OUTPUTS:
        return True, "COLLECTOR_OUTPUTS"
    with tempfile.TemporaryDirectory(prefix="r35_core_probe_") as td:
        mod.TEMP = Path(td)
        try:
            if mod.tracking_only(rel):
                return True, "tracking_only_analytics"
        except Exception:
            pass
    return False, ""


def same_json_except_volatile(wip: bytes, head: bytes) -> bool:
    try:
        a = json.loads(wip.decode("utf-8"))
        b = json.loads(head.decode("utf-8"))
    except Exception:
        return False

    def strip(x):
        if isinstance(x, dict):
            return {k: strip(v) for k, v in x.items() if k not in VOLATILE_JSON_KEYS}
        if isinstance(x, list):
            return [strip(v) for v in x]
        return x

    return strip(a) == strip(b)


def current_status(repo: Path) -> dict[str, str]:
    raw = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    out = {}
    for row in raw.split(b"\0"):
        if not row:
            continue
        s = row.decode("utf-8", "surrogateescape")
        out[s[3:]] = s[:2]
    return out


def verify_clean(repo: Path) -> tuple[bool, str]:
    mod = load_core(repo)
    mod.ROOT = repo
    with tempfile.TemporaryDirectory(prefix="r35_clean_probe_") as td:
        mod.TEMP = Path(td)
        try:
            mod.require_clean()
            return True, "require_clean PASS"
        except SystemExit as e:
            return False, str(e)


def classify(repo: Path) -> tuple[list[dict], dict]:
    status = current_status(repo)
    allowed_mod = load_core(repo)
    allowed_mod.ROOT = repo
    actions = []
    for rel, st in sorted(status.items()):
        if st != " M":
            actions.append({"path": rel, "status": st, "classification": "UNEXPECTED_STATUS", "action": "LEAVE_REVIEW"})
            continue
        p = repo / rel
        if not p.is_file():
            actions.append({"path": rel, "status": st, "classification": "NOT_REGULAR", "action": "LEAVE_REVIEW"})
            continue
        wip = p.read_bytes()
        head = show_head(repo, rel)
        allowed, why = core_allowed(repo, rel)
        rec = {
            "path": rel, "status": st, "raw_sha256": raw_sha(wip), "lf_sha256": lf_sha(wip),
            "head_lf_sha256": lf_sha(head), "size_bytes": len(wip),
        }
        if allowed:
            rec.update({"classification": "ALLOWED_DYNAMIC_PRESERVE", "action": "LEAVE_UNTOUCHED", "reason": why})
        elif rel == "data/archive_digest.json":
            if lf_sha(wip) == REVIEWED_ARCHIVE_DIGEST_LF_SHA256:
                rec.update({"classification": "REVIEWED_ARCHIVE_DIGEST", "action": "COMMIT_IF_CONFIRMED",
                            "reason": "exact reviewed refreshed digest (data_through 2026-12-25; n_verified/year validated)"})
            else:
                rec.update({"classification": "ARCHIVE_DIGEST_CHANGED", "action": "LEAVE_REVIEW",
                            "reason": "live digest differs from reviewed snapshot; re-review before commit"})
        elif rel == "data/qa_bank.json":
            if lf(wip) == lf(head) and raw_sha(wip) == raw_sha(head):
                rec.update({"classification": "STAT_ONLY_SAME_AS_HEAD", "action": "REFRESH_INDEX",
                            "reason": "raw bytes equal HEAD; status is index-stat noise; git diff empty"})
            else:
                rec.update({"classification": "QA_BANK_CONTENT_CHANGED", "action": "LEAVE_REVIEW"})
        elif rel in TIMESTAMP_ONLY_RESTORE:
            if same_json_except_volatile(wip, head):
                rec.update({"classification": "TIMESTAMP_ONLY", "action": "LEAVE_REVIEW",
                            "reason": "JSON semantic equal after removing generated_at/at/generated; safe timestamp rollback"})
            else:
                rec.update({"classification": "HOOKS_CONTENT_CHANGED", "action": "LEAVE_REVIEW"})
        elif rel in REGENERABLE_CORE_OUTPUTS:
            rec.update({"classification": "REGENERABLE_CORE_OUTPUT", "action": "LEAVE_REVIEW",
                        "reason": "generated by CORE deploy_all insight chain (build_language_profile.py / build_daily_insights.py); original backed up, restored base so next CORE regenerates"})
        else:
            rec.update({"classification": "UNKNOWN_BLOCKER", "action": "LEAVE_REVIEW"})
        actions.append(rec)
    return actions, status


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "apply"):
        p = sub.add_parser(name)
        p.add_argument("--repo", default=str(ROOT))
        p.add_argument("--backup-dir", default="")
        p.add_argument("--confirm-apply", action="store_true")

        p.add_argument("--commit-archive-digest", action="store_true")
        p.add_argument("--push-reviewed-archive", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo).resolve()
    if repo == PROD_REPO.resolve() and args.cmd == "apply" :
        raise SystemExit("production apply disabled")
    if args.cmd == "plan":
        actions, status = classify(repo)
        for a in actions:
            print(f"{a['classification']:24s} {a['action']:24s} {a['path']}  raw={a.get('raw_sha256','')[:16]}")
        ok, msg = verify_clean(repo)
        print("CORE:", "PASS" if ok else "BLOCKED", msg)
        return 0
    # Apply is restricted to disposable fixtures with an explicit marker.
    if not (repo/".git"/"round35-fixture").is_file():
        raise SystemExit("disposable fixture required")
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"project_b"))
    from publish_lock import PublishLock
    import atexit
    guard=PublishLock("fixture-recovery",repo/"temp/publish.lock")
    guard.acquire(wait=0)
    atexit.register(guard.release)
    if not args.confirm_apply or not args.backup_dir:
        raise SystemExit("apply requires --backup-dir and --confirm-apply; run plan first")
    actions, status = classify(repo)
    if any(a['action']=='UNEXPECTED_STATUS' for a in actions):
        raise SystemExit("unknown changes")
    if args.push_reviewed_archive:
        from publish_guard import ensure_remote_main
        ensure_remote_main(repo,{git(repo,"rev-parse","HEAD").stdout.decode().strip()})
    backup_dir = Path(args.backup_dir).resolve()
    if backup_dir.exists() and any(backup_dir.iterdir()):
        raise SystemExit(f"backup dir not empty: {backup_dir}")
    if repo.resolve() in backup_dir.parents or backup_dir == repo.resolve():
        raise SystemExit("backup dir must be outside repo")
    backup_dir.mkdir(parents=True, exist_ok=True)
    # 1. backup every currently changed path raw bytes first
    manifest = []
    for a in actions:
        rel = a["path"]
        src = repo / rel
        if not src.is_file():
            continue
        dst = backup_dir / "files" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        b = src.read_bytes()
        if raw_sha(dst.read_bytes()) != raw_sha(b):
            raise SystemExit(f"backup verify failed: {rel}")
        manifest.append({"path": rel, "backup_relpath": f"files/{rel}", "raw_sha256": raw_sha(b),
                         "lf_sha256": lf_sha(b), "size_bytes": len(b), "classification": a["classification"]})
    (backup_dir / "backup_manifest.json").write_text(json.dumps({
        "schema": "round35-wip-recover-backup/v1",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "repo": str(repo), "files": manifest,
        "note": "Byte-for-byte WIP backup taken before any recovery action. Do not delete until Dot accepts.",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"[backup] {backup_dir / 'backup_manifest.json'} ({len(manifest)} files)")
    # 2. actions (explicit, per-path only; no git restore ., no git add -A)
    base = git(repo, "rev-parse", "HEAD").stdout.decode("ascii").strip()
    pending_archive = False
    for a in actions:
        rel, act = a["path"], a["action"]
        if act in ("LEAVE_UNTOUCHED", "LEAVE_REVIEW"):
            continue
        if act in ("REFRESH_INDEX","LEAVE_REVIEW"):
            print("[preserve for review]",rel)
            continue
        elif act == "COMMIT_IF_CONFIRMED":
            if args.commit_archive_digest:
                pending_archive = True
            else:
                print(f"[leave] {rel} needs --commit-archive-digest after review")
        elif act == "UNEXPECTED_STATUS":
            pass
    if pending_archive:
        rel = "data/archive_digest.json"
        if lf_sha((repo / rel).read_bytes()) != REVIEWED_ARCHIVE_DIGEST_LF_SHA256:
            raise SystemExit("archive_digest changed before commit; stop")
        # Only this path is staged and committed; refuse unrelated staged paths.
        pre_staged = [x for x in git(repo, "diff", "--cached", "--name-only", "-z").stdout.split(b"\0") if x]
        if pre_staged:
            raise SystemExit(f"unrelated staged paths present before archive commit: {pre_staged}")
        git(repo, "add", "--", rel)
        staged = [x.decode() for x in git(repo, "diff", "--cached", "--name-only", "-z").stdout.split(b"\0") if x]
        if staged != [rel]:
            raise SystemExit(f"unexpected staged set: {staged}")
        git(repo, "commit", "--only", "-q", "-m", "data: preserve reviewed archive digest from interrupted baseline refresh", "--", rel)
        new_head = git(repo, "rev-parse", "HEAD").stdout.decode("ascii").strip()
        print(f"[committed reviewed archive_digest] {base[:12]} -> {new_head[:12]}")
        if args.push_reviewed_archive:
            # Verify remote is still our parent, then checked fast-forward push.
            remote = git(repo, "ls-remote", "--exit-code", "origin", "refs/heads/main").stdout.decode("ascii").split()[0]
            if remote != base:
                raise SystemExit(f"remote moved before archive push (remote={remote[:12]}, expected={base[:12]}); not pushing")
            from publish_guard import push_checked
            push_checked(repo,base,new_head,{"data/archive_digest.json"})
            print(f"[pushed reviewed archive_digest] {new_head[:12]}")
    ok, msg = verify_clean(repo)
    print("CORE:", "PASS" if ok else "BLOCKED", msg)
    if pending_archive and not args.push_reviewed_archive:
        print("[note] archive_digest committed locally only; review and push before next auto_update if remote was not pushed")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
