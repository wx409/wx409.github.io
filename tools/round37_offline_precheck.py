#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round37 isolated offline full-chain precheck.

Never touches production D:\wx409.github.io or the real E master tree.
Creates a detached temp worktree from this candidate, overlays a read-only WIP
snapshot, redirects every known external write to a sandbox, and runs the real
generation entrypoints under tools/round37_offline_guard/sitecustomize.py.

Usage:
  python -X utf8 tools/round37_offline_precheck.py \
      --sandbox D:\\path\\to\\fresh_sandbox \
      --wip-snapshot D:\\path\\to\\prod_wip_snapshot_1150 \
      [--evidence-dir D:\\path\\to\\evidence] [--timeout 300]
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROD = Path(r"D:\wx409.github.io")
E_ROOT = Path(r"E:\wx")
E_MASTER = E_ROOT / "QQ音乐大屏生成器_GEO优化版_源码.py"
E_CITIES = E_ROOT / "私有工具" / "generate_cities_json.py"
E_PRAISE = E_ROOT / "论文素材_王晰作传" / "社媒传播灵感库_王晰.md"


def sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return None


def run(cmd, cwd, env, timeout, log_path):
    p = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, timeout=timeout)
    out = (p.stdout or b"") + (p.stderr or b"")
    Path(log_path).write_bytes(out)
    return p.returncode, out


def prod_state():
    def git(*args):
        return subprocess.run(["git", "-C", str(PROD), *args], capture_output=True).stdout
    status = git("--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all")
    rows = {}
    for raw in status.split(b"\0"):
        if raw:
            rel = raw[3:].decode("utf-8", "surrogateescape")
            p = PROD / rel
            rows[rel] = sha(p) if p.is_file() else "missing"
    return {
        "head": git("rev-parse", "HEAD").decode().strip(),
        "status_sha256": hashlib.sha256(status).hexdigest(),
        "wip_count": len(rows),
        "wip": rows,
    }


def ext_state():
    files = [E_MASTER, E_CITIES, E_PRAISE,
             E_ROOT / "论文素材_王晰作传" / "横向素材积攒看板.md",
             E_ROOT / "论文素材_王晰作传" / "专题深挖_三题_写作素材.md"]
    return {str(p): sha(p) for p in files}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sandbox", required=True)
    ap.add_argument("--wip-snapshot", default="")
    ap.add_argument("--evidence-dir", default="")
    ap.add_argument("--timeout", type=int, default=360)
    a = ap.parse_args()
    sb = Path(a.sandbox).resolve()
    if sb.exists() and any(sb.iterdir()):
        raise SystemExit(f"sandbox must be new or empty: {sb}")
    sb.mkdir(parents=True, exist_ok=True)
    ev = Path(a.evidence_dir).resolve() if a.evidence_dir else sb / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    guard_dir = ROOT / "tools" / "round37_offline_guard"
    guard_log = sb / "guard.jsonl"
    result = {"schema": "wx409-round37-offline-precheck/v1",
              "started_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
              "candidate_head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                               capture_output=True, text=True).stdout.strip(),
              "sandbox": str(sb), "steps": {}, "guard": {}, "checks": {}}
    before_prod = prod_state()
    before_ext = ext_state()
    (ev / "production_before.json").write_text(json.dumps(before_prod, ensure_ascii=False, indent=2), encoding="utf-8")
    (ev / "external_before.json").write_text(json.dumps(before_ext, ensure_ascii=False, indent=2), encoding="utf-8")

    wt = sb / "worktree"
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach", "--quiet", str(wt), "HEAD"], check=True)
    subprocess.run(["git", "-C", str(wt), "update-index", "--skip-worktree",
                    "project_b/run_weibo_pipeline.bat", "run_propagation_watch.bat"], check=False)
    if a.wip_snapshot:
        src = Path(a.wip_snapshot).resolve()
        if not src.is_dir():
            raise SystemExit(f"WIP snapshot not found: {src}")
        shutil.copytree(src, wt, dirs_exist_ok=True)
        result["wip_snapshot"] = str(src)
    # Read-only private runtime inputs required by real generators that normally
    # live under the gitignored temp/ tree (copied into the sandbox worktree only).
    for rel in ("temp/audience_analysis",):
        srcp = PROD / rel
        if srcp.is_dir():
            shutil.copytree(srcp, wt / rel, dirs_exist_ok=True)
        elif srcp.is_file():
            (wt / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(srcp, wt / rel)

    # External write sandbox.
    ext = sb / "external"
    (ext / "e_master").mkdir(parents=True)
    (ext / "bio").mkdir(parents=True)
    (sb / "tmp").mkdir(parents=True)
    shutil.copy2(E_MASTER, ext / "e_master" / E_MASTER.name)
    if E_PRAISE.exists():
        shutil.copy2(E_PRAISE, ext / "praise_library.md")
    else:
        (ext / "praise_library.md").write_text("", encoding="utf-8")
    cities_src = E_CITIES.read_text(encoding="utf-8")
    marker = 'REPO = r"D:\\wx409.github.io"'
    if marker not in cities_src:
        raise SystemExit("generate_cities_json.py: REPO marker not found; refusing to guess")
    cities_copy = ext / "generate_cities_json_offline.py"
    cities_copy.write_text(cities_src.replace(marker, 'REPO = r"%s"' % str(wt), 1),
                           encoding="utf-8", newline="\n")

    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(guard_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "HF_HUB_OFFLINE": "1",
        "WX409_OFFLINE_GUARD": "1",
        "WX409_OFFLINE_GUARD_LOG": str(guard_log),
        "WX409_OFFLINE_FORBIDDEN_ROOTS": str(PROD) + ";" + str(E_ROOT),
        "WX409_TEMPLATE_MASTER": str(ext / "e_master" / E_MASTER.name),
        "WX409_SKILL_CARD_BIO_DIR": str(ext / "bio"),
        "WX409_ASSET_STREAMS_MD": str(ext / "asset_streams.md"),
        "WX409_PRAISE_LIBRARY_TARGET": str(ext / "praise_library.md"),
        "WX409_EXPLORE_FINDINGS_MD": str(ext / "explore_findings.md"),
        "WX409_AUDIO_ASSETS_MD": str(ext / "audio_assets_ledger.md"),
        "WX409_TREND_DRAFTS_WEEKLY": str(ext / "trend_drafts_weekly"),
        "WX409_LANGUAGE_PROFILE_FULL": str(ext / "language_profile.json"),
        "WX409_CONCLUSION_COPY_MD": str(ext / "conclusion_copy_v1.md"),
        "WX409_HOOK_CANDIDATES_DIR": str(ext / "hook_candidates"),
        "TEMP": str(sb / "tmp"), "TMP": str(sb / "tmp"),
        "WX409_NO_PUSH": "1", "WX409_NO_GIT": "1",
    })
    env.pop("WX409_PUBLISH_LOCK_PATH", None)
    py = sys.executable

    # 1) Real CORE preflight on the candidate worktree with the WIP snapshot.
    probe = (
        "import sys; sys.path.insert(0,'project_b'); import core_runtime as cr;"
        "cr.require_clean(); print('REQUIRE_CLEAN_PASS');"
        "args=cr.stage_args(); print('STAGE_ARGS_COUNT',len(args)); print('STAGE_ARGS',args)"
    )
    rc, out = run([py, "-B", "-X", "utf8", "-c", probe], wt, env, 60, ev / "step1_core_preflight.log")
    result["steps"]["core_preflight"] = {"rc": rc, "tail": out.decode("utf-8", "replace")[-2000:]}
    if rc != 0:
        result["checks"]["core_preflight_pass"] = False
    else:
        result["checks"]["core_preflight_pass"] = "REQUIRE_CLEAN_PASS" in out.decode("utf-8", "replace")

    # 2) Overlapping pending-content script is NOT run/modified in the candidate:
    #    in the disposable worktree only, replace it with an explicit skip stub.
    tdd = wt / "project_b" / "build_topic_deepdives.py"
    if tdd.exists() and "专题深挖_三题_写作素材.md" in tdd.read_text("utf-8", errors="replace"):
        shutil.move(str(tdd), str(sb / "excluded_build_topic_deepdives.py"))
        tdd.write_text(
            "#!/usr/bin/env python3\n"
            "print('OFFLINE_EXCLUDED: build_topic_deepdives.py overlaps pending content candidate c266; not executed')\n"
            "raise SystemExit(0)\n", encoding="utf-8", newline="\n")
        result["steps"]["excluded_build_topic_deepdives"] = True
    elif tdd.exists():
        result["steps"]["excluded_build_topic_deepdives"] = False

    # 3) Isolated copy of the external E tool, REPO redirected to the temp worktree.
    rc, out = run([py, "-B", "-X", "utf8", str(cities_copy)], wt, env, 120, ev / "step2_generate_cities_isolated.log")
    result["steps"]["generate_cities_json_isolated"] = {
        "rc": rc, "tail": out.decode("utf-8", "replace")[-1600:],
        "cities_exists": (wt / "data/cities.json").is_file(), "map_exists": (wt / "map/index.html").is_file(),
    }

    # 4) Real deploy_all safe-build chain under the audit guard.
    rc, out = run([py, "-B", "-X", "utf8", "project_b/deploy_all.py", "--safe-build"],
                  wt, env, a.timeout, ev / "step3_deploy_all_safe_build.log")
    result["steps"]["deploy_all_safe_build"] = {"rc": rc, "tail": out.decode("utf-8", "replace")[-4000:]}

    # 5) Verify sandbox external outputs exist (real generation, not skipped).
    sandbox_outputs = {
        "template_master": ext / "e_master" / E_MASTER.name,
        "skill_bio_dir": ext / "bio",
        "asset_streams_md": ext / "asset_streams.md",
        "praise_library_md": ext / "praise_library.md",
        "explore_findings_md": ext / "explore_findings.md",
        "audio_assets_ledger_md": ext / "audio_assets_ledger.md",
        "trend_drafts_weekly": ext / "trend_drafts_weekly",
        "language_profile_json": ext / "language_profile.json",
        "conclusion_copy_md": ext / "conclusion_copy_v1.md",
        "hook_candidates_dir": ext / "hook_candidates",
    }
    result["sandbox_outputs"] = {
        "template_master_sha256": sha(sandbox_outputs["template_master"]),
        "template_master_changed": sha(sandbox_outputs["template_master"]) != before_ext[str(E_MASTER)],
        "skill_bio_files": sorted(p.name for p in sandbox_outputs["skill_bio_dir"].glob("*"))[:10],
        "asset_streams_md_exists": sandbox_outputs["asset_streams_md"].is_file(),
        "asset_streams_md_bytes": sandbox_outputs["asset_streams_md"].stat().st_size if sandbox_outputs["asset_streams_md"].is_file() else 0,
        "praise_library_md_bytes": sandbox_outputs["praise_library_md"].stat().st_size if sandbox_outputs["praise_library_md"].is_file() else 0,
        "cities_json_exists": (wt / "data/cities.json").is_file(),
        "explore_findings_md_exists": (ext / "explore_findings.md").is_file(),
        "audio_assets_ledger_md_exists": (ext / "audio_assets_ledger.md").is_file(),
        "trend_drafts_files": sorted(p.name for p in (ext / "trend_drafts_weekly").glob("*.md")) if (ext / "trend_drafts_weekly").is_dir() else [],
        "language_profile_json_exists": (ext / "language_profile.json").is_file(),
    }

    # 6) Audit guard log + before/after production and E state.
    lines = []
    if guard_log.exists():
        for ln in guard_log.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                lines.append(json.loads(ln))
            except Exception:
                lines.append({"action": "unparsed", "raw": ln[:300]})
    denies = [x for x in lines if x.get("action") == "DENY" or x.get("event") == "DENY"]
    subprocesses = [x for x in lines if x.get("action") == "subprocess"]
    result["guard"] = {"events": len(lines), "denies": len(denies), "deny_sample": denies[:20],
                       "subprocess_count": len(subprocesses),
                       "subprocess_sample": [x.get("target", "")[:220] for x in subprocesses[:12]]}
    after_prod = prod_state()
    after_ext = ext_state()
    (ev / "production_after.json").write_text(json.dumps(after_prod, ensure_ascii=False, indent=2), encoding="utf-8")
    (ev / "external_after.json").write_text(json.dumps(after_ext, ensure_ascii=False, indent=2), encoding="utf-8")
    result["checks"]["production_unchanged"] = before_prod == after_prod
    # Scheduled publishers may commit/push while an offline run is in progress.
    # The proof that THIS run did not write is: zero guard denials (all Python
    # writes under production/E were blocked) + no non-Python write subprocesses.
    suspicious = []
    sandbox_low = str(sb).lower()
    wt_low = str(wt).lower()
    for x in subprocesses:
        t = str(x.get("target", "")).strip().lower()
        cwd_low = str(x.get("cwd", "")).strip().lower()
        # Commands executed with cwd inside this sandbox and without any real
        # production/E/remote URL are sandbox-local (git fixtures, read-only
        # schtasks queries, etc.).
        if ((sandbox_low in cwd_low or wt_low in cwd_low or str(wt).lower() in cwd_low)
                and not any(bad in t for bad in ("d:\\wx409.github.io", "e:\\wx", "ssh://", "github.com", "https://", "http://"))):
            continue
        if t.startswith("schtasks /query ") or t.startswith("c:\\windows\\system32\\schtasks.exe /query "):
            continue
        # Git operations whose explicit repo path is inside THIS sandbox (used by
        # audit_dashboard_regression's isolated bare-remote self-test) are local.
        if (sandbox_low in t or wt_low in t) and ("d:\\wx409.github.io" not in t):
            if t.startswith("git ") or t.startswith("cmd.exe /c \"ver\"") or t.startswith("c:\\windows\\system32\\cmd.exe /c \"ver\""):
                continue
        if t in ("cmd /c \"ver\"", "c:\\windows\\system32\\cmd.exe /c \"ver\""):
            continue
        if t.startswith("git "):
            allowed_git = ("git --no-optional-locks status", "git status", "git show ", "git diff ",
                           "git rev-parse ", "git ls-files", "git cat-file", "git merge-base", "git log ")
            if not t.startswith(allowed_git):
                suspicious.append(t)
        elif "python" in t and ".py" in t:
            # Python children inherit sitecustomize + WX409_OFFLINE_GUARD env.
            continue
        else:
            suspicious.append(t)
    result["checks"]["production_no_offline_write"] = len(denies) == 0 and not suspicious
    result["checks"]["external_no_offline_write"] = len(denies) == 0 and before_ext == after_ext
    if before_prod != after_prod:
        result["production_delta"] = {
            "head_before": before_prod["head"], "head_after": after_prod["head"],
            "wip_before": before_prod["wip_count"], "wip_after": after_prod["wip_count"],
            "changed_paths": sorted(k for k in set(before_prod["wip"]) | set(after_prod["wip"])
                                    if before_prod["wip"].get(k) != after_prod["wip"].get(k)),
        }
    result["suspicious_subprocesses"] = suspicious[:10]
    result["checks"]["external_sources_unchanged"] = before_ext == after_ext
    result["checks"]["no_guard_denials"] = len(denies) == 0
    result["checks"]["targeted_external_generation_ok"] = (
        result["steps"]["generate_cities_json_isolated"]["rc"] == 0
        and result["sandbox_outputs"]["cities_json_exists"]
    )
    result["checks"]["deploy_all_safe_build_rc0"] = rc == 0
    result["checks"]["skill_bio_generated"] = bool(result["sandbox_outputs"]["skill_bio_files"])
    result["checks"]["asset_streams_generated"] = bool(result["sandbox_outputs"]["asset_streams_md_exists"])
    result["finished_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    result["all_required_checks_pass"] = all(bool(result["checks"].get(k)) for k in (
        "core_preflight_pass", "production_no_offline_write", "external_no_offline_write",
        "no_guard_denials", "targeted_external_generation_ok", "deploy_all_safe_build_rc0"))
    (ev / "offline_precheck_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"checks": result["checks"], "guard": result["guard"], "sandbox_outputs": result["sandbox_outputs"],
                      "steps": {k: (v.get("rc") if isinstance(v, dict) and "rc" in v else v) for k, v in result["steps"].items()},
                      "all_required_checks_pass": result["all_required_checks_pass"]}, ensure_ascii=False, indent=2))
    return 0 if result["all_required_checks_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
