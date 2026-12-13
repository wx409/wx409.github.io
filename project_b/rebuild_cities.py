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
    # 长表补 tour/theme（签唱会、新歌分享会等非巡演条目不再显示“其他「」”）
    try:
        from openpyxl import load_workbook
        wb = load_workbook(Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"),
                           read_only=True, data_only=True)
        ws = wb["合并长表"]
        meta = {}
        for r in ws.iter_rows(min_row=2, values_only=True):
            dstr, c, tour = str(r[1] or "")[:10], str(r[2] or "").split("（")[0].strip(), str(r[0] or "").strip()
            if not dstr or not c or not tour:
                continue
            key = next((k for k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡") if tour.startswith(k)), "")
            label = key or tour
            theme = tour.split("·", 1)[1].strip() if "·" in tour else ""
            num = {"一巡": 1, "二巡": 2, "三巡": 3, "四巡": 4, "五巡": 5, "六巡": 6}.get(key, 0)
            meta[(dstr, c)] = {"tour": label, "theme": theme, "tour_num": num}
        for cname, cv in merged.items():
            for s in cv.get("shows") or []:
                m = meta.get((s.get("date"), cname))
                if m:
                    s["tour"] = m["tour"]
                    s["theme"] = m["theme"]
                    s["tour_num"] = m["tour_num"]
    except Exception as e:
        print("长表补 tour 失败:", str(e)[:80])

    # 长表之外、但有公开歌单的非巡演场次（2019-04-14 等）
    extra_path = ROOT / "data" / "extra_setlists.json"
    if extra_path.exists():
        try:
            extra = json.loads(extra_path.read_text(encoding="utf-8")).get("shows") or {}
        except Exception as e:
            print("extra_setlists 读取失败:", str(e)[:60])
            extra = {}
        added = 0
        for dstr, rec in extra.items():
            city = norm_city(rec.get("city") or "") or rec.get("city") or ""
            if not city:
                continue
            node = merged.setdefault(city, {"coord": None, "shows": []})
            node.setdefault("shows", [])
            if any(s.get("date") == dstr for s in node["shows"]):
                continue
            node["shows"].append({
                "date": dstr,
                "scene": rec.get("scene") or city,
                "note": "extra_setlists.json",
                "tour": rec.get("tour") or "其他",
                "tour_num": 0,
                "theme": rec.get("theme") or "",
                "venue": rec.get("venue") or None,
                "live_url": None,
                "cancelled": False,
                "has_data": False,
            })
            added += 1
        if added:
            print(f"额外场次补入城市: {added}")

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
