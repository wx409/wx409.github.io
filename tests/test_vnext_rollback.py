# -*- coding: utf-8 -*-
"""Rollback/mutex regression tests for build_vnext multi-file commit (Phase: release blocker fix)."""
from __future__ import annotations
import hashlib, importlib.util, io, json, os, shutil, subprocess, sys, contextlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
OUT = ROOT.parent / "vnext_rollback_test"
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_hash(d: Path):
    return {p.relative_to(d).as_posix(): sha(p) for p in sorted(d.rglob("*")) if p.is_file() and "temp" not in p.relative_to(d).parts}


def run_builder(out: Path, extra_env=None):
    env = dict(os.environ); env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env: env.update(extra_env)
    return subprocess.run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py"), "--output-root", str(out)], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)


def temp_leftovers(out: Path):
    temp = out / "temp"
    if not temp.exists(): return []
    bad = []
    for p in temp.rglob("*"):
        if p.name.endswith(".vnext.tmp") or p.name.endswith(".vnext.rollback.tmp") or p.name.startswith("vnext_rollback_") or p.name == "vnext_write.lock":
            bad.append(p.relative_to(out).as_posix())
    return bad


def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    r = run_builder(OUT)
    chk("initial valid build exit 0", r.returncode == 0, r.stderr[-200:])
    base = tree_hash(OUT)
    chk("initial valid build has 23 product files (incl. 4 topic pages + topics_search.js)", len(base) == 23, len(base))
    keyfiles = ["index.html", "vnext/career.html", "vnext/index.html", "vnext/data/vnext_data.js", "vnext/data/topics_search.js",
                "vnext/topics/index.html", "vnext/topics/low-voice-and-choice.html", "vnext/topics/poetry-and-voice.html",
                "vnext/topics/voice-as-instrument.html",
                "llms.txt", "sitemap.xml", "data/vnext_build_manifest.json"]
    # Inject failure at first / middle / near-end / last replace; every live product must be byte-identical afterwards.
    for n in (1, 4, 9, 18, 23):
        r = run_builder(OUT, {"WX409_VNEXT_TEST_FAIL_REPLACE": str(n), "WX409_VNEXT_LOCK_TIMEOUT": "1"})
        after = tree_hash(OUT)
        errp = OUT / "temp" / "vnext_build_error.json"
        err = errp.read_text("utf-8") if errp.exists() else ""
        chk(f"inject replace #{n}: exit 2", r.returncode == 2, r.returncode)
        chk(f"inject replace #{n}: all 23 products byte-identical to pre-run", after == base, f"changed={[k for k in base if after.get(k)!=base[k]][:4]}")
        chk(f"inject replace #{n}: key artifacts byte-identical", all(sha(OUT / k) == base[k] for k in keyfiles))
        chk(f"inject replace #{n}: explicit rollback error written", f"第 {n} 个产物失败" in err and "逐字节回滚" in err, err[:180])
        chk(f"inject replace #{n}: no .vnext.tmp / rollback temp / backup dir / stale lock", not temp_leftovers(OUT), temp_leftovers(OUT)[:5])
        # remove error json to keep next check clean (error is expected ignored temp artifact)
        if errp.exists(): errp.unlink()
    # After injected failures a normal build succeeds and clears error/temps again.
    r = run_builder(OUT, {"WX409_VNEXT_TEST_CLEAR": "1"})
    chk("normal build after rollback tests succeeds and remains clean", r.returncode == 0 and tree_hash(OUT) == base and not temp_leftovers(OUT) and not (OUT / "temp" / "vnext_build_error.json").exists(), r.stderr[-150:])
    # Mutex: an existing lock held by another builder makes this run fail fast without touching products or stealing the lock.
    lock = OUT / "temp" / "vnext_write.lock"
    lock.write_text("held-by-test\n", encoding="utf-8")
    r = run_builder(OUT, {"WX409_VNEXT_LOCK_TIMEOUT": "0.3"})
    errp = OUT / "temp" / "vnext_build_error.json"
    err = errp.read_text("utf-8") if errp.exists() else ""
    chk("mutex: held lock → exit 2, products unchanged, lock not stolen", r.returncode == 2 and tree_hash(OUT) == base and lock.exists() and "锁" in err and "写入" in err, f"rc={r.returncode} err={err[:160]}")
    lock.unlink()
    if errp.exists(): errp.unlink()
    # deploy_all chain: critical build_vnext failure via injected replace failure must abort SystemExit(2), not commit/push/notify, product intact.
    spec = importlib.util.spec_from_file_location("deploy_all_for_rollback_test", str(PB / "deploy_all.py"))
    da = importlib.util.module_from_spec(spec); spec.loader.exec_module(da)
    old_steps, old_argv = da.STEPS, sys.argv[:]
    notified = {"called": False}
    da.notify_indexnow = lambda: (notified.__setitem__("called", True) or True)
    da.STEPS = [(str(PB / "build_vnext.py"), "vnext", True), (str(PB / "audit_vnext_public.py"), "audit", True)]
    before_head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    before = {k: sha(ROOT / k) for k in keyfiles if (ROOT / k).exists()}
    os.environ["WX409_VNEXT_TEST_FAIL_REPLACE"] = "4"
    os.environ["WX409_VNEXT_LOCK_TIMEOUT"] = "2"
    sys.argv = ["deploy_all.py", "--safe-build"]
    buf = io.StringIO(); rc = None
    try:
        with contextlib.redirect_stdout(buf):
            da.main()
    except SystemExit as e:
        rc = e.code
    finally:
        os.environ.pop("WX409_VNEXT_TEST_FAIL_REPLACE", None)
        os.environ.pop("WX409_VNEXT_LOCK_TIMEOUT", None)
        da.STEPS = old_steps; sys.argv = old_argv
    after_head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    after = {k: sha(ROOT / k) for k in before}
    out_txt = buf.getvalue()
    chk("deploy_all chain: injected replace failure → SystemExit 2, critical abort, no commit/push/notify", rc == 2 and before == after and before_head == after_head and not notified["called"] and "流水线中止于关键步骤" in out_txt and "已提交:" not in out_txt, f"rc={rc} unchanged={before==after} head_same={before_head==after_head} tail={out_txt[-180:]}")
    chk("deploy_all chain: no temp/backup leftovers in candidate", not temp_leftovers(ROOT), temp_leftovers(ROOT)[:5])
    # cleanup candidate error json from injected failure? leave temp ignored or remove our test error if written. Do NOT remove unrelated error files; only if present and clearly ours.
    errp = ROOT / "temp" / "vnext_build_error.json"
    if errp.exists():
        try: errp.unlink()
        except Exception: pass
    ok = all(c["ok"] for c in CHECKS)
    outdir = ROOT.parent / "release_checks"; outdir.mkdir(exist_ok=True)
    (outdir / "test_vnext_rollback_report.json").write_text(json.dumps({"ok": ok, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 66); print("rollback tests:", f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "overall=" + ("PASS" if ok else "FAIL")); print("=" * 66)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
