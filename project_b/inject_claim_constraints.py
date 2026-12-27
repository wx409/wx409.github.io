#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-2：按约束适用页面注入紧凑「证据边界」块（幂等、非全站铺免责声明）。

读：data/claim_constraints.json
写：对应页面中 <!-- CLAIM-CONSTRAINTS:START --> ... <!-- CLAIM-CONSTRAINTS:END -->
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "claim_constraints.json"
START = "<!-- CLAIM-CONSTRAINTS:START -->"
END = "<!-- CLAIM-CONSTRAINTS:END -->"


def render_block(cs: list[dict]) -> str:
    ids = ",".join(c["id"] for c in cs)
    items = "".join(
        f'<li data-constraint-id="{html.escape(c["id"])}"><strong>{html.escape(c["title"])}</strong>：{html.escape(c["short_statement"])}</li>'
        for c in cs
    )
    block = (
        f'{START}\n<section class="claim-boundary" data-constraint-ids="{html.escape(ids)}" '
        'style="max-width:1100px;margin:18px auto;padding:12px 16px;border-left:4px solid #a31832;background:#faf7f2;color:#2f2a24;font-size:12.5px;line-height:1.75;box-sizing:border-box">'
        '<div style="font-weight:700;color:#5a1a24;margin-bottom:4px">证据边界</div>'
        f'<ul style="margin:0;padding-left:18px">{items}</ul>'
        f'<div style="font-size:11.5px;color:#5f5f5f;margin-top:4px">约束 ID：{html.escape(ids)} · 详见 <a href="/policy.html" style="color:#8a1c2d;text-decoration:underline">引用与数据政策</a></div>'
        '</section>\n'
        f'{END}'
    )
    return block


def main() -> int:
    cdata = json.loads(DATA.read_text(encoding="utf-8"))
    pages: dict[str, list[dict]] = {}
    for c in cdata.get("constraints") or []:
        for p in (c.get("applies_to") or {}).get("page_urls") or []:
            if not p.endswith(".html"):
                continue
            pages.setdefault(p, []).append(c)
    changed = 0
    for rel, cs in sorted(pages.items()):
        p = ROOT / rel
        if not p.exists():
            print(f"[SKIP] 页面不存在 {rel}")
            continue
        s = p.read_text(encoding="utf-8", errors="ignore")
        if "本页旧版声学数据已停止公开" in s:
            continue
        block = render_block(cs)
        if START in s and END in s:
            a = s.index(START)
            b = s.index(END, a) + len(END)
            s = s[:a] + s[b:]
        h1 = re.search(r"<h1\b[^>]*>.*?</h1>", s, re.S)
        if h1:
            new = s[:h1.end()] + "\n" + block + s[h1.end():]
        elif "<!-- FOOTER_NAV_START -->" in s:
            new = s.replace("<!-- FOOTER_NAV_START -->", block + "\n<!-- FOOTER_NAV_START -->", 1)
        elif "</body>" in s:
            new = s.replace("</body>", block + "\n</body>", 1)
        else:
            print(f"[SKIP] 无注入锚点 {rel}")
            continue
        if new != s:
            p.write_text(new, encoding="utf-8")
            changed += 1
    print(f"[claim-constraints] 注入/更新 {changed} 页（{len(pages)} 个适用页面）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
