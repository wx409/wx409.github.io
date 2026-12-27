#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多平台场次 × 歌曲事件窗分析（网易云 / 汽水，独立于 QQ 指数）。

数据来源：每日全量平台快照
  E:\\wx\\index_records\\平台数据档案\\daily\\YYYY-MM-DD.json
  （不存在时回退 data/platform_metrics/YYYY-MM-DD.json）

口径：
  · 仅使用平台自己的累计指标，平台内前后对比；不跨平台相加，也不与 QQ 指数相加。
  · 事件窗：演出后 T+1~T+7 的日均 vs 演出前 T-21~T-7 的日均。
  · 必须同时有前后窗口快照才产出数值；历史场次在快照积累前不伪造、不回算。
  · 输出 data/platform_event_effects.json，后续有足够前后快照时自动增长。
"""
from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "platform_event_effects.json"
ARCHIVE_DAILY = Path(r"E:\wx\index_records\平台数据档案\daily")
FALLBACK_DAILY = DATA / "platform_metrics"
TZ = timezone(timedelta(hours=8))
sys.path.insert(0, str(ROOT / "project_b"))
try:
    from song_names import canon
except Exception:  # pragma: no cover
    def canon(s):
        return str(s or "").strip()

METRICS = {
    "netease": ["popularity", "comment_total"],
    "qishui": ["count_collected", "count_comment", "count_shared"],
}


def load_daily():
    """返回 {date: snapshot}, 日期按 YYYY-MM-DD。优先本地全量档案。"""
    out = {}
    source = ARCHIVE_DAILY if ARCHIVE_DAILY.exists() else FALLBACK_DAILY
    if not source.exists():
        return out, str(source)
    for p in sorted(source.glob("20*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            date = str(d.get("date") or p.stem)
            if len(date) == 10:
                out[date] = d
        except Exception:
            continue
    return out, str(source)


def platform_series(daily):
    """{ (platform, song_id, metric): {date: value} }"""
    series = {}
    for date, snap in daily.items():
        for r in (snap.get("rows") or []):
            pl = r.get("platform")
            sid = str(r.get("platform_song_id") or "")
            if pl not in METRICS or not sid:
                continue
            m = r.get("metrics") or {}
            for k in METRICS[pl]:
                v = m.get(k)
                if isinstance(v, (int, float)):
                    series.setdefault((pl, sid, k), {})[date] = float(v)
    return series


def dt(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def main() -> int:
    daily, source = load_daily()
    dates = sorted(daily)
    series = platform_series(daily)
    dashboard = json.loads((ROOT / "dashboard" / "dashboard_data.json").read_text(encoding="utf-8"))
    events = dashboard.get("tour_song_effects") or []
    from operational_raw import read_raw
    catalog = read_raw("platform_catalog", ROOT)
    # canon(title) -> [(platform, song_id)]
    by_title = {}
    for r in (catalog.get("rows") or []):
        if r.get("platform") in METRICS and r.get("include_site"):
            key = canon(r.get("title") or r.get("site_key") or "")
            if key:
                by_title.setdefault(key, []).append((r.get("platform"), str(r.get("platform_song_id") or "")))
    rows = []
    checked = 0
    for e in events:
        ev_date = dt(str(e.get("date") or ""))
        if not ev_date:
            continue
        checked += 1
        pre_start, pre_end = ev_date - timedelta(days=21), ev_date - timedelta(days=7)
        post_start, post_end = ev_date + timedelta(days=1), ev_date + timedelta(days=7)
        pre_dates = [d for d in dates if pre_start <= dt(d) <= pre_end]
        post_dates = [d for d in dates if post_start <= dt(d) <= post_end]
        if not pre_dates or not post_dates:
            continue
        songs = e.get("songs") or []
        if not songs and e.get("top_songs"):
            songs = e["top_songs"]
        seen = set()
        for s in songs:
            name = s.get("name") if isinstance(s, dict) else str(s)
            for pl, sid in by_title.get(canon(name), []):
                if (ev_date.isoformat(), pl, sid) in seen:
                    continue
                seen.add((ev_date.isoformat(), pl, sid))
                for metric in METRICS[pl]:
                    sv = series.get((pl, sid, metric)) or {}
                    pre = [sv[d] for d in pre_dates if d in sv]
                    post = [sv[d] for d in post_dates if d in sv]
                    if not pre or not post:
                        continue
                    pre_m, post_m = statistics.median(pre), statistics.median(post)
                    rows.append({
                        "date": ev_date.isoformat(), "city": e.get("city") or "",
                        "scene": e.get("scene") or "", "tour": e.get("tour") or "",
                        "content_type": e.get("content_type") or "",
                        "song": name, "platform": pl, "platform_song_id": sid,
                        "metric": metric, "pre_n": len(pre), "post_n": len(post),
                        "pre_median": pre_m, "post_median": post_m,
                        "delta": round(post_m - pre_m, 4),
                        "uplift_pct": round((post_m - pre_m) / abs(pre_m) * 100, 2) if pre_m else None,
                    })
    status = "ok" if rows else "insufficient_history"
    out = {
        "schema": "platform_event_effects/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "status": status,
        "available_dates": dates,
        "date_count": len(dates),
        "events_checked": checked,
        "events_with_windows": len({(r["date"], r["city"], r["scene"]) for r in rows}),
        "platforms": {
            "netease": {"metrics": METRICS["netease"], "note": "popularity 为 0-100 评分，comment_total 为累计评论"},
            "qishui": {"metrics": METRICS["qishui"], "note": "公开页累计互动"},
            "qqmusic": {"status": "existing_dashboard", "note": "QQ 指数事件效应由既有大屏生成器负责，不在此重算"},
        },
        "window": {"pre": "T-21 ~ T-7", "post": "T+1 ~ T+7", "aggregation": "窗口内日中位数；仅平台内比较"},
        "note": "网易云/汽水从 2026-12-18 起有每日累计快照；历史场次无法回算，有足够前后快照后自动生成。数据不是播放量，不可跨平台相加，也不与 QQ 指数混算。",
        "rows": rows,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("status", "date_count", "events_checked", "events_with_windows")} | {"rows": len(rows), "source": source}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
