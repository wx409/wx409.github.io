#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P1 Lighthouse 实测（本地静态站，mobile 默认配置）。

依赖：temp/lighthouse_tool/node_modules/lighthouse + Playwright Chromium
输出：data/lighthouse_audit_20261220.json + docs/Lighthouse实测_20261220.md
用法：python -X utf8 project_b/lighthouse_audit.py
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8765"
TX = timezone(timedelta(hours=8))
LH_DIR = ROOT / "temp" / "lighthouse_tool"
CLI = LH_DIR / "node_modules" / "lighthouse" / "cli" / "index.js"
CHROME = Path(r"C:\Users\yezhe\AppData\Local\ms-playwright\chromium-1234\chrome-win64\chrome.exe")
NODE = Path(r"D:\node24\node-v24.24.0-win-x64\node.exe")
OUT_JSON = ROOT / "data" / "lighthouse_audit_20261220.json"
OUT_MD = ROOT / "docs" / "Lighthouse实测_20261220.md"
PAGES = [
    ("首页", "index.html"),
    ("大型歌单索引", "live/setlists.html"),
    ("声学研究", "vocal.html"),
    ("知识库/检索", "search.html"),
    ("数据图表大屏", "dashboard/index.html"),
]


def audit_metrics(d):
    a = d.get("audits") or {}
    def val(k):
        x = a.get(k) or {}
        return {"display": x.get("displayValue"), "numeric": x.get("numericValue")}
    cats = {k: (round((v.get("score") or 0) * 100, 1) if v.get("score") is not None else None)
            for k, v in (d.get("categories") or {}).items()}
    failed = []
    refs = (((d.get("categories") or {}).get("accessibility") or {}).get("auditRefs") or [])
    for ref in refs:
        x = a.get(ref.get("id")) or {}
        if x.get("score") is not None and x.get("score") < 1 and (ref.get("weight") or 0) > 0:
            failed.append({"id": ref.get("id"), "title": x.get("title"), "score": x.get("score"), "display": x.get("displayValue")})
    opp = []
    for ref in (((d.get("categories") or {}).get("performance") or {}).get("auditRefs") or []):
        x = a.get(ref.get("id")) or {}
        if x.get("score") is not None and 0 < x.get("score") < 0.9 and ref.get("weight"):
            opp.append({"id": ref.get("id"), "title": x.get("title"), "score": x.get("score"), "display": x.get("displayValue")})
    return {
        "scores": cats,
        "lcp": val("largest-contentful-paint"),
        "cls": val("cumulative-layout-shift"),
        "tbt": val("total-blocking-time"),
        "fcp": val("first-contentful-paint"),
        "speed_index": val("speed-index"),
        "tti": val("interactive"),
        "inp": val("interaction-to-next-paint"),
        "field_metrics": (d.get("loadingExperience") or {}).get("metrics"),
        "accessibility_failed": failed,
        "performance_opportunities": opp,
    }


def main() -> int:
    if not CLI.exists() or not CHROME.exists():
        print("[FAIL] Lighthouse CLI 或 Chromium 不存在")
        return 1
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    results = []
    env = dict(os.environ)
    env["CHROME_PATH"] = str(CHROME)
    for label, rel in PAGES:
        out_file = ROOT / "temp" / f"lh_{rel.replace('/', '_').replace('.', '_')}.json"
        url = f"{BASE}/{rel}"
        cmd = [
            str(NODE), str(CLI), url,
            "--output=json", f"--output-path={out_file}",
            "--only-categories=performance,accessibility",
            "--quiet", "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
        ]
        r = subprocess.run(cmd, cwd=LH_DIR, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        if r.returncode != 0 or not out_file.exists():
            print("[FAIL]", label, rel, r.returncode, (r.stderr or r.stdout or "")[-300:])
            results.append({"label": label, "path": rel, "error": (r.stderr or r.stdout or "")[-500:]})
            continue
        d = json.loads(out_file.read_text(encoding="utf-8"))
        m = audit_metrics(d)
        m.update({"label": label, "path": rel, "lighthouse_version": d.get("lighthouseVersion")})
        results.append(m)
        print(label, rel, "perf", m["scores"].get("performance"), "a11y", m["scores"].get("accessibility"),
              "LCP", m["lcp"].get("display"), "CLS", m["cls"].get("display"), "TBT", m["tbt"].get("display"))
    payload = {
        "schema": "lighthouse_audit/v1",
        "generated_at": datetime.now(TX).strftime("%Y-%m-%d %H:%M:%S"),
        "lighthouse_version": "13.9.1",
        "method": "Lighthouse 13.9.1 + Playwright Chromium；本地静态站；mobile 默认配置（Moto G Power 视口/移动网络模拟）；仅跑 performance/accessibility 两类；LCP/CLS/TBT 为 lab，INP 需 CrUX 字段数据。",
        "base": BASE,
        "pages": results,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [
        "# Lighthouse 实测（2026-12-20）",
        "",
        f"- 方法：{payload['method']}",
        f"- 版本：Lighthouse {payload['lighthouse_version']}",
        f"- 生成时间：{payload['generated_at']}",
        "",
        "| 页面 | URL | Performance | Accessibility | LCP | CLS | TBT | FCP | Speed Index | INP |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        if r.get("error"):
            lines.append(f"| {r['label']} | /{r['path']} | FAIL | — | — | — | — | — | — | — |")
            continue
        lines.append(f"| {r['label']} | /{r['path']} | {r['scores'].get('performance')} | {r['scores'].get('accessibility')} | {r['lcp'].get('display') or '—'} | {r['cls'].get('display') or '—'} | {r['tbt'].get('display') or '—'} | {r['fcp'].get('display') or '—'} | {r['speed_index'].get('display') or '—'} | {r['inp'].get('display') or '无 CrUX 字段数据'} |")
    lines += ["", "## 说明", "",
              "- Lighthouse 本地 mobile 配置的 lab 观测值；不等于真实用户 CrUX 第 75 百分位。",
              "- INP 在当前小流量站点无 CrUX 字段样本，Lighthouse 不给出数值；不伪造 INP。",
              "- Accessibility 为 Lighthouse 自动审计得分；另见 `docs/性能与无障碍实测_20261220.md` 的 axe-core WCAG 2.0/2.1/2.2 A+AA 明细。",
              "", "## Accessibility 未通过项", ""]
    for r in results:
        if r.get("error"):
            continue
        fails = r.get("accessibility_failed") or []
        lines.append(f"### {r['label']}（/{r['path']}）")
        if not fails:
            lines.append("- 无")
        else:
            for f in fails:
                lines.append(f"- **{f.get('id')}**：{f.get('title')}（score {f.get('score')}）")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON, OUT_MD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
