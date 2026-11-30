#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capture_qq_index_profile.py —— 用「持久化 profile + 灌入 cookie」抓 QQ 音乐指数响应体

与上一版的区别（这是关键）：
  1 用 launch_persistent_context（真实 profile 目录），cookie 灌进 profile 并落盘
  2 抓 **response body**，不猜接口：凡是 JSON 响应都存下来，逐个搜 index 字段
  3 页面加载后滚动 + 点击，触发懒加载

输出：
  temp/qq_profile/              （浏览器 profile，保留登录态）
  temp/qq_resp/<n>_<host>.json  （抓到的 JSON 响应）
  temp/qq_index_findings.json   （含 index 字段的响应摘要）
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(r"D:\wx409.github.io")
TEMP = ROOT / "temp"
PROFILE = TEMP / "qq_profile"
RESP = TEMP / "qq_resp"
CK_CANDIDATES = [Path(r"E:\wx\index_records\qqmusic.txt"),
                 Path(r"E:\wx\私有工具\qqmusic_cookie.txt")]
URLS = [
    "https://y.qq.com/m/client/music_index/index.html?ADTAG=cbshare&channelId=10036163",
    "https://y.qq.com/n/ryqq/toplist/4",
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0.0.0 Safari/537.36")


def load_cookie() -> str:
    for p in CK_CANDIDATES:
        if p.exists():
            t = p.read_text(encoding="utf-8", errors="ignore").strip()
            return re.sub(r"^(Cookie:|cookie:)\s*", "", t).replace("\n", "; ").strip("; ")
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
    PROFILE.mkdir(parents=True, exist_ok=True)
    RESP.mkdir(parents=True, exist_ok=True)

    found = []
    saved = 0
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE), headless=True, user_agent=UA,
            viewport={"width": 1440, "height": 900}, locale="zh-CN")
        if cookies:
            try:
                ctx.add_cookies(cookies)
                print(f"已灌入 {len(cookies)} 条 cookie（写入 profile）")
            except Exception as e:
                print("cookie 注入失败:", e)
        page = ctx.new_page()

        def on_resp(resp):
            nonlocal saved
            try:
                ct = (resp.headers or {}).get("content-type", "")
                url = resp.url
                if "json" not in ct and not any(k in url for k in ("fcg", "cgi-bin", "index")):
                    return
                body = resp.text()
                if not body or len(body) > 3_000_000:
                    return
                saved += 1
                host = re.sub(r"[^a-zA-Z0-9]+", "_", url.split("//")[-1].split("/")[0])[:40]
                fn = RESP / f"{saved:03d}_{host}.json"
                fn.write_text(body[:3_000_000], encoding="utf-8")
                if re.search(r'"(current_?index|index|indexValue|jumpIndex)"\s*:', body):
                    found.append({"url": url[:200], "file": fn.name, "len": len(body),
                                  "snippet": body[:400]})
            except Exception:
                pass

        page.on("response", on_resp)
        for u in URLS:
            print("打开:", u)
            try:
                page.goto(u, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print("  打开失败:", str(e)[:100])
                continue
            page.wait_for_timeout(8000)
            for _ in range(3):
                page.mouse.wheel(0, 1500)
                page.wait_for_timeout(2500)
            # 尝试点第一个歌曲条目，触发详情
            for sel in ("a[href*='/songDetail/']", ".songlist__item", "#songList a"):
                try:
                    el = page.query_selector(sel)
                    if el:
                        el.click()
                        page.wait_for_timeout(5000)
                        break
                except Exception:
                    continue
            page.wait_for_timeout(3000)

        print("最终 URL:", page.url[:120])
        try:
            title = page.title()
            print("页面标题:", title[:80])
            txt = page.inner_text("body")[:400]
            print("页面文本片段:", txt.replace("\n", " ")[:200])
        except Exception:
            pass
        ctx.close()

    (TEMP / "qq_index_findings.json").write_text(
        json.dumps({"responses_saved": saved, "with_index": found}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"保存 JSON 响应 {saved} 条；含 index 字段 {len(found)} 条")
    for f in found[:5]:
        print("  ", f["url"][:100])
        print("     ", f["snippet"][:200].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
