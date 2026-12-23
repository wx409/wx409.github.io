#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sandbox rebuild chain for the VNext phase-3 integration (never runs deploy_all / commit / push).

Runs the page generators that can overwrite root pages or stories, in a safe order, then VNext's final
generator and its public/nav/JSON-LD audits. Refuses to run inside the original auto-updating worktree
(D:\\wx409.github.io); use a clean clone/worktree.
"""
from __future__ import annotations
import subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if ROOT == Path(r"D:\wx409.github.io").resolve():
    raise SystemExit("Refusing to run sandbox rebuild in the original auto-updating worktree; use a clean clone/worktree.")

STEPS = [
    ("build_compact.py", []),
    ("build_home.py", ["--dynamic-only"]),
    ("inject_vocal_summary.py", []),
    ("inject_index_facts.py", []),
    ("inject_essay_quotes.py", []),
    ("elevator_definition.py", []),
    ("build_show_story.py", []),
    ("build_nav.py", []),
    ("inject_feed_link.py", []),
    ("inject_analytics.py", []),
    ("inject_a11y.py", []),
    ("build_fact_cards.py", []),
    ("inject_fact_cards.py", []),
    ("inject_breadcrumbs.py", []),
    ("inject_claim_constraints.py", []),
    ("fix_meta_geo.py", []),
    ("geo_keywords.py", []),
    ("fix_meta_lengths.py", []),
    ("phase3_cleanup.py", []),
    ("quarantine_legacy_acoustic_pages.py", []),
    ("build_vnext.py", []),
    ("audit_vnext_public.py", []),
    ("audit_nav.py", []),
    ("audit_jsonld.py", []),
]


def main() -> int:
    log_path = ROOT / "temp" / "vnext_sandbox_rebuild.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# sandbox rebuild {time.strftime('%Y-%m-%d %H:%M:%S')} in {ROOT}"]
    bad = []
    for script, extra in STEPS:
        p = ROOT / "project_b" / script
        if not p.exists():
            print(f"[SKIP missing] {script}"); lines.append(f"[SKIP missing] {script}"); continue
        t0 = time.time()
        r = subprocess.run([sys.executable, "-X", "utf8", str(p), *extra], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        dur = time.time() - t0
        tail = (r.stdout or "").strip().splitlines()[-3:] + ([(r.stderr or "").strip()[:300]] if (r.stderr or "").strip() else [])
        print(f"[{'OK' if r.returncode == 0 else 'FAIL'}] {script} ({dur:.1f}s) rc={r.returncode} :: " + " | ".join(x[:180] for x in tail))
        lines += [f"[{'OK' if r.returncode == 0 else 'FAIL'}] {script} rc={r.returncode} ({dur:.1f}s)", (r.stdout or "")[-3000:], (r.stderr or "")[-2000:]]
        if r.returncode != 0:
            bad.append((script, r.returncode))
            if script in ("build_compact.py", "build_vnext.py", "audit_vnext_public.py", "build_nav.py"):
                break
    # verify root remains VNext after the whole chain
    idx = (ROOT / "index.html").read_text("utf-8", errors="ignore")
    ok_root = "VNEXT-ROOT-ENTRY:START" in idx and "低处的微光｜王晰人物资料馆" in idx
    print("root entry still VNext:", ok_root)
    lines.append(f"root entry still VNext: {ok_root}")
    log_path.write_text("\n".join(lines), encoding="utf-8")
    if bad or not ok_root:
        print("sandbox rebuild FAILED:", bad)
        return 1
    print("sandbox rebuild PASS: all steps OK, root entry is VNext, audits passed (or reported above).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
