# -*- coding: utf-8 -*-
"""Round35 CI regression: shared publish lock + strict dashboard fast-forward + WIP guards.

All tests use temporary git repos and local bare remotes only. No real network POST,
no QQ browser collection, no production/E writes.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PB = ROOT / "project_b"
GEN_CANDIDATE = PB / "QQ音乐大屏生成器_GEO优化版_源码.py"
DASH_FILES = [
    "dashboard_data.json", "dashboard_lite.json", "dashboard_summary.json",
    "dashboard_view.json", "index.html", "llms.txt", "echarts.min.js", "search_engine.js",
]
DASH_ALLOWED = ["dashboard/" + x for x in DASH_FILES]


def sh(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run(cmd, cwd=None, env=None, timeout=60, check=False):
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, capture_output=True,
                          timeout=timeout, text=True, encoding="utf-8", errors="replace", check=check)


def git(repo: Path, *args, check=True):
    r = run(["git", "-C", str(repo), *args], timeout=30)
    if check and r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {r.stdout}\n{r.stderr}")
    return r


def init_git(path: Path, bare: bool = False) -> None:
    args = ["git", "init"] + (["--bare"] if bare else [])
    r = run(args + [str(path)])
    assert r.returncode == 0, r.stderr
    if not bare:
        git(path, "config", "user.email", "round35@local.invalid")
        git(path, "config", "user.name", "round35 test")
        git(path, "config", "core.autocrlf", "false")
        git(path, "checkout", "-b", "main")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)


def stub_script(path: Path, body: str = "import sys\nsys.exit(0)\n") -> None:
    write(path, body)


class Fixture:
    def __init__(self):
        self.td = tempfile.TemporaryDirectory(prefix="round35_sim_")
        self.base = Path(self.td.name)
        self.repo = self.base / "repo"
        self.origin = self.base / "origin.git"
        self.local_dash = self.base / "local_dashboard"
        self.dash_cwd = self.base / "dash_cwd"
        self.dash_cwd.mkdir()
        init_git(self.origin, bare=True)
        init_git(self.repo)
        pb = self.repo / "project_b"
        pb.mkdir(parents=True)
        # actual candidate entry files under test
        for name in ("auto_update.py", "core_runtime.py", "publish_lock.py", "publish_guard.py"):
            shutil.copy2(PB / name, pb / name)
        write(pb / "core_outputs.txt", "core_change.txt\n")
        shutil.copy2(GEN_CANDIDATE, pb / GEN_CANDIDATE.name)
        write(self.repo / ".gitignore", "temp/\nlogs/\n__pycache__/\n*.pyc\n")
        # tracked dashboard files (old committed versions)
        for n in DASH_FILES:
            write(self.repo / "dashboard" / n, f"old-{n}-v0\n")
            write(self.local_dash / n, f"new-{n}-v1\n")
        write(pb / "seed.txt", "seed\n")
        stub_script(pb / "notify.py", "def send(*a,**kw): raise RuntimeError('offline')")
        # fast stubs for non-target steps; CORE real entry runs its own lock/guards
        stub_script(pb / "audit_claim_constraints.py")
        stub_script(pb / "refresh_index_baseline.py")
        stub_script(pb / "watchdog_batches.py")
        stub_script(pb / "dashboard_freshness.py")
        stub_script(pb / "watch_releases.py")
        stub_script(pb / "watch_netease.py")
        stub_script(pb / "watch_web.py")
        stub_script(pb / "scan_intake.py")
        for q in ("build_qa_from_tavern.py", "build_qa_from_stage.py", "build_qa_from_claims.py"):
            stub_script(pb / q)
        # Stub that blocks while CORE holds the shared lock, for deterministic dual-process timing.
        stub_script(pb / "fetch_tour_weibo.py", """import os, sys, time
from pathlib import Path
hold = os.environ.get("ROUND35_HOLD_FILE")
release = os.environ.get("ROUND35_RELEASE_FILE")
if hold:
    Path(hold).write_text("core_in_collection", encoding="utf-8")
if release:
    deadline = time.time() + 25
    while not Path(release).exists() and time.time() < deadline:
        time.sleep(0.05)
sys.exit(0)
""")
        stub_script(pb / "auto_song_intake.py")
        stub_script(pb / "release_guard.py", "def verify():\n    return None\n")
        write(self.repo / "core_change.txt", "v0")
        # Deploy stub: create one CORE commit on current HEAD (simulates deploy_all git commit).
        stub_script(pb / "deploy_all.py", """import subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
if "--notify-only" in sys.argv:
    sys.exit(0)
(root / "core_change.txt").write_text("core-round35-v1\\n", encoding="utf-8")
subprocess.run(["git", "-C", str(root), "add", "core_change.txt"], check=True)
subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "core: round35 test change"], check=True)
sys.exit(0)
""")
        git(self.repo, "add", "--", *[str(q.relative_to(self.repo)) for q in self.repo.rglob("*") if q.is_file() and ".git" not in q.relative_to(self.repo).parts])
        git(self.repo, "commit", "-q", "-m", "base fixture")
        git(self.repo, "remote", "add", "origin", str(self.origin))
        git(self.repo, "push", "-q", "origin", "main")
        self.base_sha = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        self.lock_path = self.repo / "temp" / "publish.lock"

    def env(self, **extra):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["WX409_PUBLISH_LOCK_PATH"] = str(self.lock_path)
        env["WX409_WEBSITE_REPO"] = str(self.repo)
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def start_core(self, hold_file: Path | None = None, release_file: Path | None = None):
        extra = {}
        if hold_file:
            extra["ROUND35_HOLD_FILE"] = hold_file
            extra["ROUND35_RELEASE_FILE"] = release_file
        return subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", str(self.repo / "project_b" / "auto_update.py"),
             "--machine", "laptop", "--no-watchdog", "--no-index-refresh"],
            cwd=str(self.repo), env=self.env(**extra), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
        )

    def run_core(self, timeout=30, **extra):
        return run([sys.executable, "-B", "-X", "utf8", str(self.repo / "project_b" / "auto_update.py"),
                    "--machine", "laptop", "--no-watchdog", "--no-index-refresh"],
                   cwd=self.repo, env=self.env(**extra), timeout=timeout)

    def run_dashboard(self, local_dir: Path | None = None, extra_env=None, timeout=30):
        dash = local_dir or self.local_dash
        code = (
            "import sys,importlib.util\n"
            "spec=importlib.util.spec_from_file_location('qqgen', sys.argv[1])\n"
            "m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            "r=m.auto_deploy(sys.argv[2]); print('AUTO_DEPLOY_RESULT', bool(r))\n"
        )
        env = self.env(**(extra_env or {}))
        return run([sys.executable, "-B", "-X", "utf8", "-c", code, str(GEN_CANDIDATE), str(dash)],
                   cwd=self.dash_cwd, env=env, timeout=timeout)

    def begin_hold(self, hold_file: Path, release_file: Path):
        proc = self.start_core(hold_file, release_file)
        deadline = time.time() + 15
        while time.time() < deadline and not hold_file.exists():
            if proc.poll() is not None:
                out, err = proc.communicate()
                raise AssertionError(f"CORE exited early rc={proc.returncode}: {out}\n{err}")
            time.sleep(0.05)
        self.assert_true_hold(hold_file)
        return proc

    def assert_true_hold(self, p: Path):
        if not p.exists():
            raise AssertionError("CORE did not reach hold point while holding lock")

    def snapshot_hashes(self) -> dict:
        return {p.name: sh(p.read_bytes()) for p in sorted(self.local_dash.iterdir()) if p.is_file()}

    def close(self):
        self.td.cleanup()


class Round35ConcurrencyTests(unittest.TestCase):
    def test_actual_core_entry_holds_shared_lock_while_dashboard_defers_then_catches_up(self):
        fx = Fixture()
        try:
            hold, release = fx.base / "core.hold", fx.base / "core.release"
            snap0 = fx.snapshot_hashes()
            core = fx.begin_hold(hold, release)
            # 1) CORE holds shared OS lock. Dashboard local generation is already complete
            #    (local_dashboard files exist); auto_deploy must return quickly without touching repo.
            t0 = time.time()
            dash1 = fx.run_dashboard()
            elapsed = time.time() - t0
            self.assertEqual(dash1.returncode, 0, dash1.stdout + dash1.stderr)
            self.assertLess(elapsed, 8.0)
            self.assertIn("自动部署延迟", dash1.stdout + dash1.stderr)
            self.assertIn("AUTO_DEPLOY_RESULT False", dash1.stdout)
            self.assertEqual(git(fx.repo, "rev-parse", "HEAD").stdout.strip(), fx.base_sha)
            self.assertEqual(git(fx.repo, "status", "--porcelain").stdout.strip(), "")
            self.assertEqual(fx.snapshot_hashes(), snap0, "local generated/snapshot files changed while deferred")
            # 2) Release CORE; it commits its own core change and pushes.
            release.write_text("go", encoding="utf-8")
            out, err = core.communicate(timeout=30)
            self.assertEqual(core.returncode, 0, out + err)
            core_head = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            self.assertNotEqual(core_head, fx.base_sha)
            self.assertIn("core_change.txt", git(fx.repo, "show", "--name-only", "--format=", core_head).stdout)
            self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], core_head)
            # 3) Next dashboard batch: local files updated; actual auto_deploy now catches up delayed data.
            write(fx.local_dash / "dashboard_data.json", "new-dashboard_data.json-v2-next-batch\n")
            snap1 = fx.snapshot_hashes()
            dash2 = fx.run_dashboard()
            self.assertEqual(dash2.returncode, 0, dash2.stdout + dash2.stderr)
            self.assertIn("AUTO_DEPLOY_RESULT True", dash2.stdout)
            new_head = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            self.assertNotEqual(new_head, core_head)
            self.assertEqual(git(fx.repo, "rev-parse", "HEAD^").stdout.strip(), core_head)
            subject = git(fx.repo, "log", "-1", "--format=%s").stdout.strip()
            self.assertRegex(subject, r"^自动部署: dashboard 白名单数据更新 \(\d{2}-\d{2} \d{2}:\d{2}\)$")
            self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], new_head)
            # No lost CORE data, no dirty worktree, snapshot/local files unchanged by copy.
            self.assertEqual((fx.repo / "core_change.txt").read_text().strip(), "core-round35-v1")
            self.assertEqual((fx.repo / "dashboard" / "dashboard_data.json").read_text(encoding="utf-8").strip(),
                             "new-dashboard_data.json-v2-next-batch")
            self.assertEqual((fx.repo / "dashboard" / "dashboard_lite.json").read_text(encoding="utf-8").strip(),
                             "new-dashboard_lite.json-v1")
            self.assertEqual(fx.snapshot_hashes(), snap1)
            self.assertEqual(git(fx.repo, "status", "--porcelain").stdout.strip(), "")
        finally:
            fx.close()

    def test_actual_dashboard_holds_lock_first_and_actual_core_waits(self):
        fx = Fixture()
        try:
            # Slow push via local bare remote hook keeps dashboard's lock held while we start CORE.
            hook = fx.origin / "hooks" / "pre-receive"
            hook.write_text("#!/bin/sh\nsleep 2.5\n", encoding="utf-8")
            snap0 = fx.snapshot_hashes()
            code = (
                "import sys,importlib.util\n"
                "spec=importlib.util.spec_from_file_location('qqgen', sys.argv[1])\n"
                "m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "r=m.auto_deploy(sys.argv[2]); print('AUTO_DEPLOY_RESULT', bool(r))\n"
            )
            dash = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-c", code, str(GEN_CANDIDATE), str(fx.local_dash)],
                cwd=str(fx.dash_cwd), env=fx.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
            )
            # Wait until dashboard actually holds the OS lock (diagnostic metadata only).
            deadline = time.time() + 15
            held = False
            while time.time() < deadline:
                if fx.lock_path.exists():
                    try:
                        meta = json.loads(fx.lock_path.read_text(encoding="utf-8"))
                        if meta.get("owner") == "dashboard:auto_deploy":
                            held = True
                            break
                    except Exception:
                        pass
                if dash.poll() is not None:
                    break
                time.sleep(0.03)
            self.assertTrue(held, "dashboard never reported holding publish lock")
            t0 = time.time()
            core = fx.run_core(timeout=40)
            core_elapsed = time.time() - t0
            d_out, d_err = dash.communicate(timeout=30)
            self.assertEqual(dash.returncode, 0, d_out + d_err)
            self.assertIn("AUTO_DEPLOY_RESULT True", d_out)
            self.assertEqual(core.returncode, 0, core.stdout + core.stderr)
            # CORE had to wait for dashboard's lock (dashboard push hook sleeps 2.5s).
            self.assertGreaterEqual(core_elapsed, 1.0)
            dash_head = git(fx.repo, "rev-parse", "HEAD^").stdout.strip()
            core_head = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            dsub = git(fx.repo, "log", "-1", "--format=%s", dash_head).stdout.strip()
            self.assertRegex(dsub, r"^自动部署: dashboard 白名单数据更新 \(\d{2}-\d{2} \d{2}:\d{2}\)$")
            csub = git(fx.repo, "log", "-1", "--format=%s", core_head).stdout.strip()
            self.assertEqual(csub, "core: round35 test change")
            self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], core_head)
            self.assertEqual((fx.repo / "core_change.txt").read_text().strip(), "core-round35-v1")
            self.assertEqual((fx.repo / "dashboard" / "dashboard_data.json").read_text(encoding="utf-8").strip(),
                             "new-dashboard_data.json-v1")
            self.assertEqual(fx.snapshot_hashes(), snap0)
            self.assertEqual(git(fx.repo, "status", "--porcelain").stdout.strip(), "")
        finally:
            fx.close()

    def test_ordinary_unknown_local_commit_still_blocks_core(self):
        fx = Fixture()
        try:
            hold, release = fx.base / "core.hold", fx.base / "core.release"
            core = fx.begin_hold(hold, release)
            git(fx.repo, "commit", "--allow-empty", "-q", "-m", "manual: unrelated human commit")
            unknown = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            release.write_text("go", encoding="utf-8")
            out, err = core.communicate(timeout=30)
            self.assertNotEqual(core.returncode, 0, out + err)
            self.assertIn("Concurrent commit during collection", out + err)
            self.assertEqual(git(fx.repo, "rev-parse", "HEAD").stdout.strip(), unknown)
            self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], fx.base_sha)
            self.assertEqual((fx.repo / "core_change.txt").read_text(), "v0")
        finally:
            fx.close()

    def test_legitimate_dashboard_fast_forward_during_core_is_accepted_and_preserved(self):
        fx = Fixture()
        try:
            hold, release = fx.base / "core.hold", fx.base / "core.release"
            core = fx.begin_hold(hold, release)
            # Simulate an old/out-of-band dashboard publisher committing exactly the 5 changed whitelist files.
            for n in DASH_FILES[:5]:
                write(fx.repo / "dashboard" / n, f"old-{n}-v1\n")
            git(fx.repo, "add", "--", *DASH_ALLOWED[:5])
            ts = time.strftime("%m-%d %H:%M")
            git(fx.repo, "commit", "-q", "-m", f"自动部署: dashboard 白名单数据更新 ({ts})", "--", *DASH_ALLOWED[:5])
            dash_head = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            git(fx.repo, "push", "-q", "origin", "main")
            release.write_text("go", encoding="utf-8")
            out, err = core.communicate(timeout=30)
            self.assertEqual(core.returncode, 0, out + err)
            self.assertIn("已接受合法 dashboard 白名单快进", out + err)
            core_head = git(fx.repo, "rev-parse", "HEAD").stdout.strip()
            self.assertEqual(git(fx.repo, "rev-parse", "HEAD^").stdout.strip(), dash_head)
            self.assertIn("core_change.txt", git(fx.repo, "show", "--name-only", "--format=", core_head).stdout)
            self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], core_head)
            # both dashboard commit and CORE commit are ancestors of remote main
            self.assertEqual(run(["git", "-C", str(fx.repo), "merge-base", "--is-ancestor", dash_head, core_head]).returncode, 0)
            self.assertEqual(git(fx.repo, "status", "--porcelain").stdout.strip(), "")
        finally:
            fx.close()

    def test_remote_main_change_during_core_fails_closed(self):
        fx = Fixture()
        core = None
        try:
            other = fx.base / "other"
            r = run(["git", "clone", "-q", "-b", "main", str(fx.origin), str(other)])
            self.assertEqual(r.returncode, 0, r.stderr)
            git(other, "config", "user.email", "other@local.invalid")
            git(other, "config", "user.name", "other")
            git(other, "config", "core.autocrlf", "false")
            hold, release = fx.base / "core.hold", fx.base / "core.release"
            core = fx.begin_hold(hold, release)
            try:
                write(other / "remote_unknown.txt", "remote changed\n")
                git(other, "add", "remote_unknown.txt")
                git(other, "commit", "-q", "-m", "manual: unknown remote commit")
                remote_new = git(other, "rev-parse", "HEAD").stdout.strip()
                git(other, "push", "-q", "origin", "main")
                release.write_text("go", encoding="utf-8")
                out, err = core.communicate(timeout=30)
                self.assertNotEqual(core.returncode, 0, out + err)
                self.assertIn("Remote main changed", out + err)
                self.assertEqual(git(fx.repo, "rev-parse", "HEAD").stdout.strip(), fx.base_sha)
                self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], remote_new)
                self.assertEqual((fx.repo / "core_change.txt").read_text(), "v0")
            finally:
                if core.poll() is None:
                    release.write_text("go", encoding="utf-8")
                    core.kill()
                    core.wait(timeout=10)
        finally:
            fx.close()

    def test_stale_lock_file_and_crash_release_do_not_deadlock(self):
        fx = Fixture()
        try:
            # Stale file with dead metadata but no real OS lock: actual CORE entry must still run.
            write(fx.lock_path, '{"owner":"dead-process","pid":999999,"acquired_at":"2026-12-25T00:00:00+08:00"}')
            res = fx.run_core(timeout=30)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("core_change.txt", git(fx.repo, "show", "--name-only", "--format=", "HEAD").stdout)
            # Crash release: a different process holds the real OS lock then is killed; dashboard succeeds.
            fx2 = Fixture()
            try:
                holder_code = (
                    "import sys,time\n"
                    "sys.path.insert(0, sys.argv[1])\n"
                    "import publish_lock\n"
                    "l=publish_lock.PublishLock('crash-holder').acquire(wait=0)\n"
                    "print('LOCKED', flush=True)\n"
                    "time.sleep(60)\n"
                )
                holder = subprocess.Popen(
                    [sys.executable, "-B", "-X", "utf8", "-c", holder_code, str(fx2.repo / "project_b")],
                    env=fx2.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                line = holder.stdout.readline().strip()
                self.assertEqual(line, "LOCKED")
                # While held, dashboard defers.
                d1 = fx2.run_dashboard()
                self.assertIn("AUTO_DEPLOY_RESULT False", d1.stdout)
                # Kill holder; OS releases the byte lock automatically (stale metadata stays).
                holder.kill()
                holder.wait(timeout=10)
                d2 = fx2.run_dashboard()
                self.assertEqual(d2.returncode, 0, d2.stdout + d2.stderr)
                self.assertIn("AUTO_DEPLOY_RESULT True", d2.stdout)
                self.assertNotEqual(git(fx2.repo, "rev-parse", "HEAD").stdout.strip(), fx2.base_sha)
            finally:
                fx2.close()
        finally:
            fx.close()

    def test_lock_timeout_fails_closed_and_leaves_no_commit(self):
        fx = Fixture()
        try:
            holder_code = (
                "import sys,time\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import publish_lock\n"
                "l=publish_lock.PublishLock('unknown-holder').acquire(wait=0)\n"
                "print('LOCKED', flush=True)\n"
                "time.sleep(30)\n"
            )
            holder = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-c", holder_code, str(fx.repo / "project_b")],
                env=fx.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            self.assertEqual(holder.stdout.readline().strip(), "LOCKED")
            try:
                res = fx.run_core(timeout=20, WX409_CORE_PUBLISH_LOCK_WAIT="0.3")
                self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn("Publish lock not acquired", res.stdout + res.stderr)
                self.assertEqual(git(fx.repo, "rev-parse", "HEAD").stdout.strip(), fx.base_sha)
                self.assertEqual((fx.repo / "core_change.txt").read_text(), "v0")
                self.assertEqual(git(fx.repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0], fx.base_sha)
            finally:
                holder.kill()
                holder.wait(timeout=10)
        finally:
            fx.close()

    def test_guard_rejects_non_dashboard_paths_source_changes_adds_and_merges(self):
        # Direct unit coverage of strict fast-forward validation, using a tiny temp git repo.
        with tempfile.TemporaryDirectory(prefix="round35_guard_") as td:
            repo = Path(td) / "r"
            init_git(repo)
            for n in DASH_FILES[:-1]:
                write(repo / "dashboard" / n, f"v0-{n}\n")
            write(repo / "project_b" / "QQ音乐大屏生成器_GEO优化版_源码.py", "gen\n")
            write(repo / "other.txt", "other\n")
            git(repo, "add", "--", *[str(q.relative_to(repo)) for q in repo.rglob("*") if q.is_file() and ".git" not in q.relative_to(repo).parts])
            git(repo, "commit", "-q", "-m", "base")
            base = git(repo, "rev-parse", "HEAD").stdout.strip()
            sys.path.insert(0, str(PB))
            import publish_guard as pg

            def make_commit(paths_lines, msg=None, extra_file=None):
                ts = time.strftime("%m-%d %H:%M")
                subject = msg or f"自动部署: dashboard 白名单数据更新 ({ts})"
                for rel, content in paths_lines:
                    write(repo / rel, content)
                    git(repo, "add", "--", rel)
                if extra_file:
                    write(repo / extra_file, "x\n")
                    git(repo, "add", "--", extra_file)
                git(repo, "commit", "-q", "-m", subject, "--", *[p for p, _ in paths_lines] + ([extra_file] if extra_file else []))
                return git(repo, "rev-parse", "HEAD").stdout.strip()

            good = make_commit([("dashboard/" + DASH_FILES[0], "v1-dashboard_data.json\n")])
            info = pg.validate_dashboard_fast_forward(repo, base, good, initial_dirty_paths=set())
            self.assertEqual(info["paths"], ["dashboard/dashboard_data.json"])
            # Wrong message
            git(repo, "switch", "-q", "-c", "case0", base)
            bad = make_commit([("dashboard/" + DASH_FILES[0], "v1\n")], msg="manual: update dashboard")
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, bad)
            # Source snapshot is not part of the exact dashboard whitelist
            git(repo, "switch", "-q", "-c", "case1", base)
            bad = make_commit([("dashboard/" + DASH_FILES[0], "v1\n"), ("project_b/QQ音乐大屏生成器_GEO优化版_源码.py", "gen2\n")])
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, bad)
            # Non-dashboard path
            git(repo, "switch", "-q", "-c", "case2", base)
            bad = make_commit([("dashboard/" + DASH_FILES[0], "v1\n"), ("other.txt", "changed\n")])
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, bad)
            # Added (non-M) file in allowlist
            git(repo, "switch", "-q", "-c", "case3", base)
            bad = make_commit([("dashboard/" + DASH_FILES[0], "v1\n")], extra_file="dashboard/" + DASH_FILES[-1])
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, bad)
            # Dirtiness overlap at CORE start
            git(repo, "switch", "-q", "-c", "case4", base)
            good2 = make_commit([("dashboard/" + DASH_FILES[0], "v1\n")])
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, good2, initial_dirty_paths={"dashboard/dashboard_data.json"})
            # Merge commit rejection
            git(repo, "switch", "-q", "-c", "case5", base)
            git(repo, "checkout", "-q", "-b", "side")
            write(repo / "side.txt", "side\n"); git(repo, "add", "side.txt"); git(repo, "commit", "-q", "-m", "side")
            git(repo, "checkout", "-q", "case5")
            make_commit([("dashboard/" + DASH_FILES[1], "v1\n")])
            git(repo, "merge", "--no-ff", "-q", "side", "-m", "merge side")
            merged = git(repo, "rev-parse", "HEAD").stdout.strip()
            with self.assertRaises(pg.PublishGuardError):
                pg.validate_dashboard_fast_forward(repo, base, merged)


if __name__ == "__main__":
    unittest.main(verbosity=2)
