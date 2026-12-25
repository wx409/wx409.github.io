# -*- coding: utf-8 -*-
"""Confirmed 2025-05-01 Shanghai 《不说》 signing-session metadata (not a personal tour)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_TITLE = "王晰个人巡回音乐会 上海站"
CANON = "王晰《不说》上海签唱会"
SOURCES = ("meet-in-shanghai.net", "sh.bendibao.com/tour/202547/296188_5.shtm", "BV1YjYLzYEnC")


def _j(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class ConfirmedShanghaiSigningTests(unittest.TestCase):
    def test_counts_unchanged_and_categories_preserved(self):
        sl = _j("data/setlists.json")
        self.assertEqual(sl["show_count"], 66)
        self.assertEqual(len(sl["setlists"]), 66)
        by = {}
        for v in sl["setlists"].values():
            by[v["tour"]] = by.get(v["tour"], 0) + 1
        self.assertEqual(by.get("签唱会"), 5)
        self.assertEqual(by.get("其他"), 2)
        tours = sum(v for k, v in by.items() if k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡"))
        self.assertEqual(tours, 59)
        cities = _j("data/cities.json")
        self.assertEqual(cities["city_count"], 22)
        self.assertEqual(cities["show_count"], 66)

    def test_core_records_are_signing_not_personal_tour(self):
        show = next(s for node in _j("data/cities.json")["cities"].values() for s in node["shows"] if s["date"] == "2025-05-01")
        self.assertEqual(show["city"] if "city" in show else "上海", "上海")
        self.assertEqual(show["tour"], "签唱会")
        self.assertEqual(show["theme"], "《不说》")
        self.assertEqual(show["venue"], "上海艺海剧院")
        self.assertEqual(show["effect"], {"total_uplift": -6.8, "setlist_uplift": 0.4, "radiance_uplift": -9.4})
        s = _j("data/setlists.json")["setlists"]["2025-05-01"]
        self.assertEqual((s["tour"], s["theme"], s["venue"], s["city"]), ("签唱会", "《不说》", "上海艺海剧院", "上海"))
        self.assertEqual([x["title"] for x in s["songs"]], ["在路上", "雷美替胺", "无尽的夜里", "明白", "鹅毛信", "祝我们随遇而安"])
        tl = next(x for x in _j("data/timeline.json") if x["date"] == "2025-05-01")
        self.assertEqual(tl["title"], CANON)
        self.assertNotEqual(tl["type"], "concert")
        for k in ("上海市文旅推广网", "上海本地宝", "BV1YjYLzYEnC"):
            self.assertIn(k, tl["source"])
        act = next(r for r in _j("data/activity_master.json")["rows"] if r["date"] == "2025-05-01")
        self.assertEqual(act["title"], CANON)
        self.assertEqual(act["city"], "上海")
        self.assertEqual(act["songs"], [])
        for k in SOURCES:
            self.assertIn(k, act["note"])
        lc = next(e for e in _j("data/event_lifecycle.json")["events"] if e["show_date"] == "2025-05-01")
        self.assertEqual(lc["title"], CANON)
        self.assertNotIn(OLD_TITLE, lc["id"])
        self.assertEqual(lc["venue"], "上海艺海剧院")
        self.assertIn("19:30", lc["note"])
        self.assertIn("艺海剧院大剧场", lc["note"])

    def test_map_guides_and_kb_reflect_correction(self):
        mp = (ROOT / "map/index.html").read_text(encoding="utf-8")
        self.assertIn("2025-05-01 · 签唱会「《不说》」 · 上海艺海剧院", mp)
        self.assertNotIn("2025-05-01 · 其他", mp)
        guide = _j("data/city_guides.json")["上海"]["performances"]
        g = next(x for x in guide if x["date"] == "2025-05-01")
        self.assertEqual((g["tour"], g["theme"], g["venue"]), ("签唱会", "《不说》", "上海艺海剧院"))
        kb = _j("data/kb/entities.json")["entities"]
        self.assertEqual(kb["event:t033"]["name"], CANON)
        self.assertEqual(kb["show:2025-05-01-shanghai"]["attrs"], {"venue": "上海艺海剧院", "tour": "签唱会", "theme": "《不说》"})
        fact = next(x for x in _j("data/kb/facts.json") if x["id"] == "f0041")
        self.assertEqual(fact["value"], CANON)
        rels = [x for x in _j("data/kb/relations.json") if x["source"] == "show:2025-05-01-shanghai"]
        self.assertFalse(any(x["target"] == "tour:其他" for x in rels))
        self.assertTrue(any(x["type"] == "held_at" and x["target"] == "venue:上海艺海剧院" for x in rels))
        self.assertIn("2025-05-01：王晰《不说》上海签唱会", (ROOT / "data/kb/kb_digest.md").read_text(encoding="utf-8"))
        docs = (ROOT / "data/kb/semantic/docs.json").read_text(encoding="utf-8")
        self.assertNotIn(OLD_TITLE, docs)
        self.assertIn("held_at", docs)

    def test_dashboard_and_monthly_have_single_2025_05_01_effect(self):
        for rel in ("dashboard/dashboard_data.json", "dashboard/dashboard_view.json", "dashboard/dashboard_lite.json"):
            d = _j(rel)
            fx = [e for e in d.get("tour_song_effects", []) if e["date"] == "2025-05-01"]
            self.assertEqual(len(fx), 1, rel)
            self.assertEqual(fx[0]["scene"], "上海")
            self.assertEqual(fx[0]["content_type"], "签唱会")
            self.assertNotIn(OLD_TITLE, json.dumps(d, ensure_ascii=False))
        d = _j("dashboard/dashboard_data.json")
        self.assertEqual(len(d["tour_song_effects"]), d["radiation_analysis"]["total_events"])
        self.assertEqual(len(d["radiation_analysis"]["decay_all"]), d["radiation_analysis"]["decay_count"])
        self.assertFalse(any("2025-05-01 王晰个人巡回" in json.dumps(x, ensure_ascii=False) for x in d.get("performance_events", [])))
        me = _j("data/monthly_events.json")
        s = json.dumps(me, ensure_ascii=False)
        self.assertNotIn("王晰个人巡回音乐会 上海站", s)
        self.assertEqual(sum(1 for x in me["months"][27]["events"] if "2025-05-01" in x["title"]), 1)
        self.assertEqual((me["summary"]["n_events"], me["months"][27]["n_events"]), (126, 3))
        mp = (ROOT / "dashboard/monthly.html").read_text(encoding="utf-8")
        self.assertNotIn("王晰个人巡回音乐会 上海站", mp)
        self.assertIn("analytics.js", mp)

    def test_no_stale_old_title_in_public_affected_files(self):
        for rel in ("data/activity_master.json", "data/timeline.json", "data/event_lifecycle.json", "data/cities.json",
                    "data/setlists.json", "data/city_guides.json", "data/songs_meta.json", "data/songs_shows_index.json",
                    "data/kb/entities.json", "data/kb/facts.json", "data/kb/relations.json", "data/kb/kb_digest.md",
                    "map/index.html", "history.html", "live/setlists.html", "vnext/data/vnext_data.js",
                    "dashboard/dashboard_summary.json"):
            self.assertNotIn(OLD_TITLE, (ROOT / rel).read_text(encoding="utf-8"), rel)
        self.assertIn("上海艺海剧院", (ROOT / "live/setlists.html").read_text(encoding="utf-8"))
        self.assertIn("王晰《不说》上海签唱会", (ROOT / "history.html").read_text(encoding="utf-8"))

    def test_override_data_is_source_backed(self):
        ov = _j("data/confirmed_show_overrides.json")
        self.assertEqual(ov["schema"], "confirmed-show-overrides/v1")
        self.assertEqual(len(ov["shows"]), 1)
        rec = ov["shows"]["2025-05-01"]
        self.assertEqual((rec["tour"], rec["venue"], rec["theme"]), ("签唱会", "上海艺海剧院", "《不说》"))
        self.assertEqual(rec["start_time"], "19:30")
        self.assertEqual(rec["venue_detail"], "上海艺海剧院大剧场")
        for k in SOURCES:
            self.assertTrue(any(k in u for u in ov["sources"]), k)


if __name__ == "__main__":
    unittest.main(verbosity=2)
