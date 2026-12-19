#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按平台计算官方互动快照的日变化（vs 前一日）与期间变化（最早→最新）。

输出：data/platform_metrics_changes.json
口径：只在平台内比较；网易云 popularity 为分数（差值=点），comment_total 为累计；
汽水三项为累计互动（差值=新增）。不跨平台相加，不与 QQ 指数混算。
历史不足时仍输出可比行；只有 1 天快照时返回空 rows，不伪造变化。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SRC = DATA / "platform_metrics"
OUT = DATA / "platform_metrics_changes.json"
TZ = timezone(timedelta(hours=8))
METRICS = {
    "netease": ("popularity", "comment_total"),
    "qishui": ("count_collected", "count_comment", "count_shared"),
}
NAMES = {"netease": "网易云", "qishui": "汽水"}


def load_days():
    days = {}
    for p in sorted(SRC.glob("20*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            date = str(d.get("date") or p.stem)
            if len(date) == 10:
                days[date] = d
        except Exception:
            continue
    return dict(sorted(days.items()))


def index_rows(snap):
    out = {}
    for r in (snap or {}).get("rows") or []:
        pl = r.get("platform")
        sid = str(r.get("platform_song_id") or "")
        if pl in METRICS and sid:
            out[(pl, sid)] = r
    return out


def window_platform(prev_snap, latest_snap, platform):
    a = index_rows(prev_snap)
    b = index_rows(latest_snap)
    rows = []
    summary = {}
    keys = set(k for k in a if k[0] == platform) & set(k for k in b if k[0] == platform)
    for key in keys:
        ra, rb = a[key], b[key]
        ma, mb = ra.get("metrics") or {}, rb.get("metrics") or {}
        delta, current, previous = {}, {}, {}
        for metric in METRICS[platform]:
            x, y = ma.get(metric), mb.get(metric)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                previous[metric] = x
                current[metric] = y
                delta[metric] = round(y - x, 4)
        if not delta:
            continue
        rows.append({
            "platform": platform,
            "platform_song_id": key[1],
            "title": rb.get("title") or ra.get("title") or "",
            "artists": rb.get("artists") or ra.get("artists") or "",
            "previous": previous, "current": current, "delta": delta,
        })
    for metric in METRICS[platform]:
        vals = [r["delta"][metric] for r in rows if metric in r["delta"]]
        if not vals:
            summary[metric] = {"n": 0}
            continue
        summary[metric] = {
            "n": len(vals),
            "up": sum(1 for v in vals if v > 0),
            "down": sum(1 for v in vals if v < 0),
            "flat": sum(1 for v in vals if v == 0),
            "net": round(sum(vals), 4),
            "mean": round(sum(vals) / len(vals), 4),
            "max_up": round(max(vals), 4),
            "max_down": round(min(vals), 4),
        }
    # 表格默认按平台主热度/收藏的增量排序；主指标无变化时仍保留，前端可再按其他指标排
    primary = "popularity" if platform == "netease" else "count_collected"
    rows.sort(key=lambda r: (r["delta"].get(primary, 0), r["delta"].get("comment_total" if platform == "netease" else "count_comment", 0)), reverse=True)
    return {"name": NAMES[platform], "metrics": list(METRICS[platform]),
            "matched": len(keys), "summary": summary, "rows": rows}


def main() -> int:
    days = load_days()
    dates = list(days)
    base = {
        "schema": "platform_metrics_changes/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "dates": dates,
        "latest_date": dates[-1] if dates else None,
        "previous_date": dates[-2] if len(dates) >= 2 else None,
        "earliest_date": dates[0] if dates else None,
        "note": "平台内变化；网易云 popularity 为 0-100 分数（差值=点），comment_total 为累计评论；汽水三项为累计互动（差值=新增）；不跨平台相加，不与 QQ 指数混算。期间变化=最早快照→最新快照。",
    }
    if len(dates) < 2:
        base["by_window"] = {
            "dod": {"label": "当日 vs 前一日", "from": None, "to": None, "available": False,
                    "platforms": {p: {"name": NAMES[p], "metrics": list(METRICS[p]), "matched": 0, "summary": {}, "rows": []} for p in METRICS}},
            "period": {"label": "期间变化（最早→最新）", "from": None, "to": None, "available": False,
                       "platforms": {p: {"name": NAMES[p], "metrics": list(METRICS[p]), "matched": 0, "summary": {}, "rows": []} for p in METRICS}},
        }
    else:
        prev = days[dates[-2]]
        latest = days[dates[-1]]
        earliest = days[dates[0]]
        dod = {"label": "当日 vs 前一日", "from": dates[-2], "to": dates[-1], "available": True,
               "platforms": {p: window_platform(prev, latest, p) for p in METRICS}}
        period = {"label": "期间变化（最早→最新）", "from": dates[0], "to": dates[-1], "available": True,
                  "platforms": {p: window_platform(earliest, latest, p) for p in METRICS}}
        base["by_window"] = {"dod": dod, "period": period}
    OUT.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"latest": base["latest_date"], "previous": base["previous_date"],
                      "earliest": base["earliest_date"], "windows": list(base["by_window"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
