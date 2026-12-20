#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-B 人工验收自动化辅助：键盘焦点 + 320/375/390 移动端触控/溢出检查。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8765"
TX = timezone(timedelta(hours=8))
PAGES = ["index.html", "live/setlists.html", "vocal.html", "search.html", "dashboard/index.html"]


def main() -> int:
    out = {"schema": "a11y_manual_check/v1", "generated_at": datetime.now(TX).strftime("%Y-%m-%d %H:%M:%S"), "pages": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for rel in PAGES:
            info = {"path": rel, "viewports": [], "keyboard": {}}
            for width in (320, 375, 390):
                ctx = browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
                page = ctx.new_page()
                page.goto(f"{BASE}/{rel}", wait_until="load", timeout=90000)
                page.wait_for_timeout(1200)
                vp = page.evaluate("""() => ({
                    innerWidth: window.innerWidth,
                    scrollWidth: document.documentElement.scrollWidth,
                    horizontalOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
                    touchTargetsLt24: Array.from(document.querySelectorAll('a,button,select,input,summary')).filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0 && (r.width < 24 || r.height < 24);
                    }).slice(0, 12).map(el => ({tag: el.tagName, text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 30), w: Math.round(el.getBoundingClientRect().width), h: Math.round(el.getBoundingClientRect().height)}))
                })""")
                info["viewports"].append({"width": width, **vp})
                ctx.close()
            # keyboard checks on 390 view
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.goto(f"{BASE}/{rel}", wait_until="load", timeout=90000)
            page.wait_for_timeout(1000)
            focused = []
            for _ in range(8):
                page.keyboard.press("Tab")
                focused.append(page.evaluate("""() => { const el=document.activeElement; if(!el) return null; const cs=getComputedStyle(el); return {tag:el.tagName,id:el.id||'',text:(el.innerText||el.getAttribute('aria-label')||'').trim().slice(0,35),outline:cs.outlineStyle+' '+cs.outlineWidth}; }"""))
            info["keyboard"] = {"tab_sequence": focused, "focus_visible_count": sum(1 for x in focused if x and x.get("outline") not in ("none 0px", "none 0px 0px"))}
            if rel == "search.html":
                # 用键盘激活懒加载 QA 按钮
                page.locator("#qaLazyBtn").focus()
                page.keyboard.press("Enter")
                page.wait_for_timeout(1800)
                info["keyboard"]["qa_keyboard_loaded"] = page.locator("#qaInline .qaw-panel").count() > 0
            if rel == "dashboard/index.html":
                info["keyboard"]["selects"] = page.evaluate("""() => Array.from(document.querySelectorAll('select')).map(s => ({id:s.id, ariaLabel:s.getAttribute('aria-label')||''}))""")
                info["keyboard"]["focusable_scroll_regions"] = page.evaluate("""() => document.querySelectorAll('.status-panel[tabindex="0"], #anomalyList[tabindex="0"], .rank-table[tabindex="0"], .event-ranking[tabindex="0"], .pdchg-box table[tabindex="0"]').length""")
            out["pages"].append(info)
            ctx.close()
        browser.close()
    path = ROOT / "data" / "perf_p3_keyboard_touch.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in out["pages"]:
        print(p["path"], "overflow", [v["horizontalOverflow"] for v in p["viewports"]], "focus", p["keyboard"].get("focus_visible_count"), p["keyboard"].get("qa_keyboard_loaded"), p["keyboard"].get("focusable_scroll_regions"))
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
