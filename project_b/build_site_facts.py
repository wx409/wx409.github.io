#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_site_facts.py —— 全站「可引用数字」单一事实源 → data/site_facts.json

用途：静态叙事页（why / ammo / stories 等）里不该再手写「65 场 / 22 城 / 72 首」，
统一用占位符 {{fact:key}}，由 inject_site_facts.py 每日替换。

数字来源：
  data/setlists.json            巡演+签唱会场次（长表派生）
  data/archive_vocal_albums.json 录音室专辑/曲目
  data/vocal_measurements.json  测测量行数
  data/cities.json              巡演城市
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
OUT = DATA / "site_facts.json"


def load(name, default=None):
    p = DATA / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    facts = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M")}

    # 场次 / 城市（长表派生的 setlists）
    sl = load("setlists.json", {}) or {}
    shows = sl.get("setlists") or {}
    dist = Counter()
    cities = set()
    songs_total = 0
    for v in shows.values():
        t = str(v.get("tour") or "")
        key = t[:2] if t[:2] in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡") else "其他"
        dist[key] += 1
        cities.add(v.get("city") or v.get("scene"))
        songs_total += len(v.get("songs") or [])
    tour_shows = sum(v for k, v in dist.items() if k != "其他")
    facts.update({
        "setlist_shows": len(shows) or 65,
        "tour_shows": tour_shows or 59,
        "other_shows": dist.get("其他", 6),
        "tour_cities": len(cities) or 22,
        "setlist_songs": songs_total or 1263,
        "per_tour": {k: dist.get(k, 0) for k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡")},
    })

    # 录音室作品
    alb = load("archive_vocal_albums.json", {}) or {}
    songs = alb.get("songs") or []
    facts.update({
        "album_songs": len(songs) or 72,
        "albums_total": len(alb.get("albums") or []) or 8,
        "lowest_note": "B1",
        "lowest_hz_published": 61.5,
        "span_median": 2.23,
        "span_max": 3.41,
    })

    # 测量规模
    vm = load("vocal_measurements.json", {}) or {}
    rows = vm.get("rows") or []
    if rows:
        live_rows = [r for r in rows if r.get("layer") == "tour_live"]
        facts.update({
            "measured_rows": len(rows),
            "live_measured_rows": len(live_rows),
            "live_measured_songs": len({r.get("song") for r in live_rows}),
        })

    OUT.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    print("写出 site_facts.json：", {k: facts[k] for k in ("setlist_shows", "tour_shows", "other_shows", "tour_cities", "album_songs") if k in facts})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
