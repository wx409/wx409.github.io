#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gap_attempts.py —— 「放弃线」：连续 N 轮找不到的场次标记暂缺，不再每天重试

数据：data/gap_attempts.json
  { "一巡 20190816 北京": {"attempts": 3, "status": "retry", "last": "2026-11-29 22:40"} }

规则：
  每跑一轮补全，对仍缺的场次 attempts +1；
  attempts ≥ --limit（默认 5）→ status="shelved"（暂缺），以后跳过；
  以后其它任务若顺手找到，调 mark_found() 清掉记录并归位。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

DATA = Path(r"D:\wx409.github.io\data")
FILE = DATA / "gap_attempts.json"


def load():
    if FILE.exists():
        try:
            return json.loads(FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save(d):
    FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def should_skip(key: str) -> bool:
    d = load()
    return (d.get(key) or {}).get("status") == "shelved"


def bump(keys, limit: int = 5):
    """一轮结束后调用：仍缺的场次 attempts+1，达到上限置 shelved。"""
    d = load()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for k in keys:
        rec = d.get(k) or {"attempts": 0, "status": "retry"}
        rec["attempts"] = int(rec.get("attempts", 0)) + 1
        rec["last"] = now
        if rec["attempts"] >= limit:
            rec["status"] = "shelved"
        else:
            rec["status"] = "retry"
        d[k] = rec
    save(d)
    return d


def mark_found(key: str):
    d = load()
    d.pop(key, None)
    save(d)


def summary():
    d = load()
    shelved = [k for k, v in d.items() if v.get("status") == "shelved"]
    retry = [k for k, v in d.items() if v.get("status") == "retry"]
    return {"shelved": shelved, "retry": retry, "total": len(d)}
