#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-B 静态无障碍补丁：给可横向滚动的表格补键盘焦点入口（幂等）。

范围：index.html / vocal.html（当前 axe 识别为 scrollable-region-focusable 的表格）。
dashboard 的动态表格由生成器模板中的 a11y-scroll-enhance 运行时补丁处理。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("index.html", "vocal.html")


def main() -> int:
    total = 0
    for rel in PAGES:
        p = ROOT / rel
        if not p.exists():
            continue
        s = p.read_text(encoding="utf-8")
        def repl(m):
            nonlocal total
            tag = m.group(0)
            if "tabindex=" in tag:
                return tag
            total += 1
            if "aria-label=" not in tag:
                return tag[:-1] + ' tabindex="0" aria-label="可滚动数据表">'
            return tag[:-1] + ' tabindex="0">'
        s2 = re.sub(r"<table\b[^>]*>", repl, s, flags=re.I)
        if s2 != s:
            p.write_text(s2, encoding="utf-8")
    print(f"[a11y] 补可聚焦表格 {total} 处")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
