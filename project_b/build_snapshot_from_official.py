#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_snapshot_from_official.py —— 用官方每日采集表生成「今日指数快照」

数据源（用户指定）：
  E:\\wx\\指数数据库\\增补数据库2025.2.22-\\2026.11.30.xlsx
  列：歌曲名称/演唱者/昨日音乐指数/昨日全站排名/音乐指数/全站排名/当前收听人数/链接（含 mid）

为什么改成读这张表：
  · 这是采集端当天的最终表，**有指数的歌一首不落**（12-01 共 14 首）
  · 之前用 Playwright 按 songs_meta 的 mid 抓，会漏版本（合唱版/Live 版 mid 不同）

输出：data/qq_index_live.json
  {song, singer, mid, index, rank, yesterday_index, yesterday_rank, listeners_now, date, source}
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\wx409.github.io")
XLSX_DIR = Path(r"E:\wx\指数数据库\增补数据库2025.2.22-")


def newest_table() -> Path | None:
    """目录里按文件名日期取最新一张（形如 2026.12.01.xlsx）。"""
    files = []
    for p in XLSX_DIR.glob("*.xlsx"):
        m = re.match(r"^(\d{4})\.(\d{2})\.(\d{2})\.xlsx$", p.name)
        if m:
            files.append((m.group(1) + m.group(2) + m.group(3), p))
    if not files:
        return None
    return sorted(files)[-1][1]
OUT = ROOT / "data" / "qq_index_live.json"
HIST = ROOT / "data" / "qq_index_live_history.jsonl"


def num(v):
    if pd.isna(v):
        return None
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except Exception:
        return None


def main() -> int:
    XLSX = newest_table()
    if XLSX is None:
        print("目录里没有日期命名的官方表")
        return 1
    tables = sorted([f for f in XLSX_DIR.glob("*.xlsx") if re.match(r"^\d{4}\.\d{2}\.\d{2}\.xlsx$", f.name)])
    df = pd.read_excel(XLSX)
    df = df[df["音乐指数"].notna()].copy()
    stale_days = 0
    # 回退：最新表若是空的（采集器当天还没落表/指数未发布），往前找最近的有效表，最多 3 天
    while df.empty and stale_days < 3:
        tables = [x for x in tables if x.name != XLSX.name]
        if not tables:
            break
        XLSX = tables[-1]
        stale_days += 1
        df = pd.read_excel(XLSX)
        df = df[df["音乐指数"].notna()].copy()
        print(f"回退到 {XLSX.name}（有指数 {len(df)} 行）")
    if df.empty:
        print("最近 3 天的官方表都没有带指数的行")
        return 1

    day = XLSX.stem.replace(".", "-")
    rows = []
    for _, r in df.iterrows():
        link = str(r.get("链接") or "")
        m = re.search(r"mid=([0-9A-Za-z]+)", link)
        rows.append({
            "song": str(r.get("歌曲名称") or "").strip(),
            "singer": str(r.get("演唱者") or "").strip(),
            "mid": m.group(1) if m else "",
            "index": num(r.get("音乐指数")),
            "rank": num(r.get("全站排名")),
            "yesterday_index": num(r.get("昨日音乐指数")),
            "yesterday_rank": num(r.get("昨日全站排名")),
            "listeners_now": num(r.get("当前收听人数")),
            "history": (str(r.get("历史成绩")).replace("\n", "；").strip()
                        if pd.notna(r.get("历史成绩")) else ""),
            "date": day,
            "stale_days": stale_days,
            "source": "官方每日采集表（E:\\wx\\指数数据库）",
        })
    # 历史同时收听峰值（raw_latest 的 listeners 列）
    try:
        import pandas as _pd
        _raw = _pd.read_excel(Path(r"E:\wx\index_records\raw_archive\raw_latest.xlsx"),
                              usecols=["song_name", "listeners", "data_date"]).dropna(subset=["listeners"])
        _pk = {}
        for _n, _g in _raw.groupby("song_name"):
            _i = _g["listeners"].idxmax()
            _pk[str(_n)] = (int(_g.loc[_i, "listeners"]), str(_g.loc[_i, "data_date"])[:10])
        for x in rows:
            if x["song"] in _pk:
                x["listeners_peak"], x["listeners_peak_day"] = _pk[x["song"]]
    except Exception as e:
        print("收听峰值读取失败:", str(e)[:80])
    rows = [x for x in rows if x["index"] is not None]
    rows.sort(key=lambda x: x.get("rank") or 10**9)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    with HIST.open("a", encoding="utf-8") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")

    if stale_days:
        try:
            import subprocess, sys as _s
            _s.run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "notify.py"),
                    "指数快照：今日官方表尚未落表",
                    f"最新有效表为 {day}（{len(rows)} 首有指数），已回退 {stale_days} 天。通常采集器 23:55 落表、00:10 补抓后恢复正常。"],
                   cwd=str(ROOT), capture_output=True)
        except Exception:
            pass
    print(f"官方表 {len(df)} 行有指数 → 写出 {len(rows)} 首（日期 {day}）")
    for x in rows[:10]:
        print(f"  {x['song'][:16]:18} 指数 {int(x['index']):>5} 排名 {int(x['rank']) if x['rank'] else '—':>6} "
              f"昨日 {int(x['yesterday_index']) if x['yesterday_index'] else '—':>5} 收听 {int(x['listeners_now']) if x['listeners_now'] else '—'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
