#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日平台官方互动快照（不是播放量，不做跨平台相加）。

网易云：popularity（0-100 热度评分）、comment_total（累计评论数）
汽水：count_collected / count_comment / count_shared（公开 SSR 页面累计互动）
酷狗：无公开每日指标，记录 unavailable
QQ：现有 dashboard 指数；由原链路负责，不在此重复采集。
输出 data/platform_metrics/YYYY-MM-DD.json + data/platform_metrics_latest.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUTDIR = DATA / "platform_metrics"
LATEST = DATA / "platform_metrics_latest.json"
ARCHIVE = Path(r"E:\wx\index_records\平台数据档案")
TZ = timezone(timedelta(hours=8))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch(url, referer=None, timeout=30):
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def qishui_stats(html: str) -> dict:
    marker = "_ROUTER_DATA ="
    i = html.find(marker)
    if i < 0:
        raise RuntimeError("no _ROUTER_DATA")
    i = html.find("{", i + len(marker))
    obj, _ = json.JSONDecoder().raw_decode(html[i:])
    page = None
    for k, v in (obj.get("loaderData") or {}).items():
        if isinstance(v, dict) and "audioWithLyricsOption" in v:
            page = v
            break
    if not page:
        raise RuntimeError("no song page")
    a = page.get("audioWithLyricsOption") or {}
    ti = a.get("trackInfo") or {}
    stats = ti.get("stats") or {}
    return {
        "track_id": str(a.get("track_id") or page.get("track_id") or ""),
        "title": a.get("trackName") or ti.get("name") or "",
        "artists": [x.get("name") for x in (ti.get("artists") or [])] or [a.get("artistName") or ""],
        "album": (ti.get("album") or {}).get("name") or "",
        "metrics": {k: stats.get(k) for k in ("count_collected", "count_comment", "count_shared") if stats.get(k) is not None},
    }


def collect_netease(rows, sleep=0.2):
    out, errors = [], []
    for i, r in enumerate(rows):
        sid = str(r.get("platform_song_id") or "")
        if not sid:
            continue
        metrics, sources = {}, []
        ok = True
        try:
            url = "https://music.163.com/api/song/detail/?id=%s&ids=%%5B%s%%5D" % (sid, sid)
            st, b = fetch(url, "https://music.163.com/")
            d = json.loads(b.decode("utf-8", "replace"))
            s = (d.get("songs") or [{}])[0]
            val = s.get("popularity")
            if val is None:
                val = s.get("score")
            if val is not None:
                metrics["popularity"] = val
                sources.append(url)
        except Exception as e:
            ok = False
            errors.append({"song_id": sid, "step": "detail", "error": f"{type(e).__name__}: {str(e)[:120]}"})
        try:
            url2 = "https://music.163.com/api/v1/resource/comments/R_SO_4_%s?limit=1&offset=0" % sid
            st, b = fetch(url2, "https://music.163.com/")
            d = json.loads(b.decode("utf-8", "replace"))
            if d.get("total") is not None:
                metrics["comment_total"] = d.get("total")
                sources.append(url2)
        except Exception as e:
            ok = False
            errors.append({"song_id": sid, "step": "comments", "error": f"{type(e).__name__}: {str(e)[:120]}"})
        if metrics:
            out.append({"platform": "netease", "platform_song_id": sid, "title": r.get("title"),
                        "artists": r.get("artists"), "metrics": metrics,
                        "metric_kind": {"popularity": "score", "comment_total": "cumulative"},
                        "source_urls": sources, "parse_ok": ok})
        else:
            errors.append({"song_id": sid, "error": "no_metrics"})
        time.sleep(sleep)
        if (i + 1) % 50 == 0:
            print(f"netease {i+1}/{len(rows)}", flush=True)
    return out, errors


def collect_qishui(rows, sleep=0.5):
    out, errors = [], []
    for i, r in enumerate(rows):
        sid = str(r.get("platform_song_id") or "")
        if not sid:
            continue
        try:
            url = r.get("url") or f"https://www.douyin.com/qishui/song/{sid}"
            st, b = fetch(url)
            x = qishui_stats(b.decode("utf-8", "replace"))
            if x["metrics"]:
                out.append({"platform": "qishui", "platform_song_id": sid, "title": x["title"],
                            "artists": "/".join(x["artists"]), "metrics": x["metrics"],
                            "metric_kind": {k: "cumulative" for k in x["metrics"]},
                            "source_urls": [url], "parse_ok": True})
        except Exception as e:
            errors.append({"song_id": sid, "error": f"{type(e).__name__}: {str(e)[:120]}"})
        time.sleep(sleep)
        if (i + 1) % 10 == 0:
            print(f"qishui {i+1}/{len(rows)}", flush=True)
    return out, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(TZ).strftime("%Y-%m-%d"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--netease-sleep", type=float, default=0.2)
    ap.add_argument("--qishui-sleep", type=float, default=0.5)
    args = ap.parse_args()
    from operational_raw import read_raw
    cat = read_raw("platform_catalog", ROOT)
    rows = cat.get("rows") or []
    ne = [r for r in rows if r.get("platform") == "netease" and r.get("include_site")]
    qs = [r for r in rows if r.get("platform") == "qishui" and r.get("include_site")]
    if args.limit:
        ne, qs = ne[:args.limit], qs[:args.limit]
    print(f"collect netease={len(ne)} qishui={len(qs)} date={args.date}", flush=True)
    ne_rows, ne_err = collect_netease(ne, args.netease_sleep)
    qs_rows, qs_err = collect_qishui(qs, args.qishui_sleep)
    # 网易云 song/detail 偶尔会返回 code 405；保留上一次成功采到的
    # popularity，避免一次限流把已有热度分全部抹掉。评论数仍使用本次值。
    prev = {}
    if LATEST.exists():
        try:
            for r in (json.loads(LATEST.read_text(encoding="utf-8")).get("rows") or []):
                if r.get("platform") == "netease" and r.get("platform_song_id"):
                    prev[str(r["platform_song_id"])] = r
        except Exception:
            pass
    for r in ne_rows:
        old = prev.get(str(r["platform_song_id"])) or {}
        if "popularity" not in (r.get("metrics") or {}) and (old.get("metrics") or {}).get("popularity") is not None:
            r["metrics"]["popularity"] = old["metrics"]["popularity"]
            r.setdefault("metric_kind", {})["popularity"] = "score"
            r["popularity_carried_forward"] = True
            for u in old.get("source_urls") or []:
                if u not in (r.get("source_urls") or []):
                    r.setdefault("source_urls", []).append(u)
    all_rows = ne_rows + qs_rows
    # 平台内排名（仅同平台、同指标；不跨平台）
    by_metric = {}
    for r in all_rows:
        for k, v in (r.get("metrics") or {}).items():
            if isinstance(v, (int, float)):
                by_metric.setdefault((r["platform"], k), []).append((v, r))
    for (p, k), vals in by_metric.items():
        for rank, (v, r) in enumerate(sorted(vals, key=lambda x: -x[0]), 1):
            r.setdefault("ranks", {})[k] = rank
    out = {
        "schema": "platform_metrics/v1",
        "date": args.date,
        "captured_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "note": "网易云 popularity 为平台 0-100 热度评分，comment_total 为累计评论；汽水三项为公开页面累计互动。均不是播放量；不可跨平台相加或与 QQ 指数混算。",
        "platforms": {
            "qqmusic": {"status": "existing_dashboard", "note": "QQ 指数/排名/收听由既有大屏链路采集"},
            "netease": {"status": "ok" if ne_rows else "unavailable", "metrics": ["popularity", "comment_total"]},
            "kugou": {"status": "no_public_metric", "note": "公开接口未提供每日可用指标"},
            "qishui": {"status": "ok" if qs_rows else "unavailable", "metrics": ["count_collected", "count_comment", "count_shared"]},
        },
        "errors": ne_err + qs_err,
        "rows": all_rows,
    }
    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / f"{args.date}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    LATEST.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    # 本地全量档案：与站点公开快照同一份 out（全部采集行，不截断 Top10），
    # 放在 E 盘 index_records 下随日留存，避免只留页面用的前10。
    daily_dir = ARCHIVE / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)
    (daily_dir / f"{args.date}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    csv_path = daily_dir / f"{args.date}.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "platform", "platform_song_id", "title", "artists",
                    "popularity", "comment_total", "count_collected", "count_comment",
                    "count_shared", "parse_ok", "popularity_carried_forward"])
        for r in all_rows:
            m = r.get("metrics") or {}
            w.writerow([args.date, r.get("platform"), r.get("platform_song_id"),
                        r.get("title"), r.get("artists"), m.get("popularity"),
                        m.get("comment_total"), m.get("count_collected"),
                        m.get("count_comment"), m.get("count_shared"),
                        r.get("parse_ok"), r.get("popularity_carried_forward", False)])
    manifest_path = ARCHIVE / "manifest.json"
    manifest = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}
    entries = manifest.get("snapshots") or {}
    entries[args.date] = {"rows": len(all_rows), "netease": len(ne_rows),
                          "qishui": len(qs_rows), "errors": len(ne_err) + len(qs_err),
                          "captured_at": out["captured_at"],
                          "json": f"daily/{args.date}.json", "csv": f"daily/{args.date}.csv"}
    manifest.update({"schema": "platform_metrics_archive/v1",
                     "updated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
                     "note": "每日 platform_metrics 全量本地档案（全部采集行，不截断）",
                     "snapshots": entries})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"date": args.date, "rows": len(all_rows), "netease": len(ne_rows),
                      "qishui": len(qs_rows), "errors": len(ne_err) + len(qs_err)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
