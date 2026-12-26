#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apply confirmed, source-backed show metadata overrides after external generators.

Persistent site-side guard for 2025-05-01 Shanghai 《不说》 signing session (not a
personal tour): fixes cities/map, timeline, setlists metadata, event lifecycle and
removes the duplicate activity-table effect emitted by the QQ dashboard when the
activity row (empty song column) duplicates the canonical long-table signing show.

Read-only on E:/external sources; only writes candidate repository JSON/HTML files.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REL = "data/confirmed_show_overrides.json"


def load_overrides(root: Path = ROOT) -> dict:
    return json.loads((Path(root) / REL).read_text(encoding="utf-8"))


def _load(p: Path, fb=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return fb if fb is not None else {}


def _save(p: Path, d, indent=1, compact=False, trailing=False):
    """Write JSON preserving each artifact's original LF/indent style (minimal diffs)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(d, ensure_ascii=False, indent=indent)
    if trailing:
        text += "\n"
    p.write_text(text, encoding="utf-8", newline="\n")


def show_for(overrides: dict, date: str) -> dict | None:
    return (overrides.get("shows") or {}).get(date)


def apply_cities(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "data/cities.json"
    d = _load(p, {})
    changed = 0
    for date, ov in (overrides.get("shows") or {}).items():
        for city, node in (d.get("cities") or {}).items():
            for s in node.get("shows") or []:
                if s.get("date") == date:
                    s["tour"] = ov["tour"]; s["theme"] = ov["theme"]; s["venue"] = ov["venue"]
                    s["tour_num"] = 0
                    if isinstance(ov.get("effect"), dict):
                        s["effect"] = dict(ov["effect"])
                    changed += 1
    if changed:
        _save(p, d, indent=2)
    return changed


def apply_setlists(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "data/setlists.json"; d = _load(p, {}); changed = 0
    for date, ov in (overrides.get("shows") or {}).items():
        s = (d.get("setlists") or {}).get(date)
        if not s:
            continue
        for k in ("tour", "theme", "venue", "city", "scene"):
            if k in ov:
                s[k] = ov[k]
        changed += 1
    if changed:
        _save(p, d, indent=2)
    return changed


def apply_timeline(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "data/timeline.json"
    if not p.exists():
        return 0
    raw = p.read_bytes().decode("utf-8")
    changed = 0
    for date, ov in (overrides.get("shows") or {}).items():
        i = raw.find(f'"date": "{date}"')
        if i < 0:
            continue
        j = raw.find('"date":', i + 10)
        block = raw[i:j if j > 0 else i + 2000]
        nb = block
        vals = {"type": ov.get("timeline_type", ""), "title": ov["title"], "source": ov.get("timeline_source", "")}
        for field, val in vals.items():
            if not val:
                continue
            nb = re.sub(rf'("{field}": ")[^"]*(")', lambda m: m.group(1) + val.replace("\\", "\\\\").replace('"', '\\"') + m.group(2), nb, count=1)
        if nb != block:
            raw = raw[:i] + nb + raw[i + len(block):]
            changed += 1
    if changed:
        p.write_bytes(raw.encode("utf-8"))
    return changed


def apply_lifecycle(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "data/event_lifecycle.json"; d = _load(p, {}); changed = 0
    for ev in d.get("events") or []:
        ov = (overrides.get("shows") or {}).get(str(ev.get("show_date")))
        if not ov:
            continue
        ev["id"] = ov.get("lifecycle_id", ev.get("id"))
        ev["title"] = ov["title"]
        ev["organizer"] = ov.get("organizer", ev.get("organizer"))
        ev["venue"] = ov["venue"]
        ev["city"] = ov["city"]
        ev["note"] = ov["note"]
        ev["source_url"] = ov.get("source_url", ev.get("source_url"))
        for ms in ev.get("milestones") or []:
            if ms.get("date") == ev.get("show_date"):
                ms["source"] = ov.get("timeline_source", ms.get("source"))
        changed += 1
    if changed:
        _save(p, d, indent=1)
        try:
            import sys
            here = str(Path(__file__).resolve().parent)
            if here not in sys.path:
                sys.path.insert(0, here)
            import track_event_lifecycle as tel
            (root / "data/event_lifecycle.md").write_text(tel.render_md(d), encoding="utf-8")
        except Exception:
            pass
    return changed


def apply_activity(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "data/activity_master.json"; d = _load(p, {}); changed = 0
    for r in d.get("rows") or []:
        ov = (overrides.get("shows") or {}).get(str(r.get("date")))
        if not ov:
            continue
        if r.get("title") != ov["title"] or r.get("city") != ov["city"]:
            r["title"] = ov["title"]; r["city"] = ov["city"]
            changed += 1
        # Preserve a sourced editorial note. No same-day note replacement.
        if not r.get("note"):
            r["note"] = ov["note"]
            changed += 1
    if changed:
        _save(p, d, indent=1)
    return changed


def apply_map(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    p = root / "map/index.html"
    if not p.exists():
        return 0
    t = p.read_text(encoding="utf-8"); orig = t; changed = 0
    for date, ov in (overrides.get("shows") or {}).items():
        # static city list entry (e.g. "2025-05-01 · 其他「」 · 场馆待补")
        pat = re.compile(rf"({re.escape(date)} · )[^<·]+「[^」]*」 · (?:场馆待补|<a[^>]*>[^<]*</a>)")
        t, n = pat.subn(lambda m: f"{m.group(1)}{ov['tour']}「{ov['theme']}」 · {ov['venue']}", t)
        changed += n
        # JSON-LD MusicEvent block for this date
        i = t.find(f'"startDate": "{date}"')
        if i >= 0:
            a = max(0, i - 260); b = min(len(t), i + 600)
            block = t[a:b]
            nb = block.replace('"name": "王晰 · 上海"', f'"name": "{ov["title"]}"', 1)
            nb = re.sub(r'("location": \{\s*"@type": "Place",\s*"name": ")[^"]+(")',
                        lambda m: m.group(1) + ov["venue"] + m.group(2), nb, count=1)
            if nb != block:
                t = t[:a] + nb + t[b:]; changed += 1
    if changed:
        p.write_text(t, encoding="utf-8", newline="\n")
    return changed


def _clean_dashboard_obj(d: dict, overrides: dict) -> int:
    removed = 0
    for date, ov in (overrides.get("shows") or {}).items():
        keep_scene = ov["scene"]; keep_tour = f"{ov['theme']}签唱会"
        # 1) song effects list: keep canonical long-table (date, scene) row only
        fx = d.get("tour_song_effects")
        if isinstance(fx, list):
            new = []
            for e in fx:
                if e.get("date") == date and e.get("scene") != keep_scene:
                    removed += 1
                    continue
                new.append(e)
            d["tour_song_effects"] = new
        # lite/full tour_events: remove duplicate date entries that are not canonical tour title
        for key in ("tour_events",):
            v = d.get(key)
            if isinstance(v, list):
                nv = []
                for it in v:
                    s = json.dumps(it, ensure_ascii=False)
                    if date in s and keep_tour not in s and ov["title"] not in s and "签唱会" not in s:
                        removed += 1; continue
                    nv.append(it)
                d[key] = nv
        pe = d.get("performance_events")
        if isinstance(pe, list):
            nv = []
            for it in pe:
                s = json.dumps(it, ensure_ascii=False)
                if date in s and ("签唱会" in s or "个人巡回音乐会 上海站" in s):
                    removed += 1; continue
                nv.append(it)
            d["performance_events"] = nv
        # 2) radiation cached aggregates: drop duplicate date entry (non-canonical content_type)
        ra = d.get("radiation_analysis")
        if isinstance(ra, dict) and isinstance(ra.get("decay_all"), list):
            before = len(ra["decay_all"])
            # canonical signing is content_type 签唱会; drop other duplicate of same date/city
            seen_canon = any(x.get("date") == date and x.get("city") == ov["city"] and x.get("content_type") == "签唱会" for x in ra["decay_all"])
            nv = [x for x in ra["decay_all"] if not (seen_canon and x.get("date") == date and x.get("city") == ov["city"] and x.get("content_type") != "签唱会")]
            if len(nv) != before:
                removed += before - len(nv)
                ra["decay_all"] = nv
                ra["decay_count"] = len(nv)
                # recompute pattern_distribution percentages from surviving decay_all
                if nv:
                    cnt = defaultdict(Counter)
                    for x in nv:
                        cnt[x.get("content_type") or "其他"][x.get("shape") or "其他"] += 1
                    ra["pattern_distribution"] = {ct: {sh: round(n / len(nv) * 100, 1) for sh, n in c.items()} for ct, c in cnt.items()}
            if "total_events" in ra and isinstance(d.get("tour_song_effects"), list):
                ra["total_events"] = len(d["tour_song_effects"])
            if isinstance(ra.get("anomaly"), list):
                ra["anomaly"] = [x for x in ra["anomaly"] if not (x.get("date") == date and x.get("city") == ov["city"] and x.get("content_type") == "个人巡回")]
    return removed


def apply_dashboard(root: Path = ROOT, overrides: dict | None = None):
    root = Path(root); overrides = overrides or load_overrides(root)
    total = 0
    styles = {"dashboard/dashboard_data.json": dict(indent=2), "dashboard/dashboard_view.json": dict(compact=True), "dashboard/dashboard_lite.json": dict(indent=1)}
    for rel in ("dashboard/dashboard_data.json", "dashboard/dashboard_view.json", "dashboard/dashboard_lite.json"):
        p = root / rel
        if not p.exists():
            continue
        d = _load(p, {})
        n = _clean_dashboard_obj(d, overrides)
        if n:
            # keep formatting consistent with source files
            _save(p, d, **styles[rel])
            total += n
    return total


def apply_all(root: Path = ROOT, include_dashboard: bool = True):
    root = Path(root); ov = load_overrides(root)
    return {
        "cities": apply_cities(root, ov), "setlists": apply_setlists(root, ov),
        "timeline": apply_timeline(root, ov), "lifecycle": apply_lifecycle(root, ov),
        "activity": apply_activity(root, ov), "map": apply_map(root, ov),
        "dashboard": apply_dashboard(root, ov) if include_dashboard else 0,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--no-dashboard", action="store_true")
    a = ap.parse_args(argv)
    res = apply_all(Path(a.root), include_dashboard=not a.no_dashboard)
    print("[confirmed-show-overrides]", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
