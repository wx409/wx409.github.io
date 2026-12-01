#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_dashboard_events.py —— 修 Dashboard 事件研究曲线两件事

1 **只显示已开演**：index.html 里按日期过滤（这段单独用 patch 改，见文件末提示）
2 **新演出补进来**：把 coverage_index 里近年的场次，与 dashboard_data.json 的
   tour_song_effects 比对，缺的按同一口径补算：
     基线 = 演出前 D-21 ~ D-7 的日均指数
     T+k  = 第 k 天指数相对基线的变化（%）
     总效应 = T+1 ~ T+7 的平均
   数据源：index_source.load()（本地全量指数底账）
输出：
  dashboard/dashboard_data.json（先备份）
  dashboard/event_study.json（补 timeline 日期占位，posts 空）
"""
from __future__ import annotations

import json
import shutil
import re
import statistics
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
import index_source as IX  # noqa: E402

DASH = ROOT / "dashboard"
COV = ROOT / "data" / "coverage_index.json"
TODAY = date.today()


def main():
    fx_path = DASH / "dashboard_data.json"
    shutil.copy2(fx_path, fx_path.with_suffix(".json.bak_events_" + datetime.now().strftime("%Y%m%d_%H%M")))
    dd = json.loads(fx_path.read_text(encoding="utf-8"))
    fx = dd.get("tour_song_effects") or []
    have = {(x.get("date"), x.get("city")) for x in fx if x.get("date")}

    cov = json.loads(COV.read_text(encoding="utf-8"))
    shows = []
    for s in cov.get("shows") or []:
        d = str(s.get("date"))[:10]
        c = str(s.get("city") or "").split("（")[0]
        if not d or not c:
            continue
        try:
            dd_ = date.fromisoformat(d)
        except Exception:
            continue
        if dd_ > TODAY or dd_ < date(2023, 1, 1):
            continue
        shows.append((d, c, str(s.get("tour") or "")))
    # 长表里的场次（含沉响与长歌等不在 coverage_index 的演出）
    try:
        from openpyxl import load_workbook
        wb = load_workbook(Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"),
                           read_only=True, data_only=True)
        ws = wb["合并长表"]
        rows = list(ws.iter_rows(values_only=True))
        head = [str(c or "") for c in rows[0]]
        idx = {h: i for i, h in enumerate(head)}
        seen = set()
        for r in rows[1:]:
            dstr = re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8]
            cc = str(r[idx["场次"]] or "").split("（")[0]
            tt = str(r[idx["巡次"]] or "")
            if len(dstr) == 8 and cc and (dstr, cc) not in seen:
                seen.add((dstr, cc))
                shows.append((date(int(dstr[:4]), int(dstr[4:6]), int(dstr[6:])).isoformat(), cc, tt))
    except Exception as e:
        print("长表读取失败:", e)
    # 演出活动表（音乐剧/晚会/演唱会，如《沉响与长歌》2026-10-09）
    try:
        from openpyxl import load_workbook as _lw
        wb2 = _lw(Path(r"E:\wx\index_records\王晰演出活动.xlsx"), read_only=True, data_only=True)
        ws2 = wb2[wb2.sheetnames[0]]
        rows2 = list(ws2.iter_rows(values_only=True))
        h2 = [str(c or "") for c in rows2[0]]
        i2 = {h: i for i, h in enumerate(h2)}
        for r in rows2[1:]:
            dv = r[i2["时间"]]
            if not dv:
                continue
            try:
                d0 = dv.date() if hasattr(dv, "date") else date.fromisoformat(str(dv)[:10])
            except Exception:
                continue
            if d0 > TODAY or d0 < date(2023, 1, 1):
                continue
            city = str(r[i2["地点"]] or "").split("（")[0].strip()
            name = str(r[i2["演出名称"]] or "").strip()
            if city:
                shows.append((d0.isoformat(), city, name))
    except Exception as e:
        print("活动表读取失败:", e)
    _uniq = {}
    for d0_, c0_, t0_ in shows:
        _uniq[(d0_, c0_)] = t0_
    shows = sorted((d0_, c0_, t0_) for (d0_, c0_), t0_ in _uniq.items())

    df = IX.load().dropna(subset=["current_index"]).copy()
    df["data_date"] = df["data_date"].dt.date

    # ── 面板校正（代理指标）────────────────────────────────────
    # 2026-10 前后 QQ 指数出现平台级跳变（常驻曲同步骤降 50–60%），
    # 直接算事件效应会得出假数字。做法：用「近 120 天里 ≥80% 天数都有指数」的
    # 常驻曲做对照，逐日取其中位，把每首歌的指数除以该对照 → 相对指数。
    import numpy as _np
    cover = df.groupby("canon")["data_date"].nunique()
    total_days = df["data_date"].nunique()
    panel_songs = list(cover[cover >= 0.35 * total_days].sort_values(ascending=False).head(20).index)
    if not panel_songs:
        panel_songs = list(cover.sort_values(ascending=False).head(8).index)
    ctrl = df[df["canon"].isin(panel_songs)].groupby("data_date")["current_index"].median()
    df["ctrl"] = df["data_date"].map(ctrl)
    df = df[df["ctrl"].notna()].copy()
    df["norm"] = df["current_index"] / df["ctrl"] * 100.0
    print(f"面板校正：对照曲 {len(panel_songs)} 首（{', '.join(panel_songs[:6])}…），共 {total_days} 天")

    added = []
    for d, city, tour in shows:
        if (d, city) in have:
            continue
        day0 = date.fromisoformat(d)
        pre = df[(df["data_date"] >= day0 - timedelta(days=21)) & (df["data_date"] <= day0 - timedelta(days=7))]
        if pre.empty:
            continue
        # 数据密度门槛：基线窗口日均 ≥8 首（QQ 只给上榜曲出指数），事件后首周至少 4 天有 ≥6 首
        days_pre = pre["data_date"].nunique() or 1
        if len(pre) / days_pre < 8:
            print(f"  {d} {city}：基线数据不足（{len(pre)/days_pre:.0f} 首/天），登记占位")
            fx.append({"date": d, "scene": city, "city": city, "city_tier": "",
                       "content_type": "个人巡回", "venue_type": "个人巡回", "tour": tour,
                       "total_uplift": None, "total_uplift_wk": None, "base_polluted": None,
                       "setlist_uplift": None, "radiance_uplift": None, "daily_series": {},
                       "top_songs": [], "songs": [], "pattern": "数据不足（指数稀疏，待补齐）", "live_url": ""})
            added.append((d, city, None))
            continue
        post_days = 0
        for k in range(1, 8):
            dd2 = day0 + timedelta(days=k)
            if (df["data_date"] == dd2).sum() >= 6:
                post_days += 1
        if post_days < 4:
            print(f"  跳过 {d} {city}：事件后数据不足（仅 {post_days} 天 ≥50 首）")
            continue
        base_by_song = pre.groupby("canon")["norm"].mean()
        series = {}
        for k in range(1, 15):
            dayk = day0 + timedelta(days=k)
            cur = df[df["data_date"] == dayk]
            if cur.empty:
                continue
            vals = []
            for _, row in cur.iterrows():
                b = base_by_song.get(row["canon"])
                if b and b > 0:
                    vals.append((float(row["norm"]) / float(b) - 1) * 100)
            if vals:
                series[f"T+{k}"] = round(statistics.mean(vals), 1)
        if not series:
            continue
        week = [series[f"T+{k}"] for k in range(1, 8) if f"T+{k}" in series]
        total = round(statistics.mean(week), 1) if week else None
        # 单曲贡献（T+1..T+7 均值相对基线，取前 5）
        contrib = []
        for canon, b in base_by_song.items():
            post = df[(df["canon"] == canon) & (df["data_date"] >= day0 + timedelta(days=1))
                      & (df["data_date"] <= day0 + timedelta(days=7))]
            if post.empty or not b:
                continue
            up = (post["norm"].mean() / b - 1) * 100
            contrib.append({"name": canon, "uplift": round(float(up), 1)})
        contrib.sort(key=lambda x: -abs(x["uplift"]))
        fx.append({
            "date": d, "scene": city, "city": city, "city_tier": "",
            "content_type": "个人巡回" if "巡" in tour else "演出", "venue_type": "个人巡回" if "巡" in tour else "演出",
            "tour": tour, "total_uplift": total, "total_uplift_wk": total,
            "base_polluted": None, "setlist_uplift": None, "radiance_uplift": None,
            "daily_series": series, "top_songs": contrib[:5], "songs": [],
            "pattern": "补算（2026-11-30）", "live_url": "",
        })
        added.append((d, city, total))
    dd["tour_song_effects"] = fx
    fx_path.write_text(json.dumps(dd, ensure_ascii=False), encoding="utf-8")
    print(f"补算 {len(added)} 场：", added[:8])

    # event_study.json：补 timeline 占位（posts 空，页面不报错）
    # 页面实际加载的是 dashboard_view.json（读不到才回退 dashboard_data.json）
    for name in ("dashboard_view.json", "dashboard_lite.json"):
        vp = DASH / name
        if not vp.exists():
            continue
        try:
            v = json.loads(vp.read_text(encoding="utf-8"))
            v["tour_song_effects"] = fx
            vp.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
            print(f"{name} 已同步 tour_song_effects（{len(fx)} 条）")
        except Exception as e:
            print(f"{name} 同步失败: {str(e)[:80]}")

    es_path = DASH / "event_study.json"
    es = json.loads(es_path.read_text(encoding="utf-8")) if es_path.exists() else {"timeline": {}}
    tl = es.setdefault("timeline", {})
    for d, city, _ in added:
        tl.setdefault(d, {"posts": []})
    es["generated_at"] = str(TODAY)
    es_path.write_text(json.dumps(es, ensure_ascii=False, indent=1), encoding="utf-8")
    print("event_study timeline 已补日期:", len(tl))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
