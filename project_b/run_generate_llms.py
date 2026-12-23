#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the authoritative llms.txt generator for THIS checkout only (sandbox-safe redirection).

The authoritative generator lives outside the repo at
E:\\wx\\论文素材_王晰作传\\基线口径\\generate_llms.py and hardcodes ROOT = D:\\wx409.github.io.
This thin runner reads that same source verbatim, redirects ONLY the hardcoded ROOT literal to the
current checkout root (the parent of project_b/), and executes it in-process. All counts still come
from the authoritative generator logic and this checkout's data/kb manifests — no hand-written numbers,
and the original auto-updating worktree is never written.

Override source path with WX409_GENERATE_LLMS_SRC if the authoritative file is relocated.
"""
from __future__ import annotations
import os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("WX409_GENERATE_LLMS_SRC", r"E:\wx\论文素材_王晰作传\基线口径\generate_llms.py"))


def main() -> int:
    if not SRC.exists():
        print(f"[FAIL] authoritative generate_llms.py not found: {SRC}", file=sys.stderr)
        return 2
    src = SRC.read_text(encoding="utf-8")
    pat = re.compile(r"^ROOT\s*=\s*r?['\"]D:\\wx409\.github\.io['\"]\s*$", re.M)
    matches = pat.findall(src)
    if len(matches) != 1:
        print(f"[FAIL] expected exactly one hardcoded ROOT assignment in authoritative generator, found {len(matches)}", file=sys.stderr)
        return 2
    redirected = pat.sub(lambda _m: "ROOT = " + repr(str(ROOT)), src, count=1)
    if "OUT = os.path.join(ROOT, 'llms.txt')" not in redirected:
        print("[FAIL] authoritative generator OUT pattern changed; refusing to run unverified redirection", file=sys.stderr)
        return 2
    # execute in this process; generator resolves project_b modules and writes only <ROOT>/llms.txt
    ns = {"__name__": "__main__", "__file__": str(SRC), "__package__": None}
    old_argv = sys.argv[:]
    try:
        sys.argv = [str(SRC)]
        exec(compile(redirected, str(SRC), "exec"), ns)
    finally:
        sys.argv = old_argv
    out = ROOT / "llms.txt"
    if not out.exists() or out.stat().st_size == 0:
        print("[FAIL] llms.txt was not generated", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
