#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""snapshot_listeners_now.py —— 在「收听高峰时段」抓一次当前收听人数

为什么单独抓：
  官方日表是 22:4x–23:4x 一次，不能代表全天高峰。
  会话峰值时段（由 listener_hourly_probe 的全天采样确定）单抓一次，
  写到 data/listener_now.json，供大屏展示「高峰时段收听」。

用法：
  python -X utf8 project_b/snapshot_listeners_now.py
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
SNAP = DATA / "qq_index_live.json"
OUT = DATA / "listener_now.json"
URL = "https://y.qq.com/m/client/music_index/index.html"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def main() -> int:
    rows = []
    if SNAP.exists():
        rows = [r for r in json.loads(SNAP.read_text(encoding="utf-8")) if r.get("mid")]
    if not rows:
        print("快照为空，先跑官方快照")
        return 1

    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, viewport={"width": 390, "height": 844}, locale="zh-CN")
        page = ctx.new_page()
        for r in rows:
            try:
                page.goto(f"{URL}?mid={r['mid']}&type={r['mid']}", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(2500)
                txt = page.inner_text("body")
                m = re.search(r"([\d,]+)\s*人正在听", txt)
                n = int(m.group(1).replace(",", "")) if m else None
            except Exception:
                n = None
            if n is not None:
                out.append({"song": r.get("song"), "mid": r["mid"], "listeners": n})
        b.close()

    payload = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
               "window": "收听高峰采样", "rows": out,
               "total": sum(x["listeners"] for x in out)}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{payload['ts']} 采到 {len(out)} 首，合计 {payload['total']} 人正在听")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
