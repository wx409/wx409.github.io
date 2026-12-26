# -*- coding: utf-8 -*-
"""Fail-closed git publication guards for concurrent dashboard commits.

The ONLY concurrent fast-forward accepted during a CORE run is a linear chain of
commits produced by the QQ dashboard generator, each changing only the exact
DASHBOARD_DEPLOY_FILES allowlist (modified tracked files, no add/delete/rename/
merge/source-file change) and touching no path that was dirty when CORE started
or is dirty now. Anything else is rejected.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

DASHBOARD_DEPLOY_FILES = (
    "dashboard_data.json",
    "dashboard_lite.json",
    "dashboard_summary.json",
    "dashboard_view.json",
    "index.html",
    "llms.txt",
    "echarts.min.js",
    "search_engine.js",
)
DASHBOARD_ALLOWLIST = frozenset("dashboard/" + n for n in DASHBOARD_DEPLOY_FILES)
DASHBOARD_COMMIT_RE = re.compile(r"^自动部署: dashboard 白名单数据更新 \(\d{2}-\d{2} \d{2}:\d{2}\)$")
_HEX_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


class PublishGuardError(RuntimeError):
    pass


def _git(repo: Path, *args: str, timeout: int = 30, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        err = (r.stderr or r.stdout or b"").decode("utf-8", "replace")[:300]
        raise PublishGuardError(f"git {' '.join(args)} failed ({r.returncode}): {err}")
    return r


def _resolve(repo: Path, rev: str) -> str:
    r = _git(repo, "rev-parse", "--verify", rev + "^{commit}")
    out = r.stdout.decode("ascii", "strict").strip()
    if not _HEX_RE.match(out):
        raise PublishGuardError(f"invalid commit id for {rev}: {out!r}")
    return out


def dirty_dashboard_paths(repo: Path) -> set[str]:
    """Return allowlist paths that have any staged/unstaged/untracked status."""
    args = ["status", "--porcelain", "-z", "--untracked-files=all", "--", *sorted(DASHBOARD_ALLOWLIST)]
    raw = _git(repo, *args).stdout
    dirty: set[str] = set()
    for row in raw.split(b"\0"):
        if not row:
            continue
        s = row.decode("utf-8", "surrogateescape")
        if len(s) < 4:
            continue
        path = s[3:]
        if path in DASHBOARD_ALLOWLIST:
            dirty.add(path)
    return dirty


def _commit_changed_paths(repo: Path, commit: str) -> list[tuple[str, str]]:
    """Return (status, path) pairs, rejecting non-regular or non-modified changes."""
    raw = _git(repo, "diff-tree", "--no-commit-id", "-r", "--no-renames", "--name-status", "-z", commit).stdout
    parts = [x for x in raw.split(b"\0") if x != b""]
    if len(parts) % 2 != 0:
        raise PublishGuardError(f"malformed diff-tree output for {commit}")
    out: list[tuple[str, str]] = []
    for i in range(0, len(parts), 2):
        status = parts[i].decode("ascii", "replace").strip()
        path = parts[i + 1].decode("utf-8", "surrogateescape")
        out.append((status, path))
    return out


def validate_dashboard_fast_forward(repo: Path, base: str, head: str,
                                   initial_dirty_paths: set[str] | None = None) -> dict:
    """Strictly validate base..head as a linear chain of dashboard-only commits."""
    repo = Path(repo)
    base = _resolve(repo, base)
    head = _resolve(repo, head)
    if head == base:
        return {"base": base, "head": head, "commits": [], "paths": []}
    anc = _git(repo, "merge-base", "--is-ancestor", base, head, check=False)
    if anc.returncode != 0:
        raise PublishGuardError(f"{head[:12]} is not a descendant of CORE base {base[:12]}")
    merges = _git(repo, "rev-list", "--merges", f"{base}..{head}").stdout.decode("ascii", "replace").split()
    if merges:
        raise PublishGuardError(f"concurrent history contains merge commit(s): {merges[:4]}")
    revs = _git(repo, "rev-list", "--reverse", f"{base}..{head}").stdout.decode("ascii", "replace").split()
    if not revs:
        raise PublishGuardError("empty concurrent commit range")
    parent = base
    all_paths: set[str] = set()
    commits = []
    for c in revs:
        if not _HEX_RE.match(c):
            raise PublishGuardError(f"bad commit in range: {c!r}")
        parents = _git(repo, "rev-list", "--parents", "-n", "1", c).stdout.decode("ascii").split()[1:]
        if len(parents) != 1 or parents[0] != parent:
            raise PublishGuardError(f"non-linear/foreign parent at {c[:12]} (parents={parents}, expected={parent[:12]})")
        subject = _git(repo, "log", "-1", "--format=%s", c).stdout.decode("utf-8", "replace").strip()
        if not DASHBOARD_COMMIT_RE.match(subject):
            raise PublishGuardError(f"concurrent commit message not the dashboard deploy format at {c[:12]}: {subject!r}")
        changes = _commit_changed_paths(repo, c)
        if not changes:
            raise PublishGuardError(f"empty concurrent commit {c[:12]}")
        paths = []
        for status, path in changes:
            if status != "M":
                raise PublishGuardError(f"concurrent commit {c[:12]} has non-modify status {status!r}: {path}")
            if path not in DASHBOARD_ALLOWLIST:
                raise PublishGuardError(f"concurrent commit {c[:12]} touches non-dashboard path: {path}")
            paths.append(path)
        all_paths.update(paths)
        commits.append({"sha": c, "subject": subject, "paths": sorted(paths)})
        parent = c
    if initial_dirty_paths is None:
        initial_dirty_paths = set()
    overlap_initial = sorted(all_paths & set(initial_dirty_paths))
    if overlap_initial:
        raise PublishGuardError(f"dashboard fast-forward overlaps paths dirty at CORE start: {overlap_initial}")
    now_dirty = dirty_dashboard_paths(repo)
    overlap_now = sorted(all_paths & now_dirty)
    if overlap_now:
        raise PublishGuardError(f"dashboard fast-forward paths still dirty in worktree/index: {overlap_now}")
    for p in sorted(all_paths):
        if _git(repo, "diff", "--quiet", "HEAD", "--", p, check=False).returncode != 0:
            raise PublishGuardError(f"worktree differs from accepted dashboard HEAD: {p}")
        if _git(repo, "diff", "--cached", "--quiet", "HEAD", "--", p, check=False).returncode != 0:
            raise PublishGuardError(f"index differs from accepted dashboard HEAD: {p}")
    return {"base": base, "head": head, "commits": commits, "paths": sorted(all_paths)}


def remote_main_sha(repo: Path, timeout: int = 45) -> str:
    r = _git(Path(repo), "ls-remote", "--exit-code", "origin", "refs/heads/main", timeout=timeout, check=False)
    if r.returncode != 0:
        raise PublishGuardError(f"ls-remote origin main failed ({r.returncode})")
    lines = [x for x in r.stdout.decode("ascii", "replace").splitlines() if x.strip()]
    if len(lines) != 1:
        raise PublishGuardError("ls-remote origin main returned unexpected output")
    sha = lines[0].split()[0].strip()
    if not _HEX_RE.match(sha):
        raise PublishGuardError(f"invalid remote main commit: {sha!r}")
    return sha


def ensure_remote_main(repo: Path, allowed: set[str] | tuple[str, ...]) -> str:
    allowed_set = {x.strip().lower() for x in allowed}
    sha = remote_main_sha(repo)
    if sha not in allowed_set:
        raise PublishGuardError(f"remote main changed to unexpected commit {sha[:12]} (allowed={sorted(x[:12] for x in allowed_set)})")
    return sha


def push_checked(repo, parent, head, allowed, *, new_files=()):
    """Caller owns publish.lock. Only linear, reviewed fast-forwards to main."""
    repo = Path(repo)
    def local():
        if (_git(repo, "symbolic-ref", "HEAD").stdout.strip() != b"refs/heads/main"
                or _resolve(repo, "HEAD") != head):
            raise PublishGuardError("unexpected HEAD")
    local()
    if parent == head or not _HEX_RE.fullmatch(parent) or not _HEX_RE.fullmatch(head):
        raise PublishGuardError("invalid range")
    _git(repo, "merge-base", "--is-ancestor", parent, head)
    commits = _git(repo, "rev-list", "--reverse", "--parents", parent+".."+head).stdout.decode().splitlines()
    prev = parent
    for line in commits:
        commit, *parents = line.split()
        if parents != [prev]:
            raise PublishGuardError("nonlinear publication")
        changes = _commit_changed_paths(repo, commit)
        if not changes:
            raise PublishGuardError("empty commit")
        for status, path in changes:
            if path not in allowed or not (status == 'M' or status == 'A' and path in new_files):
                raise PublishGuardError("unreviewed path "+path)
            if not _git(repo,"ls-tree",commit,"--",path).stdout.startswith(b"100644 blob "):
                raise PublishGuardError("non-regular target")
        prev = commit
    if prev != head:
        raise PublishGuardError("unexpected tip")
    fetch = _git(repo,'remote','get-url','--all','origin').stdout.splitlines()
    if len(fetch)!=1 or fetch != _git(repo,'remote','get-url','--push','--all','origin').stdout.splitlines():
        raise PublishGuardError("ambiguous remote")
    ensure_remote_main(repo,{parent})
    local()
    _git(repo, "-c","push.followTags=false","push","origin",head+":refs/heads/main",timeout=100)
    local()
    ensure_remote_main(repo,{head})


def core_allowlist(repo):
    # Read committed policy only. No worktree-defined widening.
    return set(_git(repo,'show','HEAD:project_b/core_outputs.txt').stdout.decode('utf8').splitlines())
