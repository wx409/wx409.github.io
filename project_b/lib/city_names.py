#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""city_names.py —— 城市名归一的唯一实现（所有写入/统计都必须用它）

口径来源：data/city_aliases.json（别名表 + 场馆关键字）
用法：
    from lib.city_names import norm_city
    c = norm_city("北京（CCTV-1）")   # -> 北京
    c = norm_city("央视演播厅")        # -> ""（非城市）
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALIAS_FILE = ROOT / "data" / "city_aliases.json"


@lru_cache(maxsize=1)
def _rules():
    try:
        d = json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
        return (d.get("aliases") or {}, tuple(d.get("non_city_keywords") or []))
    except Exception:
        return ({}, ())


def norm_city(raw) -> str:
    s = str(raw or "").strip()
    s = re.sub(r"[（(].*?[）)]", "", s).strip()
    if not s or s.lower() in ("nan", "none", "—", "-", "待补", "待定"):
        return ""
    aliases, bad = _rules()
    s = aliases.get(s, s)
    if any(k in s for k in bad):
        return ""
    return s
