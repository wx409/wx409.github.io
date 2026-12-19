#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P1 性能与无障碍实测（Playwright Chromium + axe-core，可重复）。

测试 5 类页面：首页、大型歌单索引、声学研究、知识库/检索、数据图表大屏。
指标：LCP / CLS / TBT（lab）、INP 交互代理（单次点击 Event Timing，非 CrUX 字段）、axe WCAG 2 AA 违规。
输出：data/perf_audit_20261220.json + docs/性能与无障碍实测_20261220.md
说明：无 CrUX 字段样本，INP 用 lab 交互代理，报告中明确标注，不冒充 Lighthouse 分数。
用法：python -X utf8 project_b/perf_audit.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8765"
TX = timezone(timedelta(hours=8))
AXE = ROOT / "temp" / "axe_tool" / "node_modules" / "axe-core" / "axe.min.js"
OUT_JSON = ROOT / "data" / "perf_audit_20261220.json"
OUT_MD = ROOT / "docs" / "性能与无障碍实测_20261220.md"
PAGES = [
    ("首页", "index.html"),
    ("大型歌单索引", "live/setlists.html"),
    ("声学研究", "vocal.html"),
    ("知识库/检索", "search.html"),
    ("数据图表大屏", "dashboard/index.html"),
]
INIT = """
window.__perfAudit={lcp:null,cls:0,longtasks:0,tbt:0};
try{new PerformanceObserver(function(l){for(const e of l.getEntries()){window.__perfAudit.lcp=e.startTime;}}).observe({type:'largest-contentful-paint',buffered:true});}catch(e){}
try{new PerformanceObserver(function(l){for(const e of l.getEntries()){if(!e.hadRecentInput)window.__perfAudit.cls+=e.value;}}).observe({type:'layout-shift',buffered:true});}catch(e){}
try{new PerformanceObserver(function(l){for(const e of l.getEntries()){window.__perfAudit.longtasks++;window.__perfAudit.tbt+=Math.max(0,e.duration-50);}}).observe({type:'longtask',buffered:true});}catch(e){}
"""


def main() -> int:
    if not AXE.exists():
        print("[FAIL] 缺少 axe.min.js（temp/axe_tool/node_modules/axe-core/axe.min.js）")
        return 1
    axe_js = AXE.read_text(encoding="utf-8", errors="ignore")
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for label, rel in PAGES:
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.add_init_script(INIT)
            url = f"{BASE}/{rel}"
            status = None
            error = ""
            try:
                resp = page.goto(url, wait_until="load", timeout=90000)
                status = resp.status if resp else None
                page.wait_for_timeout(3000)
                # 单次点击交互延迟代理（Event Timing）
                try:
                    page.mouse.click(195, 420)
                    page.wait_for_timeout(700)
                except Exception:
                    pass
                perf = page.evaluate("""() => {
                    const n = performance.getEntriesByType('navigation')[0] || {};
                    const fcp = performance.getEntriesByName('first-contentful-paint')[0];
                    const ev = performance.getEntriesByType('event').filter(e => e.duration > 0);
                    const evmax = ev.length ? Math.max(...ev.map(e => e.duration)) : null;
                    const a = window.__perfAudit || {};
                    const res = performance.getEntriesByType('resource');
                    return {
                        lcp_ms: a.lcp == null ? null : Math.round(a.lcp),
                        cls: a.cls == null ? null : Number(a.cls.toFixed(4)),
                        tbt_ms: a.tbt == null ? null : Math.round(a.tbt),
                        longtask_count: a.longtasks || 0,
                        fcp_ms: fcp ? Math.round(fcp.startTime) : null,
                        dcl_ms: n.domContentLoadedEventEnd ? Math.round(n.domContentLoadedEventEnd) : null,
                        load_ms: n.loadEventEnd ? Math.round(n.loadEventEnd) : null,
                        inp_proxy_ms: evmax == null ? null : Math.round(evmax),
                        event_count: ev.length,
                        resources: res.length,
                        transfer_kb: n.transferSize ? Math.round(n.transferSize / 1024) : null,
                    };
                }""")
            except Exception as e:
                perf = {}
                error = str(e)[:180]
            # axe 无障碍
            axe = {"violations": [], "count": None, "serious_critical": None}
            try:
                page.evaluate(axe_js)
                res = page.evaluate("""async () => {
                    const r = await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
                    return r.violations.map(v => ({id:v.id, impact:v.impact, help:v.help, nodes:v.nodes.length, tags:v.tags}));
                }""")
                axe = {
                    "count": len(res),
                    "serious_critical": sum(1 for v in res if v.get("impact") in ("serious", "critical")),
                    "violations": res,
                }
            except Exception as e:
                axe["error"] = str(e)[:180]
            results.append({"label": label, "path": rel, "status": status, "error": error, "perf": perf, "axe": axe})
            print(label, rel, "status", status, "LCP", perf.get("lcp_ms"), "CLS", perf.get("cls"), "axe", axe.get("count"), "serious", axe.get("serious_critical"))
            ctx.close()
        browser.close()
    payload = {
        "schema": "perf_audit/v1",
        "generated_at": datetime.now(TX).strftime("%Y-%m-%d %H:%M:%S"),
        "method": "Playwright Chromium 手机视口 390x844 / dpr2；本地静态 HTTP 服务；axe-core WCAG 2.0/2.1/2.2 A+AA；未使用 Lighthouse 综合分；INP 为单次点击 Event Timing 交互代理，非 CrUX 字段数据。",
        "base": BASE,
        "pages": results,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [
        "# 性能与无障碍实测（2026-12-20）",
        "",
        f"- 方法：{payload['method']}",
        f"- 生成时间：{payload['generated_at']}",
        "",
        "| 页面 | URL | HTTP | LCP(ms) | CLS | TBT(ms) | FCP(ms) | load(ms) | INP 交互代理(ms) | axe 违规 | 严重/严重+ |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        x = r["perf"]
        a = r["axe"]
        lines.append(f"| {r['label']} | /{r['path']} | {r['status']} | {x.get('lcp_ms') if x.get('lcp_ms') is not None else '—'} | {x.get('cls') if x.get('cls') is not None else '—'} | {x.get('tbt_ms') if x.get('tbt_ms') is not None else '—'} | {x.get('fcp_ms') if x.get('fcp_ms') is not None else '—'} | {x.get('load_ms') if x.get('load_ms') is not None else '—'} | {x.get('inp_proxy_ms') if x.get('inp_proxy_ms') is not None else '无（需 CrUX/真实交互）'} | {a.get('count')} | {a.get('serious_critical')} |")
    lines += ["", "## 说明", "", "- LCP/CLS/TBT/FCP/load 为本地静态站、移动视口的 lab 观测值；不等于真实用户 CrUX 第 75 百分位。", "- INP 用单次点击的 Event Timing duration 作 lab 代理；正式 INP 需要 CrUX 字段数据或真实用户交互采样。", "- axe-core 检查 WCAG 2.0/2.1/2.2 A+AA 自动可判定项；结果为自动检查违规数，不代表完整人工无障碍验收。", "", "## axe 违规明细", ""]
    for r in results:
        vs = (r["axe"].get("violations") or [])
        lines.append(f"### {r['label']}（/{r['path']}）")
        if not vs:
            lines.append("- 无自动检测违规" + (f"（axe error: {r['axe'].get('error')}）" if r["axe"].get("error") else ""))
        else:
            for v in vs:
                lines.append(f"- **{v.get('id')}** [{v.get('impact')}] {v.get('help')}（{v.get('nodes')} 个节点）")
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON, OUT_MD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
