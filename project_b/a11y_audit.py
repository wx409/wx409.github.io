#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-B 无障碍台账采集：axe-core 详情（selector/html/failureSummary）+ 页面截图。

用法：
  python -X utf8 project_b/a11y_audit.py --tag before
  python -X utf8 project_b/a11y_audit.py --tag after
输出：data/perf_p3_a11y_<tag>.json，截图 temp/p3_a11y_<tag>/
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8765"
TX = timezone(timedelta(hours=8))
AXE = ROOT / "temp" / "axe_tool" / "node_modules" / "axe-core" / "axe.min.js"
PAGES = [
    ("index", "index.html"),
    ("setlists", "live/setlists.html"),
    ("vocal", "vocal.html"),
    ("search", "search.html"),
    ("dashboard", "dashboard/index.html"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    args = ap.parse_args()
    if not AXE.exists():
        print("[FAIL] 缺少 axe.min.js")
        return 1
    axe_js = AXE.read_text(encoding="utf-8", errors="ignore")
    shot_dir = ROOT / "temp" / f"p3_a11y_{args.tag}"
    shot_dir.mkdir(parents=True, exist_ok=True)
    out_json = ROOT / "data" / f"perf_p3_a11y_{args.tag}.json"
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for label, rel in PAGES:
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.goto(f"{BASE}/{rel}", wait_until="load", timeout=90000)
            page.wait_for_timeout(2000)
            shot = shot_dir / f"{label}.png"
            page.screenshot(path=str(shot), full_page=True)
            page.evaluate(axe_js)
            res = page.evaluate("""async () => {
                const r = await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
                return r.violations.map(v => ({
                  id:v.id, impact:v.impact, help:v.help, description:v.description, helpUrl:v.helpUrl,
                  tags:v.tags,
                  nodes:v.nodes.map(n => ({
                    target:n.target, html:n.html, impact:n.impact,
                    failureSummary:n.failureSummary,
                    any:(n.any||[]).map(x=>({id:x.id,message:x.message,data:x.data})),
                    all:(n.all||[]).map(x=>({id:x.id,message:x.message,data:x.data}))
                  }))
                }));
            }""")
            vs = [{"id": v["id"], "impact": v["impact"], "help": v["help"], "helpUrl": v.get("helpUrl"), "node_count": len(v.get("nodes") or []), "nodes": v.get("nodes") or []} for v in res]
            summary = {
                "page": label, "path": rel, "url": f"{BASE}/{rel}", "screenshot": str(shot.relative_to(ROOT)).replace("\\", "/"),
                "violation_count": len(vs),
                "critical": sum(1 for v in vs if v.get("impact") == "critical"),
                "serious": sum(1 for v in vs if v.get("impact") == "serious"),
                "total_nodes": sum(v["node_count"] for v in vs),
                "violations": vs,
            }
            results.append(summary)
            print(label, rel, "violations", summary["violation_count"], "nodes", summary["total_nodes"], "critical", summary["critical"], "serious", summary["serious"])
            ctx.close()
        browser.close()
    payload = {
        "schema": "a11y_audit/v1",
        "tag": args.tag,
        "generated_at": datetime.now(TX).strftime("%Y-%m-%d %H:%M:%S"),
        "method": "Playwright Chromium 390x844 mobile；axe-core WCAG 2.0/2.1/2.2 A+AA；记录 target/html/failureSummary 与全页截图",
        "pages": results,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
