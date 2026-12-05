#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""inject_site_facts.py —— 把静态页里的 {{fact:key}} 替换成 data/site_facts.json 的值

用法：python -X utf8 project_b/inject_site_facts.py [--check]
  --check  只报告还有哪些占位符没被替换，不写文件
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
FACTS = ROOT / "data" / "site_facts.json"
SKIP_DIRS = {".git", "temp", "node_modules", "data", "docs"}


def main() -> int:
    check = "--check" in sys.argv
    if not FACTS.exists():
        print("缺少 data/site_facts.json，先跑 build_site_facts.py")
        return 1
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    pat = re.compile(r"\{\{fact:([a-zA-Z0-9_]+)\}\}")

    changed = 0
    unresolved = []
    for p in ROOT.rglob("*.html"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        try:
            t = p.read_text(encoding="utf-8")
        except Exception:
            continue
        if "{{fact:" not in t:
            continue
        def rep(m):
            k = m.group(1)
            if k in facts:
                return str(facts[k])
            unresolved.append((str(p.relative_to(ROOT)), k))
            return m.group(0)
        new = pat.sub(rep, t)
        if new != t:
            changed += 1
            if not check:
                p.write_text(new, encoding="utf-8")
    print(f"{'检查' if check else '替换'}完成：涉及 {changed} 个页面；未解析 {len(unresolved)} 处")
    for f, k in unresolved[:10]:
        print(f"  缺少 fact：{k}（{f}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
