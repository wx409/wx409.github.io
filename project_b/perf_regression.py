#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3 性能前后对比：同环境 Lighthouse，多轮取中位数。

用法：
  python -X utf8 project_b/perf_regression.py --label before --runs 3 --out data/perf_p3_before.json
  python -X utf8 project_b/perf_regression.py --label after  --runs 3 --out data/perf_p3_after.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "project_b"))
from lighthouse_audit import audit_metrics, CLI, CHROME, NODE, LH_DIR, BASE, PAGES  # noqa: E402

TZ = timezone(timedelta(hours=8))


def median(vals):
    vals = [v for v in vals if v is not None]
    return round(statistics.median(vals), 4) if vals else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--only", default="", help="comma-separated path filters")
    args = ap.parse_args()
    out_path = ROOT / args.out
    raw_dir = ROOT / "temp" / f"p3_perf_{args.label}"
    raw_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["CHROME_PATH"] = str(CHROME)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    pages = [(l, r) for l, r in PAGES if not only or r in only]
    results = []
    for label, rel in pages:
        runs = []
        url = f"{args.base}/{rel}"
        for i in range(1, args.runs + 1):
            raw = raw_dir / f"{rel.replace('/', '_').replace('.', '_')}_r{i}.json"
            cmd = [
                str(NODE), str(CLI), url,
                "--output=json", f"--output-path={raw}",
                "--only-categories=performance,accessibility",
                "--quiet", "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
            ]
            r = subprocess.run(cmd, cwd=LH_DIR, env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            if r.returncode != 0 or not raw.exists():
                print("[FAIL]", label, rel, i, r.returncode, (r.stderr or r.stdout or "")[-200:])
                continue
            d = json.loads(raw.read_text(encoding="utf-8"))
            m = audit_metrics(d)
            runs.append({
                "run": i,
                "performance": m["scores"].get("performance"),
                "accessibility": m["scores"].get("accessibility"),
                "lcp_ms": m["lcp"].get("numeric"),
                "cls": m["cls"].get("numeric"),
                "tbt_ms": m["tbt"].get("numeric"),
                "fcp_ms": m["fcp"].get("numeric"),
                "speed_index": m["speed_index"].get("numeric"),
                "inp": m["inp"].get("numeric"),
            })
            print(label, rel, f"run {i}/{args.runs}", "perf", runs[-1]["performance"], "LCP", runs[-1]["lcp_ms"], "TBT", runs[-1]["tbt_ms"])
        summary = {"label": label, "path": rel, "runs": runs}
        if runs:
            for k in ("performance", "accessibility", "lcp_ms", "cls", "tbt_ms", "fcp_ms", "speed_index"):
                summary[f"{k}_median"] = median([x.get(k) for x in runs])
        else:
            summary["error"] = "no successful runs"
        results.append(summary)
    payload = {
        "schema": "perf_regression/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "label": args.label,
        "runs_per_page": args.runs,
        "method": "Lighthouse 13.9.1 + Playwright Chromium；本地静态站；mobile 默认配置；每页多轮取中位数；INP 无 CrUX 字段数据。",
        "base": args.base,
        "raw_dir": f"temp/p3_perf_{args.label}",
        "pages": results,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
