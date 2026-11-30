#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fill_meta_h1.py —— 批量补齐 description（≥80 字）与 <h1>

适用范围：仓库根目录 *.html + stories/*.html（跳过 share-* 跳转桩、404、noindex 页）
规则：
  · description 缺失或 < 80 字 → 用 h1/首段/正文前几句拼一条 80–155 字
  · 没有 <h1> → 在正文第一个容器内插入（优先 <div class="wrap"> / <main> / <article>，否则紧跟 <body>）
幂等：已有合格的不动。写回前打印改动统计。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
SKIP_NAMES = {"404.html", "live_template.html", "index.html.bak"}


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def main() -> int:
    pages = list(ROOT.glob("*.html")) + list(ROOT.glob("stories/*.html"))
    pages = [p for p in pages if p.name not in SKIP_NAMES and not p.name.startswith("share-")]
    desc_fixed = h1_fixed = 0
    for p in pages:
        h = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r'name="robots"[^>]*noindex', h, re.I):
            continue
        orig = h
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        title = clean(t.group(1)) if t else p.stem
        h1m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S | re.I)
        h1_text = clean(h1m.group(1)) if h1m else ""

        # ---- h1 ----
        if not h1_text:
            head_text = title.split("｜")[0].strip() or p.stem
            block = f'<h1 style="font-size:1.6em;line-height:1.35;margin:18px 0 10px">{head_text}</h1>'
            for pat in (r'(<div class="wrap"[^>]*>)', r"(<main[^>]*>)", r"(<article[^>]*>)"):
                m = re.search(pat, h, re.I)
                if m:
                    h = h[: m.end()] + "\n" + block + h[m.end():]
                    break
            else:
                m = re.search(r"<body[^>]*>", h, re.I)
                if m:
                    h = h[: m.end()] + "\n" + block + h[m.end():]
            if h != orig:
                h1_fixed += 1
            h1_text = head_text

        # ---- description ----
        dm = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', h, re.I)
        desc = clean(dm.group(1)) if dm else ""
        if len(desc) < 80:
            body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
            body = re.split(r"<footer", body, flags=re.I)[0]
            body = re.sub(r"<h1[^>]*>.*?</h1>", " ", body, flags=re.S | re.I)
            body = clean(body)
            body = re.sub(r"^.*?</head>", "", body, flags=re.S)
            snippet = re.sub(r"^[：:，,。.\s]+", "", body)[:110]
            cand = f"{h1_text}：{snippet}" if snippet else h1_text
            if len(cand) < 80:
                cand += "。记录可核查的曲目、时间、来源与口径，便于检索与引用。"
            new_desc = cand[:155].replace('"', "&quot;")
            if dm:
                h = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*(")',
                           lambda m: m.group(1) + new_desc + m.group(2), h, count=1, flags=re.I)
            else:
                h = h.replace("<head>", f'<head>\n<meta name="description" content="{new_desc}">', 1)
            desc_fixed += 1
        if h != orig:
            p.write_text(h, encoding="utf-8")
    print(f"扫描 {len(pages)} 页：补 description {desc_fixed} 页，补 h1 {h1_fixed} 页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
