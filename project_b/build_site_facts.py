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

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "site_facts.json"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def main() -> int:
    facts = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M")}

    # 场次 / 城市（长表派生的 setlists）
    sl = load("setlists.json")
    shows = sl.get("setlists") or {}
    if not shows:
        raise ValueError("Empty setlists")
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
    if None in cities or not songs_total:
        raise ValueError("Incomplete setlist data")
    facts.update({
        "setlist_shows": len(shows),
        "tour_shows": tour_shows,
        "other_shows": dist.get("其他", 0),
        "other_shows_scope": "歌单收录的非个人巡演活动（含签唱会等），并非全部非巡演活动。",
        "tour_cities": len(cities),
        "setlist_songs": songs_total,
        "per_tour": {k: dist.get(k, 0) for k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡")},
    })

    # 录音室作品
    alb = load("archive_vocal_albums.json")
    songs = alb.get("songs") or []
    facts.update({
        "album_catalog_scope": "旧录音室声学素材目录 data/archive_vocal_albums.json 的登记规模；不代表全部发行专辑或作品，也不是现行已复核测量。",
        "album_songs": len(songs),
        "albums_total": len(alb["albums"]),
    })

    policy = load("acoustic_usable_v1.json")
    ids = {x["id"] for x in policy["allowed_claims"]}
    if policy["version"] != "1.0" or ids != {"V1-TOUCH-B1-DUOTING", "V1-CAND-HIGH-F5"} or any(x["stable"] for x in policy["allowed_claims"]):
        raise ValueError("Review current acoustic policy")
    facts["acoustic"] = {"version": policy["version"], "current_source": "/data/acoustic_usable_v1.json", "positioning": policy["positioning"], "candidate_claim_ids": sorted(ids)}

    # 测量规模
    vm = load("vocal_measurements.json")
    rows = vm.get("rows") or []
    if rows:
        live_rows = [r for r in rows if r.get("layer") == "tour_live"]
        facts.update({
            "acoustic_measurement_status": "legacy_derived_not_current",
            "measured_rows": len(rows),
            "live_measured_rows": len(live_rows),
            "live_measured_songs": len({r.get("song") for r in live_rows}),
        })

    OUT.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    print("写出 site_facts.json：", {k: facts[k] for k in ("setlist_shows", "tour_shows", "other_shows", "tour_cities", "album_songs") if k in facts})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
