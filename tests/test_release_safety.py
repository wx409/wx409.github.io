# -*- coding: utf-8 -*-
"""Release-safety regression tests (run in the real release clone, not the original worktree).

Covers:
  A. authoritative llms generator is redirected to this checkout; counts derive from manifests; audit_caliber passes
  B. audit_git_sync.py --check-only / WX409_NO_PUSH never pushes
  C. deploy_all.py --safe-build / --no-push / --no-notify skips push & IndexNow; critical step failure exits 2
  D. build_compact.py actually propagates build_vnext failure (exit 2) without overwriting the existing root entry
"""
from __future__ import annotations
import contextlib, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    env = dict(os.environ); env["PYTHONDONTWRITEBYTECODE"] = "1"

    # ---------- A. authoritative llms wrapper ----------
    wrapper = PB / "run_generate_llms.py"
    chk("authoritative llms wrapper exists", wrapper.exists())
    pre = sha(ROOT / "llms.txt")
    r = subprocess.run([sys.executable, "-X", "utf8", str(wrapper)], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    chk("authoritative wrapper exit 0", r.returncode == 0, r.stderr[-250:])
    kb = json.loads((ROOT / "data/kb/manifest.json").read_text("utf-8"))
    sem = json.loads((ROOT / "data/kb/semantic/manifest.json").read_text("utf-8"))
    facts = kb.get("facts"); relations = kb.get("relations"); ent = sum((kb.get("entities_by_type") or {}).values()); sem_docs = sem.get("doc_count")
    llms_after_wrapper = (ROOT / "llms.txt").read_text("utf-8")
    chk("wrapper wrote manifest-derived facts/entities/relations/semantic counts",
        f"KB facts {facts} / relations {relations} / entities {ent}" in llms_after_wrapper and f"原子事实 {facts} 条" in llms_after_wrapper and f"实体注册表" in llms_after_wrapper and f"，{ent}个）" in llms_after_wrapper and f"实体关系边（{relations}条）" in llms_after_wrapper and f"{sem_docs}条文档" in llms_after_wrapper,
        f"facts={facts} entities={ent} relations={relations} semantic={sem_docs}")
    # add VNext section back (as deploy_all does at its final step), then ensure idempotence + audit_caliber
    r = subprocess.run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    chk("build_vnext after authoritative llms exit 0", r.returncode == 0, r.stderr[-200:])
    h1 = sha(ROOT / "llms.txt")
    r = subprocess.run([sys.executable, "-X", "utf8", str(wrapper)], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    r2 = subprocess.run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    h2 = sha(ROOT / "llms.txt")
    chk("authoritative llms + VNext section idempotent", r.returncode == 0 and r2.returncode == 0 and h1 == h2, h1[:12])
    r = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_caliber.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    chk("audit_caliber passes after authoritative llms regeneration", r.returncode == 0 and "全部一致" in r.stdout, (r.stdout or "").strip().splitlines()[-1] if r.stdout else r.stderr[-200:])

    # ---------- B. audit_git_sync no-push guard ----------
    ags = load_mod("ags_test", PB / "audit_git_sync.py")
    calls = []
    def fake_run(*a):
        calls.append(a)
        class R:
            pass
        if a[:2] == ("git", "status"):
            R.stdout = "## main...origin/main [ahead 2]\n"
            return R()
        R.stdout = ""; R.stderr = ""; R.returncode = 0
        return R()
    ags.run = fake_run
    oldenv = os.environ.get("WX409_NO_PUSH"); os.environ["WX409_NO_PUSH"] = "1"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ags.main()
    os.environ.pop("WX409_NO_PUSH", None)
    chk("WX409_NO_PUSH guard: no git push and returns 0", rc == 0 and not any("push" in c for c in calls) and "NO-PUSH" in buf.getvalue(), f"calls={calls} rc={rc}")
    # --check-only too
    calls.clear(); oldargv = sys.argv[:]; sys.argv = ["audit_git_sync.py", "--check-only"]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ags.main()
    sys.argv = oldargv
    chk("audit_git_sync --check-only: no git push", rc == 0 and not any("push" in c for c in calls) and "NO-PUSH" in buf.getvalue(), f"calls={calls}")

    # ---------- C. deploy_all safe flags + exit propagation ----------
    # load module under a name that matches its real path so its ROOT is correct
    spec = importlib.util.spec_from_file_location("deploy_all_test", str(PB / "deploy_all.py"))
    da = importlib.util.module_from_spec(spec); spec.loader.exec_module(da)
    chk("deploy_all default STEPS uses safe llms wrapper (not E:\\ absolute)", any(Path(s[0]).name == "run_generate_llms.py" for s in da.STEPS) and not any(Path(s[0]).name == "generate_llms.py" or "E:\\\\wx" in str(s[0]) for s in da.STEPS))
    # safe-build: skip audit_git_sync and never call notify
    old_steps, old_argv = da.STEPS, sys.argv[:]
    notified = {"called": False}
    da.notify_indexnow = lambda: (notified.__setitem__("called", True) or True)
    da.STEPS = [(str(PB / "audit_git_sync.py"), "sync", True), (str(PB / "build_vnext.py"), "vn", True)]
    # use a valid temp output? build_vnext writes candidate same content; safe & idempotent
    sys.argv = ["deploy_all.py", "--safe-build"]
    buf = io.StringIO()
    rc = None
    try:
        with contextlib.redirect_stdout(buf):
            da.main()
    except SystemExit as e:
        rc = e.code
    out = buf.getvalue()
    chk("deploy_all --safe-build runs build_vnext, skips audit_git_sync & notify, no commit/push", rc is None and "[NO-PUSH]" in out and "跳过 audit_git_sync.py" in out and "跳过提交" in out and not notified["called"] and "已提交:" not in out and "IndexNow 通知" not in out, out[-260:])
    # notify-only with --no-notify must not call notify_indexnow
    sys.argv = ["deploy_all.py", "--notify-only", "--no-notify"]
    buf = io.StringIO(); notified["called"] = False
    with contextlib.redirect_stdout(buf):
        da.main()
    chk("deploy_all --notify-only --no-notify is a no-op", not notified["called"] and "NO-NOTIFY" in buf.getvalue(), buf.getvalue()[:120])
    # failure propagation: bad tour xlsx -> build_vnext returns 2 -> deploy_all exits 2 and product unchanged
    before = {k: sha(ROOT / k) for k in ("index.html", "vnext/index.html", "vnext/career.html", "llms.txt", "data/vnext_build_manifest.json")}
    bad_x = ROOT.parent / "does_not_exist_tour_table.xlsx"
    old_x = os.environ.get("WX409_TOUR_XLSX"); os.environ["WX409_TOUR_XLSX"] = str(bad_x)
    da.STEPS = [(str(PB / "build_vnext.py"), "vn", True), (str(PB / "audit_vnext_public.py"), "audit", True)]
    sys.argv = ["deploy_all.py", "--safe-build"]
    buf = io.StringIO(); rc = None
    try:
        with contextlib.redirect_stdout(buf):
            da.main()
    except SystemExit as e:
        rc = e.code
    finally:
        if old_x is None: os.environ.pop("WX409_TOUR_XLSX", None)
        else: os.environ["WX409_TOUR_XLSX"] = old_x
    after = {k: sha(ROOT / k) for k in before}
    chk("deploy_all failure propagation: critical VNext failure -> SystemExit 2, product untouched", rc == 2 and before == after and "流水线中止于关键步骤" in buf.getvalue() and "[FAIL]" in buf.getvalue(), f"rc={rc} out_tail={buf.getvalue()[-220:]}")
    da.STEPS = old_steps; sys.argv = old_argv

    # ---------- D. actual build_compact failure propagation in disposable worktree ----------
    wt = ROOT.parent / "failtest_worktree"
    if wt.exists():
        subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(wt)], capture_output=True)
        if wt.exists(): shutil.rmtree(wt, ignore_errors=True)
    add = subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach", str(wt), "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    chk("disposable worktree created for build_compact failure test", add.returncode == 0, add.stderr[-200:])
    if add.returncode == 0:
        try:
            root_before = sha(wt / "index.html")
            env_bad = dict(os.environ); env_bad["WX409_TOUR_XLSX"] = str(bad_x); env_bad["PYTHONDONTWRITEBYTECODE"] = "1"
            rc_bad = subprocess.run([sys.executable, "-X", "utf8", str(wt / "project_b/build_compact.py")], cwd=str(wt), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env_bad, timeout=120)
            root_after = sha(wt / "index.html")
            errfile = wt / "temp" / "vnext_build_error.json"
            err_text = errfile.read_text("utf-8", errors="ignore") if errfile.exists() else ""
            chk("build_compact propagates build_vnext failure (exit 2), keeps root entry intact", rc_bad.returncode == 2 and root_before == root_after and errfile.exists() and '"ok": false' in err_text and ("xlsx" in err_text.lower() or "长表" in err_text), f"rc={rc_bad.returncode} root_same={root_before == root_after} err={errfile.exists()} text={err_text[:180]}")
            # success path
            env_ok = dict(os.environ); env_ok["PYTHONDONTWRITEBYTECODE"] = "1"
            rc_ok = subprocess.run([sys.executable, "-X", "utf8", str(wt / "project_b/build_compact.py")], cwd=str(wt), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env_ok, timeout=120)
            ok_idx = (wt / "index.html").read_text("utf-8", errors="ignore")
            chk("build_compact success keeps root as VNext entry (exit 0)", rc_ok.returncode == 0 and "VNEXT-ROOT-ENTRY:START" in ok_idx and "低处的微光｜王晰人物资料馆" in ok_idx, f"rc={rc_ok.returncode}")
        finally:
            subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(wt)], capture_output=True)
    ok = all(c["ok"] for c in CHECKS)
    report = {"ok": ok, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}
    outdir = ROOT.parent / "release_checks"; outdir.mkdir(exist_ok=True)
    (outdir / "test_release_safety_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 68); print("release safety tests:", report["summary"], "overall=" + ("PASS" if ok else "FAIL")); print("=" * 68)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
