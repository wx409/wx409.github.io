#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions 用：抓取中文维基百科“王晰”词条快照。

在 GitHub runner 上运行，避免本机到 Wikipedia 的网络阻断；只保存
data/external/wiki_wangxi.json，不自动注入公开页面。来源文本按
CC BY-SA 4.0 署名，保存 revision 以便回溯。

本地调试：
    python -X utf8 project_b/fetch_wiki_github.py --input temp/wiki_mock.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://zh.wikipedia.org/w/api.php"
TITLE = "王晰"
OUT = Path(__file__).resolve().parent.parent / "data" / "external" / "wiki_wangxi.json"


def fetch_api() -> dict:
    params = {
        "action": "query",
        "prop": "extracts|revisions",
        "explaintext": "1",
        "rvprop": "ids|timestamp",
        "rvslots": "main",
        "redirects": "1",
        "titles": TITLE,
        "format": "json",
        "formatversion": "2",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "wx409-archive/1.0 (personal research)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def build_snapshot(data: dict) -> dict:
    pages = (data.get("query") or {}).get("pages") or []
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not pages:
        raise RuntimeError("Wikipedia API returned no pages")
    page = pages[0]
    if page.get("missing"):
        raise RuntimeError(f"Wikipedia page missing: {page.get('title')}")
    text = page.get("extract") or ""
    if not text.strip():
        raise RuntimeError("Wikipedia returned empty extract")
    rev = (page.get("revisions") or [{}])[0] if page.get("revisions") else {}
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "schema": "external_wiki_snapshot/v1",
        "source": "中文维基百科",
        "title": page.get("title") or TITLE,
        "pageid": page.get("pageid"),
        "source_url": "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(TITLE),
        "api_url": API,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "revision_id": rev.get("revid"),
        "revision_timestamp": rev.get("timestamp"),
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "sha256": sha,
        "text": text,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="本地调试：读取已保存的 API JSON")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    if args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    else:
        data = fetch_api()
    snap = build_snapshot(data)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    old_sha = ""
    old = None
    if out.exists():
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
            old_sha = old.get("sha256", "")
        except Exception:
            pass
    snap["changed"] = bool(old_sha and old_sha != snap["sha256"])
    # 文本没变就不改写文件，避免 Actions 每月因 fetched_at 产生空提交。
    if old_sha and old_sha == snap["sha256"]:
        print(f"wiki snapshot unchanged: {snap['title']} rev={snap['revision_id']} -> {out}")
        return 0
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wiki snapshot: {snap['title']} rev={snap['revision_id']} "
          f"chars={len(snap['text'])} changed={snap['changed']} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
