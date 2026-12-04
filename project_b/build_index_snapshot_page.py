#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_index_snapshot_page.py —— 把每日 QQ 指数快照做成独立页面（大屏同风格）

为什么单独一页：`dashboard/index.html` 由生成器重建，往里加区块会被覆盖；
这一页只读 `data/qq_index_live.json`，不会被重建影响。

输出：dashboard/index-snapshot.html
用法：python -X utf8 project_b/build_index_snapshot_page.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
SNAP = ROOT / "data" / "qq_index_live.json"
OUT = ROOT / "dashboard" / "index-snapshot.html"


def main() -> int:
    rows = []
    if SNAP.exists():
        rows = json.loads(SNAP.read_text(encoding="utf-8"))
    # 同时收听峰值（来自每日采集表的 listeners 列）
    peak = {}
    try:
        import pandas as pd
        from pathlib import Path as _P
        raw = _P(r"E:\wx\index_records\raw_archive\raw_latest.xlsx")
        df = pd.read_excel(raw, usecols=["song_name", "listeners", "data_date"])
        df = df.dropna(subset=["listeners"])
        for name, g in df.groupby("song_name"):
            i = g["listeners"].idxmax()
            peak[str(name)] = (int(g.loc[i, "listeners"]), str(g.loc[i, "data_date"])[:10])
    except Exception as e:
        print("收听峰值读取失败:", str(e)[:80])
    rows = [r for r in rows if isinstance(r.get("index"), (int, float))]
    rows.sort(key=lambda r: (r.get("rank") or 10**9))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    body = []
    for i, r in enumerate(rows, 1):
        song = r.get("song") or r.get("queried_name") or ""
        idx = int(r.get("index") or 0)
        rank = int(r.get("rank")) if r.get("rank") else "—"
        yidx = int(r.get("yesterday_index")) if r.get("yesterday_index") else "—"
        lsn = int(r.get("listeners_now")) if r.get("listeners_now") else "—"
        hist = str(r.get("history") or "").strip() or "—"
        pk = peak.get(song) if song in peak else None
        pkv = f"{pk[0]}（{pk[1]}）" if pk else "—"
        body.append(
            "<tr>"
            f"<td>{i}</td>"
            f"<td class='s'>{song}</td>"
            f"<td class='n'>{idx}</td>"
            f"<td class='n'>{rank}</td>"
            f"<td class='n'>{yidx}</td>"
            f"<td class='n'>{lsn}</td>"
            f"<td class='n'>{pkv}</td>"
            f"<td class='hist'>{hist}</td>"
            "</tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QQ 音乐指数每日快照｜有指数的曲目｜王晰数字档案</title>
<meta name="description" content="每日 19:30 抓取 QQ 音乐「音乐指数」页面：只收录 QQ 给出指数的曲目，显示指数值、全站排名、昨日指数与涨跌幅。未上榜曲目在页面显示「暂不支持音乐指数」，本页不收录。">
<link rel="canonical" href="https://wx409.github.io/dashboard/index-snapshot.html">
<style>
body{{margin:0;background:#0d1230;color:#dbe3f0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.7}}
.wrap{{max-width:1000px;margin:0 auto;padding:28px 18px 60px}}
h1{{font-size:24px;margin:0 0 6px;color:#fff}}
.sub{{color:#8c98b0;font-size:13px;margin:0 0 16px}}
.badge{{display:inline-block;background:rgba(0,210,255,.12);border:1px solid rgba(0,210,255,.35);color:#5bc2e7;border-radius:999px;padding:3px 10px;font-size:12px;margin-right:8px}}
table{{width:100%;border-collapse:collapse;margin-top:14px;font-size:14px}}
th{{text-align:left;color:#8c98b0;font-size:12px;font-weight:600;border-bottom:1px solid #2a3358;padding:8px 6px}}
td{{border-bottom:1px solid #1c2342;padding:9px 6px}}
td.hist{{max-width:260px;font-size:12px;color:#8c98b0}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
td.s{{color:#fff}}
td.up{{color:#6fbf8f}} td.down{{color:#e06c75}}
.note{{margin-top:18px;font-size:12.5px;color:#8c98b0}}
a{{color:#5bc2e7}}
</style>
</head>
<body>
<div class="wrap">
<h1>QQ 音乐指数 · 每日快照</h1>
<p class="sub"><span class="badge">更新 {now}</span><span class="badge">有指数 {len(rows)} 首</span>
每日 19:30 抓取，数据来自 QQ 音乐指数页（页面渲染后读取）。</p>
<table>
<thead><tr><th>#</th><th>曲目</th><th style="text-align:right">指数</th><th style="text-align:right">全站排名</th><th style="text-align:right">昨日音乐指数</th><th style="text-align:right">当前收听</th><th style="text-align:right">历史峰值（日期）</th><th style="text-align:right">历史成绩</th></tr></thead>
<tbody>{''.join(body) if body else '<tr><td colspan="6" style="color:#8c98b0">本轮无数据</td></tr>'}</tbody>
</table>
<p class="note">口径：只收录 QQ 音乐给出指数的曲目（未上榜曲目页面显示「本歌曲暂不支持音乐指数」，故无数据）。
指数为 QQ 音乐单一平台公开指标，不等于全网热度；历史逐日值见 <code>data/qq_index_live_history.jsonl</code>。
返回 <a href="/dashboard/">数据大屏</a>。</p>
</div>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print(f"写出 {OUT}（{len(rows)} 首）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
