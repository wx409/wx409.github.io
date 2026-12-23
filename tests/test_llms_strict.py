# -*- coding: utf-8 -*-
"""P0 GEO regression tests: strict acoustic v1.0 llms generator (2026-12-24).

Verifies:
  A. two generations are byte-identical; strict v1.0 claims only; dynamic KB / tour counts; old archive URLs;
  B. stale-template injection and env source override cannot revive old B1/YIN/p-value/complete-six-tours wording;
  C. injected stale content in final text is rejected with exit 2, previous valid llms is untouched, no temp leftovers;
  D. actual deploy_all chain propagates the failure as SystemExit 2 without commit/push/notify;
  E. phase3_cleanup.llms is a no-op guard and legacy-home/elevator metadata no longer carries stale current claims.
"""
from __future__ import annotations
import contextlib, hashlib, importlib.util, io, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import generate_llms_strict as gls  # noqa: E402
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def run(cmd, extra_env=None, timeout=120):
    env = dict(os.environ); env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env: env.update(extra_env)
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)


def main():
    out = ROOT / "llms.txt"
    # Start from a known good full build (strict body + VNext section)
    r = run([sys.executable, "-X", "utf8", str(PB / "generate_llms_strict.py")])
    r2 = run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py")])
    chk("initial strict generation + build_vnext exit 0", r.returncode == 0 and r2.returncode == 0, r.stderr[-200:] + r2.stderr[-200:])
    good_full = out.read_bytes()
    h_full = sha_bytes(good_full)
    # A1: strict generator twice -> identical body (without VNext suffix)
    r = run([sys.executable, "-X", "utf8", str(PB / "generate_llms_strict.py")])
    h1 = sha(out); b1 = out.read_bytes()
    r_a = run([sys.executable, "-X", "utf8", str(PB / "generate_llms_strict.py")])
    h2 = sha(out)
    chk("strict generator twice is byte-identical", r.returncode == 0 and r_a.returncode == 0 and h1 == h2 and b"LLMS-STRICT: v1.0" in b1, h1[:12])
    txt = b1.decode("utf-8")
    # A2: strict acoustic content & prohibition of old current claims
    required = ["61.5–61.9Hz", "0.31–0.34 秒", "低音触达候选", "不列稳定音", "703Hz", "0.29 秒", "待复核", "不列为已确认最高音或最高稳定音", "data/acoustic_usable_v1.json", "acoustic-v1.html", "声学数据复核提示（2026-12-20）", "三级读数制度", "局限性声明"]
    chk("strict claims present (B1 61.5–61.9Hz/0.31–0.34s candidate, F5 703Hz/0.29s candidate)", all(s in txt for s in required), [s for s in required if s not in txt])
    stale = ["最低稳定音达 B1", "最低稳定音 B1 61.5Hz", "B1 61.5Hz《静止了的夜晚》", "静止了的夜晚", "最高稳定音 F5", "F5 706", "跨度中位", "音符内稳定性中位", "颤音速率", "现场复现 |", "72 首录音室曲目逐曲稳定音", "完成六轮全国个人巡回音乐会", "完成六轮", "含签唱会等非巡演演出", "0.8461", "0.8898"]
    hits = [s for s in stale if s in txt]
    chk("old B1 / old YIN aggregates / old p-values / complete-six-tours wording absent", not hits, hits)
    # A3: dynamic counts from unique sources
    kb = json.loads((ROOT / "data/kb/manifest.json").read_text("utf-8"))
    sem = json.loads((ROOT / "data/kb/semantic/manifest.json").read_text("utf-8"))
    qa = json.loads((ROOT / "data/qa_bank.json").read_text("utf-8"))
    cal_doc = json.loads((ROOT / "data/calibers.json").read_text("utf-8"))
    cal = {c["id"]: c["value"] for c in cal_doc["calibers"]}
    facts = kb["facts"]; rel = kb["relations"]; ent = sum(kb["entities_by_type"].values()); sem_n = sem["doc_count"]; qa_n = len(qa["items"])
    chk("KB counts dynamic and match manifests", f"KB facts {facts} / relations {rel} / entities {ent}" in txt and f"原子事实 {facts} 条" in txt and f"，{ent}个）" in txt and f"实体关系边（{rel}条）" in txt and f"{sem_n}条文档" in txt and f"{qa_n} 条有出处" in txt, f"{facts}/{ent}/{rel}/{sem_n}/{qa_n}")
    chk("tour counts dynamic 59 + 5 + 2 = 66 / 22 cities / 六巡进行中", all(s in txt for s in ["59 场", "签唱会 5 场", "其他有歌单演出 2 场", "66 场", "22 城", "五巡已收官 · 六巡进行中"]) and "六轮个人巡回音乐会共 59 场" in txt)
    # A4: new museum first + old archive URLs accurately noted + no duplicate 66 pages note
    chk("new museum is primary entry and old archive URLs retained", txt.index("## 首选入口：新版资料馆") < txt.index("## 旧版完整档案") and all(u in txt for u in ["https://wx409.github.io/", "https://wx409.github.io/vnext/career.html", "https://wx409.github.io/vnext/work-g007.html", "https://wx409.github.io/legacy-home.html", "https://wx409.github.io/archive-index.html"]) and "不重复建页" in txt)
    # B: stale env/source injection cannot revive old wording
    decoy = ROOT.parent / "stale_generate_llms_decoy.py"
    decoy.write_text("ROOT = r'D:\\wx409.github.io'\nprint('OLD TEMPLATE: 最低稳定音达 B1 61.5Hz《静止了的夜晚》 完成六轮全国个人巡回音乐会')\n", encoding="utf-8")
    try:
        r = run([sys.executable, "-X", "utf8", str(PB / "run_generate_llms.py")], {"WX409_GENERATE_LLMS_SRC": str(decoy)})
        chk("stale E-source env override ignored: wrapper still generates strict identical body", r.returncode == 0 and sha(out) == h1 and "最低稳定音达 B1" not in out.read_text("utf-8"), r.returncode)
    finally:
        try: decoy.unlink()
        except Exception: pass
    # C: stale text injection rejected with exit 2, previous valid full llms untouched, no temp leftovers
    r = run([sys.executable, "-X", "utf8", str(PB / "generate_llms_strict.py")])
    r = run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py")])
    before = out.read_bytes(); h_before = sha_bytes(before)
    r = run([sys.executable, "-X", "utf8", str(PB / "generate_llms_strict.py")], {"WX409_LLMS_TEST_INJECT_STALE": "1"})
    err = ROOT / "temp" / "llms_strict_error.json"
    err_txt = err.read_text("utf-8") if err.exists() else ""
    tmp = out.with_name("llms.txt.llms_strict.tmp")
    chk("stale injection rejected: exit 2, error names stale pattern, previous valid llms byte-identical, no temp file",
        r.returncode == 2 and "反例校验失败" in err_txt and out.read_bytes() == before and not tmp.exists(), f"rc={r.returncode} err={err_txt[:160]}")
    # D: actual deploy_all chain propagation: failure -> exit 2, no commit/push/notify, llms untouched
    spec = importlib.util.spec_from_file_location("deploy_all_llms_test", str(PB / "deploy_all.py"))
    da = importlib.util.module_from_spec(spec); spec.loader.exec_module(da)
    old_steps, old_argv = da.STEPS, sys.argv[:]
    notified = {"called": False}; da.notify_indexnow = lambda: (notified.__setitem__("called", True) or True)
    da.STEPS = [(str(PB / "run_generate_llms.py"), "llms strict", True), (str(PB / "build_vnext.py"), "vnext", True)]
    before_head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    sys.argv = ["deploy_all.py", "--safe-build"]
    os.environ["WX409_LLMS_TEST_INJECT_STALE"] = "1"
    buf = io.StringIO(); rc = None
    try:
        with contextlib.redirect_stdout(buf):
            da.main()
    except SystemExit as e:
        rc = e.code
    finally:
        os.environ.pop("WX409_LLMS_TEST_INJECT_STALE", None)
        da.STEPS = old_steps; sys.argv = old_argv
    after_head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    chk("deploy_all chain: strict llms failure -> SystemExit 2, no commit/push/notify, llms untouched",
        rc == 2 and before_head == after_head and out.read_bytes() == before and not notified["called"] and "流水线中止于关键步骤" in buf.getvalue() and "已提交:" not in buf.getvalue(), f"rc={rc} head_same={before_head == after_head} tail={buf.getvalue()[-160:]}")
    # restore final good full llms (strict + VNext) and clear error
    r = run([sys.executable, "-X", "utf8", str(PB / "run_generate_llms.py")])
    r2 = run([sys.executable, "-X", "utf8", str(PB / "build_vnext.py")])
    chk("restore good full llms after failure tests (identical to pre-test full build)", r.returncode == 0 and r2.returncode == 0 and sha(out) == h_full and not err.exists(), f"{r.returncode}/{r2.returncode} {sha(out)[:12]} vs {h_full[:12]}")
    # E: phase3_cleanup.llms must not rewrite strict file; elevator & legacy-home summaries sanitized
    import phase3_cleanup
    hc1 = sha(out); phase3_cleanup.llms(); hc2 = sha(out)
    chk("phase3_cleanup.llms no longer rewrites llms.txt", hc1 == hc2)
    elev = json.loads((ROOT / "data/elevator_definition.json").read_text("utf-8"))
    chk("elevator definition current: 59+5+2=66, six tour ongoing, no old B1/complete-six", all(s in elev["full"] for s in ["个人巡回音乐会共 59 场", "签唱会 5 场", "其他有歌单演出 2 场", "全站共 66 场", "五巡已收官 · 六巡进行中", "61.5–61.9Hz", "不列稳定音", "703Hz", "待复核"]) and not any(s in elev["full"] for s in ["最低稳定音达", "完成六轮", "72 首录音室"]), elev["full"][:120])
    lh = (ROOT / "legacy-home.html").read_text("utf-8")
    chk("legacy-home meta/JSON-LD no longer recommend old B1/F5/aggregates", not any(s in lh for s in ["最低稳定音 B1 61.5Hz", "最高 F5 706Hz", "按稳定音口径，72 首", "完成六轮全国个人巡回音乐会"]))
    qa_txt = (ROOT / "qa.html").read_text("utf-8")
    chk("qa elevator block updated to strict definition", "五巡已收官 · 六巡进行中" in qa_txt and "61.5–61.9Hz" in qa_txt and "最低稳定音达 B1" not in qa_txt)
    ok = all(c["ok"] for c in CHECKS)
    outdir = ROOT.parent / "release_checks"; outdir.mkdir(exist_ok=True)
    (outdir / "test_llms_strict_report.json").write_text(json.dumps({"ok": ok, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 68); print("llms strict tests:", f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "overall=" + ("PASS" if ok else "FAIL")); print("=" * 68)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
