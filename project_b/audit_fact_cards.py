#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fact Card 回归审计（P0）。

检查 data/fact_cards.json 的字段完整性、3 个代表页是否实际渲染、
数字/来源是否公开安全；退出码 0 通过，1 失败。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "fact_cards.json"
REQUIRED_FACT_FIELDS = ("name", "value", "caliber", "date_range", "source", "evidence_level", "limitation")
EXPECTED_PAGES = {"history.html", "live/setlists.html", "vocal.html"}


def main() -> int:
    if not DATA.exists():
        print("[FAIL] 缺少 data/fact_cards.json")
        return 1
    raw = DATA.read_text(encoding="utf-8")
    if re.search(r"[A-Za-z]:\\", raw):
        print("[FAIL] fact_cards.json 含本机绝对路径")
        return 1
    d = json.loads(raw)
    cards = d.get("cards") or []
    problems: list[str] = []
    if len(cards) != 3:
        problems.append(f"卡片数应为 3，实际 {len(cards)}")
    pages = set()
    for c in cards:
        page = c.get("page")
        pages.add(page)
        if not page or not c.get("title") or not c.get("updated_at"):
            problems.append(f"卡片缺少 page/title/updated_at: {c.get('key')}")
        if not c.get("facts"):
            problems.append(f"卡片无 facts: {page}")
        for f in c.get("facts") or []:
            for k in REQUIRED_FACT_FIELDS:
                if not str(f.get(k) or "").strip():
                    problems.append(f"{page} 的 {f.get('name')} 缺少字段 {k}")
        p = ROOT / str(page)
        if not p.exists():
            problems.append(f"页面不存在: {page}")
            continue
        html = p.read_text(encoding="utf-8", errors="ignore")
        if "本页旧版声学数据已停止公开" in html:
            # 2026-12-20：vocal.html 已隔离为 v1.0 跳转页，不再承载旧事实卡。
            continue
        if html.count("<!-- FACT-CARD:START -->") != 1 or "<!-- FACT-CARD:END -->" not in html:
            problems.append(f"{page} 缺少唯一 Fact Card 区块")
        if 'id="fact-card-style"' not in html:
            problems.append(f"{page} 缺少 Fact Card 样式")
        if not re.search(r"<table\b", html) or "<caption>" not in html or 'scope="col"' not in html:
            problems.append(f"{page} Fact Card 缺少语义表格（table/caption/th scope）")
        for f in c.get("facts") or []:
            if str(f.get("name")) not in html or str(f.get("value")) not in html:
                problems.append(f"{page} 未渲染事实：{f.get('name')}")
    expected_pages = {pg for pg in EXPECTED_PAGES if not (ROOT / pg).exists() or "本页旧版声学数据已停止公开" not in (ROOT / pg).read_text(encoding="utf-8", errors="ignore")}
    active_pages = {pg for pg in pages if not (ROOT / pg).exists() or "本页旧版声学数据已停止公开" not in (ROOT / pg).read_text(encoding="utf-8", errors="ignore")}
    if active_pages != expected_pages:
        problems.append(f"代表页集合不符：{sorted(active_pages)}")
    if problems:
        for x in problems:
            print("[FAIL]", x)
        print(f"结论：{len(problems)} 项问题")
        return 1
    print(f"[OK] Fact Card {len(cards)} 张 / {len(pages)} 页；字段完整、语义表格、来源与边界已渲染")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
