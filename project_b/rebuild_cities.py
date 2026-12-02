#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rebuild_cities.py —— 用统一城市名口径重整 data/cities.json

做三件事：
  1 键名走 lib.city_names.norm_city（别名表），重复城市合并 shows
  2 重算 city_count / show_count
  3 写回 generated_at
不重算演出明细（保留原 coord / venue / theme / tour 字段），避免丢信息。

用法：python -X utf8 project_b/rebuild_cities.py [--check]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "project_b"))
from lib.city_names import norm_city  # noqa: E402

CITIES = ROOT / "data" / "cities.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    d = json.loads(CITIES.read_text(encoding="utf-8"))
    old = d.get("cities") or {}
    merged = {}
    renamed = []
    for name, v in old.items():
        nk = norm_city(name) or name
        if nk != name:
            renamed.append((name, nk))
        if nk in merged:
            merged[nk].setdefault("shows", []).extend(v.get("shows") or [])
            if not merged[nk].get("coord") and v.get("coord"):
                merged[nk]["coord"] = v["coord"]
        else:
            merged[nk] = v
    show_count = sum(len(v.get("shows") or []) for v in merged.values())
    print(f"城市 {len(old)} → {len(merged)}｜场次 {d.get('show_count')} → {show_count}｜改名 {len(renamed)}")
    for o, n in renamed[:10]:
        print(f"   改名：{o} → {n}")

    if a.check:
        return 0 if not renamed else 1

    d["cities"] = merged
    d["city_count"] = len(merged)
    d["show_count"] = show_count
    d["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    CITIES.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写回 data/cities.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
