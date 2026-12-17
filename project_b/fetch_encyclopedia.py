#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部百科快照：百度百科移动页 + 维基百科 API。

纪律：
- 只做快照与变更检测，不自动覆盖本站数据；
- 百度百科桌面页有反爬挑战，使用 wapbaike 移动页；
- 网络不可达/被拦截时只记录状态，不伪造内容；
- 快照落在 E:\\wx\\外部百科快照，不写进公开仓库。
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

BAIDU_URL = "https://wapbaike.baidu.com/item/%E7%8E%8B%E6%99%B0/4338741"
WIKI_API = ("https://zh.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1"
            "&titles=%E7%8E%8B%E6%99%B0&format=json")
UA = "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"


def fetch(url: str, timeout: int = 30) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def html_to_text(raw: str) -> str:
    raw = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<style\b[^>]*>.*?</style>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def save_snapshot(outdir: Path, name: str, raw: bytes, text: str) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(raw).hexdigest()
    old = outdir / f"{name}_latest.sha256"
    prev = old.read_text(encoding="ascii").strip() if old.exists() else ""
    changed = bool(prev and prev != sha)
    (outdir / f"{name}_latest.html").write_bytes(raw)
    (outdir / f"{name}_latest.txt").write_text(text, encoding="utf-8")
    old.write_text(sha + "\n", encoding="ascii")
    return {"changed": changed, "sha256": sha, "prev_sha256": prev}


def fetch_baidu(outdir: Path) -> dict:
    try:
        status, raw = fetch(BAIDU_URL)
        text = html_to_text(raw.decode("utf-8", "replace"))
        info = save_snapshot(outdir, "baidu_wangxi", raw, text)
        title = re.findall(r"<title[^>]*>(.*?)</title>", raw.decode("utf-8", "replace"), re.S)
        return {"source": "baidu", "status": "ok", "http": status, "bytes": len(raw),
                "title": (title[0] if title else "").strip(), "wangxi_count": text.count("王晰"),
                **info}
    except Exception as e:
        return {"source": "baidu", "status": "error", "error": f"{type(e).__name__}: {e}"}


def fetch_wiki(outdir: Path) -> dict:
    try:
        status, raw = fetch(WIKI_API)
        data = json.loads(raw.decode("utf-8", "replace"))
        page = next(iter((data.get("query", {}).get("pages") or {}).values()), {})
        text = page.get("extract") or ""
        if not text:
            return {"source": "wiki", "status": "no_extract", "http": status, "bytes": len(raw)}
        info = save_snapshot(outdir, "wiki_wangxi", raw, text)
        return {"source": "wiki", "status": "ok", "http": status, "bytes": len(raw),
                "title": page.get("title"), "text_chars": len(text), **info}
    except Exception as e:
        return {"source": "wiki", "status": "network_blocked", "error": f"{type(e).__name__}: {e}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["baidu", "wiki", "both"], default="both")
    ap.add_argument("--outdir", default=r"E:\wx\外部百科快照")
    args = ap.parse_args()
    out = Path(args.outdir)
    res = []
    if args.source in ("baidu", "both"):
        res.append(fetch_baidu(out))
    if args.source in ("wiki", "both"):
        res.append(fetch_wiki(out))
    report = {"checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "results": res}
    out.mkdir(parents=True, exist_ok=True)
    (out / "status.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
