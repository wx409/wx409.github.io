#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_meta_thin_pages.py —— 修 Bing 报的「描述过短 / 标题过短」

只处理**真实页面**（跳过 share-* 跳转桩、404、noindex 页）：
  · description 缺失或 < 80 字 → 用 h1/首段/正文前几句拼一条 80–155 字的描述
  · title < 15 字 → 补「｜王晰数字档案」或按页面主题补全

幂等：已经有足够长的描述/标题就不动。
输出：改了哪些文件、各改了什么。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
SKIP_PREFIX = ("share-",)
SKIP_NAMES = {"404.html", "live_template.html"}


def text_of(h: str) -> str:
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S | re.I)
    main = re.sub(r"<[^>]+>", "", re.split(r"<footer", body, flags=re.I)[0])
    main = re.sub(r"\s+", " ", main).strip()
    return (re.sub(r"<[^>]+>", "", h1.group(1)).strip() if h1 else ""), main


def main() -> int:
    changed = []
    for p in sorted(ROOT.glob("*.html")):
        if p.name.startswith(SKIP_PREFIX) or p.name in SKIP_NAMES:
            continue
        h = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r'name="robots"[^>]*noindex', h, re.I):
            continue
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        d = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', h, re.I)
        title = re.sub(r"\s+", " ", t.group(1)).strip() if t else ""
        desc = re.sub(r"\s+", " ", d.group(1)).strip() if d else ""
        h1, body = text_of(h)
        new_desc, new_title = desc, title
        if len(desc) < 80:
            core = h1 or title.split("｜")[0]
            snippet = body.replace(core, "", 1).strip()
            snippet = re.sub(r"^[：:，,。.\s]+", "", snippet)[:110]
            cand = f"{core}：{snippet}" if snippet else core
            if len(cand) < 80:
                cand = (cand + "。包含可核查的曲目、时间与来源，便于检索与引用。")
            new_desc = cand[:155]
        if len(title) < 15:
            base = title.split("｜")[0].strip() or h1 or p.stem
            new_title = f"{base}｜王晰数字档案" if "王晰数字档案" not in base else base
            if len(new_title) < 15:
                new_title = f"{base}｜王晰作品与现场档案"
        if new_desc == desc and new_title == title:
            continue
        if d and new_desc != desc:
            h = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*(")', lambda m: m.group(1) + new_desc.replace('"', "&quot;") + m.group(2), h, count=1, flags=re.I)
        elif not d:
            h = h.replace("<head>", f'<head>\n<meta name="description" content="{new_desc.replace(chr(34), "&quot;")}">', 1)
        if t and new_title != title:
            h = re.sub(r"<title>.*?</title>", f"<title>{new_title}</title>", h, count=1, flags=re.S)
        p.write_text(h, encoding="utf-8")
        changed.append((p.name, len(desc), len(new_desc), title, new_title))
    print(f"修改 {len(changed)} 个页面")
    for n, od, nd, ot, nt in changed[:15]:
        print(f"  {n}: desc {od}→{nd} | title {ot[:12]!r}→{nt[:14]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
