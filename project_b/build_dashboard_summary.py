#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-3：从 dashboard_view.json 派生/检查 dashboard_summary.json。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dashboard_transform as dt

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "dashboard"


def main() -> int:
    check = "--check" in sys.argv
    out = D / "dashboard_summary.json"
    fresh = dt.build_summary(D, write=False)
    if check:
        if not out.exists():
            print("[FAIL] dashboard_summary.json 不存在")
            return 1
        cur = json.loads(out.read_text(encoding="utf-8"))
        ok = cur.get("source", {}).get("sha256") == fresh["source"]["sha256"] and cur.get("summary") == fresh["summary"]
        print(f"[{'OK' if ok else 'FAIL'}] dashboard_summary.json 与 dashboard_view.json 一致；summary {len(json.dumps(fresh['summary'], ensure_ascii=False))} bytes；source sha256 {fresh['source']['sha256'][:12]}")
        return 0 if ok else 1
    # --build（默认）
    dt.build_summary(D, write=True)
    size = out.stat().st_size
    print(f"[dashboard-summary] 已生成 {out.relative_to(ROOT)}（{size} bytes，源 dashboard_view.json {fresh['source']['sha256'][:12]}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
