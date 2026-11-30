#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capture_qq_index_api.py —— 用 Playwright 抓 QQ 音乐「音乐指数」页的真实接口

做法：
  1 读本地登录 cookie（E:\\wx\\index_records\\qqmusic.txt，兼容 私有工具\\qqmusic_cookie.txt）
  2 用 Chromium（移动端 UA）打开指数页，监听所有请求
  3 把 URL 里含 fcg / musicu / index 的请求记录下来（含 POST body）
  4 抓完后逐个回放（带 cookie），看哪个返回里含 "index" 数值
输出：temp/qq_index_capture.json（请求清单 + 回放结果）
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(r"D:\wx409.github.io")
TEMP = ROOT / "temp"
CK_CANDIDATES = [Path(r"E:\wx\index_records\qqmusic.txt"),
                 Path(r"E:\wx\私有工具\qqmusic_cookie.txt")]
PAGE = "https://y.qq.com/m/client/music_index/index.html?ADTAG=cbshare&channelId=10036163"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def load_cookie() -> str:
    for p in CK_CANDIDATES:
        if p.exists():
            t = p.read_text(encoding="utf-8", errors="ignore").strip()
            t = re.sub(r"^(Cookie:|cookie:)\s*", "", t).replace("\n", "; ")
            return t.strip("; ")
    return ""


def main():
    ck = load_cookie()
    print("cookie 长度:", len(ck))
    cookies = []
    for kv in ck.split(";"):
        if "=" in kv:
            k, v = kv.split("=", 1)
            cookies.append({"name": k.strip(), "value": v.strip(),
                            "domain": ".qq.com", "path": "/"})
    reqs = []

    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, viewport={"width": 390, "height": 844})
        if cookies:
            try:
                ctx.add_cookies(cookies)
            except Exception as e:
                print("cookie 注入失败:", e)

        def on_req(req):
            u = req.url
            if any(k in u for k in ("fcg", "musicu", "index", "music_index")):
                reqs.append({"url": u, "method": req.method,
                             "post": (req.post_data or "")[:2000],
                             "headers": {k: v for k, v in req.headers.items()
                                         if k.lower() in ("referer", "cookie", "origin")}})

        page = ctx.new_page()
        page.on("request", on_req)
        page.goto(PAGE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(12000)
        # 尝试滚一下触发加载
        page.mouse.wheel(0, 1200)
        page.wait_for_timeout(5000)
        b.close()

    seen, uniq = set(), []
    for r in reqs:
        key = r["url"].split("?")[0] + "|" + r["method"]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    print(f"捕获请求 {len(reqs)} 条，去重后 {len(uniq)} 条")
    for r in uniq[:20]:
        print("  ", r["method"], r["url"][:120])
        if r["post"]:
            print("      body:", r["post"][:160])

    TEMP.mkdir(parents=True, exist_ok=True)
    (TEMP / "qq_index_capture.json").write_text(
        json.dumps({"page": PAGE, "requests": uniq}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("写出 temp/qq_index_capture.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
