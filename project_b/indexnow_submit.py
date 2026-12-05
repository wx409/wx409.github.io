#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IndexNow 批量提交（Bing / Yandex / Seznam / Naver）。

与 deploy_all.py 里逐条 GET 的老实现相比，本脚本走官方推荐的 **POST 批量接口**：
    POST https://api.indexnow.org/indexnow
    {"host": "...", "key": "...", "keyLocation": "https://.../<key>.txt", "urlList": [...]}

默认只提交 **本次 git 变更页 + 枢纽页**，不提交 sitemap 全量。
`--all` 只在首次接入或站点结构大修时使用；每日全量重提会稀释 Bing 抓取预算。

用法（工作目录 = D:\\wx409.github.io）：
    python -X utf8 project_b\\indexnow_submit.py --dry-run   # 只看会提交哪些
    python -X utf8 project_b\\indexnow_submit.py             # 真提交（变更页+枢纽）
    python -X utf8 project_b\\indexnow_submit.py --all       # 全量（慎用）
    python -X utf8 project_b\\indexnow_submit.py --only tavern/ep
    python -X utf8 project_b\\indexnow_submit.py --file urls.txt

退出码：0 = 全部 URL 被接收；1 = 有 URL 未提交（网络/HTTP 异常）。
注意：IndexNow **只覆盖 Bing/Yandex/Seznam/Naver，不覆盖 Google**。
Google 没有公开的 sitemap 提交接口（2023 年已下线 ping 端点），只能走 Search Console。
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
SITEMAP = ROOT / "sitemap.xml"
KEY_FILE = ROOT / "e3f1a2b4c5d6e7f8a9b0c1d2e3f4a5b6.txt"
HOST = "wx409.github.io"
SITE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_PER_REQUEST = 10000  # 协议上限
MAX_PER_RUN = 40         # 每次最多提交：把预算留给真正更新的页
STATE = ROOT / "temp" / "indexnow_state.json"   # url -> 内容 sha1（已提交状态）


def sitemap_urls() -> list[str]:
    xml = SITEMAP.read_text(encoding="utf-8")
    urls = [u.strip() for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)]
    return sorted(dict.fromkeys(urls))


def changed_urls() -> list[str]:
    """只取最近一次提交改过的页面 + 枢纽页；默认不碰 sitemap 全量。"""
    hubs = {"https://wx409.github.io/", "https://wx409.github.io/index.html",
            "https://wx409.github.io/feed.xml"}
    try:
        r = subprocess.run(["git", "diff", "--name-only", "HEAD~1", "HEAD"],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        files = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
        r2 = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8")
        for line in (r2.stdout or "").splitlines():
            if len(line) > 3:
                files.append(line[3:].strip())
        for f in files:
            if not f.endswith(".html") or f.startswith(("project_b/", "docs/", "tools/", "temp/")):
                continue
            if f == "index.html":
                hubs.add("https://wx409.github.io/")
            elif f == "dashboard/index.html":
                hubs.add("https://wx409.github.io/dashboard/")
            else:
                hubs.add("https://wx409.github.io/" + f.replace("index.html", ""))
    except Exception:
        pass
    return sorted(hubs)


def _url_to_file(u: str) -> Path | None:
    """把站点 URL 映射到本地文件，用于内容哈希。"""
    from urllib.parse import unquote
    path = unquote(u.split(HOST, 1)[-1]).split("?")[0].split("#")[0]
    if path in ("", "/"):
        path = "/index.html"
    f = ROOT / path.lstrip("/")
    if f.is_dir():
        f = f / "index.html"
    return f if f.exists() else None


def _file_hash(f: Path) -> str:
    import hashlib
    return hashlib.sha256(f.read_bytes()).hexdigest()[:16]


def filter_unsubmitted(urls: list[str]) -> tuple[list[str], int]:
    """只保留内容自上次提交后发生变化的 URL；返回 (待提交, 跳过数)。"""
    try:
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except Exception:
        state = {}
    keep, skipped = [], 0
    for u in urls:
        f = _url_to_file(u)
        if not f:
            keep.append(u)   # 本地找不到（如 feed.xml）就照旧提交
            continue
        h = _file_hash(f)
        if state.get(u) == h:
            skipped += 1
            continue
        keep.append(u)
    return keep, skipped


def save_state(urls: list[str]) -> None:
    try:
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except Exception:
        state = {}
    for u in urls:
        f = _url_to_file(u)
        if f:
            state[u] = _file_hash(f)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _enc(u: str) -> str:
    """把含中文的 URL 转成 ASCII 安全的百分号编码（保留协议与分隔符）。"""
    from urllib.parse import quote
    return quote(u, safe=":/?#[]@!$&'()*+,;=%")


def post_batch(urls: list[str], key: str, key_location: str, retries: int = 3) -> tuple[bool, str]:
    body = json.dumps({
        "host": HOST,
        "key": key,
        "keyLocation": key_location,
        "urlList": [_enc(u) for u in urls],
    }).encode("utf-8")
    last = ""
    for attempt in range(retries):
        req = urllib.request.Request(
            ENDPOINT, data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                code = resp.status
                if code in (200, 202):
                    return True, f"HTTP {code}"
                last = f"HTTP {code}"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            last = f"HTTP {e.code} {detail}"
            if e.code in (400, 403, 422):  # 参数/密钥问题，重试无意义
                return False, last
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 + attempt * 3 + random.random() * 2)
    return False, last


def main() -> int:
    ap = argparse.ArgumentParser(description="IndexNow 批量提交（默认变更页 + 枢纽页）")
    ap.add_argument("--dry-run", action="store_true", help="只打印目标，不提交")
    ap.add_argument("--all", action="store_true", help="提交 sitemap 全量（慎用）")
    ap.add_argument("--only", default="", help="只提交 URL 含该子串的条目，如 tavern/ep")
    ap.add_argument("--file", default="", help="改用指定 URL 清单（每行一个）")
    args = ap.parse_args()

    if args.file:
        urls = [ln.strip() for ln in Path(args.file).read_text(encoding="utf-8").splitlines() if ln.strip()]
        source = args.file
    elif args.all:
        urls = sitemap_urls()
        source = "sitemap.xml（--all）"
    else:
        urls = changed_urls()
        source = "本次变更页 + 枢纽页"
    if args.only:
        urls = [u for u in urls if args.only in u]
    if not urls:
        print("没有可提交的 URL")
        return 1

    if not KEY_FILE.exists():
        print(f"[IndexNow] key 文件缺失：{KEY_FILE.name}")
        return 1
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    key_location = f"{SITE}/{KEY_FILE.name}"

    print(f"[IndexNow] 目标 {len(urls)} 条（来源：{source}"
          f"{'，过滤 ' + args.only if args.only else ''}）")
    if not args.all and not args.file:
        urls, skipped = filter_unsubmitted(urls)
        print(f"[IndexNow] 去重：跳过未变化 {skipped} 条，剩 {len(urls)} 条")
        if len(urls) > MAX_PER_RUN:
            print(f"[IndexNow] 限量：本次只提交前 {MAX_PER_RUN} 条（其余留待下次）")
            urls = urls[:MAX_PER_RUN]
    if args.dry_run:
        for u in urls[:10]:
            print("   ", u)
        if len(urls) > 10:
            print(f"    … 其余 {len(urls) - 10} 条")
        print("[IndexNow] dry-run，未提交")
        return 0

    failed: list[str] = []
    for i in range(0, len(urls), MAX_PER_REQUEST):
        chunk = urls[i:i + MAX_PER_REQUEST]
        ok, msg = post_batch(chunk, key, key_location)
        print(f"[IndexNow] 批次 {i // MAX_PER_REQUEST + 1}：{len(chunk)} 条 -> {'已接收' if ok else '失败'}（{msg}）")
        if not ok:
            failed.extend(chunk)

    ok_urls = [u for u in urls if u not in failed]
    if ok_urls:
        save_state(ok_urls)
    print(f"[IndexNow] 完成：成功 {len(ok_urls)}/{len(urls)}（已记录内容哈希，下次未变不再重提）")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
