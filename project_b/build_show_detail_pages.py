#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_show_detail_pages.py —— 为一至六巡每一场生成单场详情页（/live/<slug>.html）

数据源：
  E:\\wx\\index_records\\历次巡演歌单\\王晰巡演歌单长表_单一事实源.xlsx（合并长表）
  列：巡次 / 日期 / 场次 / 场次内序号 / 曲目 / 备注 / 数据层归一名 / 来源 / 状态

产出：
  live/t{n}-{city}-{YYYYMMDD}.html  每场一页：基本信息 + 完整歌单 + 来源 + 返回目录
  每页带 <meta name="live-date|live-city|live-venue|live-tour">，
  generate_tour_index.py 扫描这些 meta 后即可在 /live/ 目录页给出「完整实录 →」链接。

幂等：同一场次重复运行会覆盖同名文件；已有人工精修页（有 live-date 且文件名不是 t 开头）的日期会跳过。
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from relative_setlist_positions import rules, place

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "live"
SETLIST = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")
THEME = {"一巡": "Cherish珍晰", "二巡": "2020-2021 个人巡回", "三巡": "图景",
         "四巡": "肆益", "五巡": "吾", "六巡": "回"}
ORDER = ["一巡", "二巡", "三巡", "四巡", "五巡", "六巡"]
NUM = {k: i + 1 for i, k in enumerate(ORDER)}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def clean_city(scene: str) -> str:
    c = re.split(r"[（(]", str(scene))[0].strip()
    c = re.sub(r"\s+", "", c)
    for suf in ("收官", "首站", "首场", "返场", "加场"):
        if c.endswith(suf):
            c = c[: -len(suf)]
    return c


def existing_dates() -> dict:
    """扫 live/*.html 的 live-date → {date: filename}（用于跳过人工页）"""
    out = {}
    for f in LIVE.glob("*.html"):
        if f.name == "index.html":
            continue
        t = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'<meta name="live-date" content="([^"]*)"', t)
        if m:
            out[m.group(1)] = f.name
    return out


def page_html(date: str, scene: str, tour: str, rows: list[dict], filename: str, scene_notes: tuple[str, ...] = ()) -> str:
    num = NUM.get(tour, 0)
    theme = THEME.get(tour, "")
    city = clean_city(scene)
    title = f"王晰{num}巡「{theme}」{city}站（{date}）｜演出歌单与信息"
    tr = []
    for r in rows:
        tr.append(
            "<tr>"
            f"<td class='n'>{esc(r['no'])}</td>"
            f"<td>{esc(r['song'])}</td>"
            f"<td class='note'>{esc(r['note'])}</td>"
            "</tr>"
        )
    if date == "2021-01-10":
        tr.insert(9,"<tr data-event='break'><td colspan='3'>中场休息15分钟</td></tr>")
    if date == "2025-04-05":
        tr.insert(15,"<tr data-event='interaction'><td colspan='3'>生日特别环节</td></tr>")
    setlist_table = ("<table><thead><tr><th class='n'>#</th><th>曲目</th><th>备注</th></tr></thead><tbody>"
                     + "".join(tr) + "</tbody></table>") if tr else "<p class='sub'>歌单待补。</p>"
    scene_notes_html = "".join("<p data-event='scene-note' class='src'>场次备注："+esc(note)+"</p>" for note in scene_notes)
    sources = sorted({r["source"] for r in rows if r.get("source")})
    src = "、".join(sources) if sources else "本地巡演歌单长表"
    ld = {
        "@context": "https://schema.org",
        "@type": "MusicEvent",
        "name": f"王晰{num}巡「{theme}」{city}站",
        "startDate": date,
        "eventStatus": "https://schema.org/EventScheduled",
        "location": {"@type": "Place", "name": city, "address": city},
        "performer": {"@type": "Person", "name": "王晰"},
        "url": f"https://wx409.github.io/live/{filename}",
    }
    ld_json = json.dumps(ld, ensure_ascii=False, indent=1)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(f'王晰{num}巡「{theme}」{city}站（{date}）单场档案：演出信息、完整歌单、来源出处。')}">
<meta name="live-date" content="{esc(date)}">
<meta name="live-city" content="{esc(city)}">
<meta name="live-venue" content="">
<meta name="live-tour" content="{esc(tour + '「' + theme + '」')}">
<meta name="live-status" content="已结束">
<link rel="canonical" href="https://wx409.github.io/live/{esc(filename)}">
<script type="application/ld+json">
{ld_json}
</script>
<style>
body{{max-width:860px;margin:0 auto;padding:28px 18px 60px;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.8;color:#222}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:#777;font-size:13px;margin:0 0 18px}}
.meta{{display:flex;flex-wrap:wrap;gap:8px 18px;background:#fafafa;border:1px solid #eee;border-radius:10px;padding:12px 16px;font-size:14px;margin:14px 0 22px}}
.meta b{{color:#111}}
table{{width:100%;border-collapse:collapse;margin-top:10px;font-size:14px}}
th,td{{border-bottom:1px solid #eee;padding:8px 6px;text-align:left;vertical-align:top}}
th{{color:#555;font-size:12px;font-weight:600}}
td.n,th.n{{text-align:right;color:#888;width:46px}}
td.note{{color:#666;font-size:13px}}
.src{{color:#888;font-size:12.5px;margin-top:14px}}
a{{color:#c41e3a;text-decoration:none}}
</style>
</head>
<body>
<a href="/live/">← 演出详情目录</a>
<h1>王晰{num}巡「{esc(theme)}」· {esc(city)}站</h1>
<p class="sub">{esc(date)} ｜ {esc(tour)}「{esc(theme)}」 ｜ 本页由巡演歌单长表自动生成</p>
<div class="meta">
  <span><b>日期</b>：{esc(date)}</span>
  <span><b>城市</b>：{esc(city)}</span>
  <span><b>场次</b>：{esc(scene)}</span>
  <span><b>曲目数</b>：{len(rows)} {("条（保留原序号）" if date in ("2021-01-10","2025-04-05") else "首")}</span>
</div>
<h2>完整歌单</h2>
{setlist_table}
{scene_notes_html}<p class="src">歌单来源：{esc(src)}；口径：巡演歌单长表（单一事实源）。如发现错漏，以长表修订后重跑本页为准。</p>
</body>
</html>
"""


def main() -> int:
    if not SETLIST.exists():
        print("长表不存在", SETLIST)
        return 1
    df = pd.read_excel(SETLIST, sheet_name="合并长表")
    from setlist_source_review_guard import check as check_reviewed_source
    check_reviewed_source(df)
    # 已核南宁场次备注：源表空曲目且原文与备注严格对应，不构成第21首或确定互动时序。
    dates = pd.to_datetime(df["日期"], errors="coerce").dt.strftime("%Y-%m-%d")
    target = df[(dates == "2020-12-19") & (df["场次"] == "南宁")]
    scene_notes = {}
    if not target.empty:
        expected = "注：南宁站恰逢鼓手大为生日，全场合唱生日歌"
        notes = target[target["曲目"].isna() & (target["备注"] == "场次备注；"+expected)
                       & (target["数据层归一名"] == expected)]
        if len(notes) != 1:
            raise ValueError("南宁场次备注需核实，不能当作歌曲或遗漏")
        scene_notes[("2020-12-19", "南宁")] = (expected,)
    df = df[df["曲目"].notna() & (df["曲目"].astype(str).str.strip() != "")].copy()
    df["日期"] = pd.to_datetime(df["日期"]).dt.strftime("%Y-%m-%d")
    positions = rules(ROOT)
    skip = existing_dates()
    made = skipped = 0
    for (date, scene, tour), g in df.groupby(["日期", "场次", "巡次"]):
        tour = str(tour).strip()
        m = re.match(r"^(一巡|二巡|三巡|四巡|五巡|六巡)", tour)
        if not m:
            continue
        lun = m.group(1)
        g = g.sort_values("场次内序号")
        rows = [{
            "no": "待核" if pd.isna(r.get("场次内序号")) or r.get("场次内序号") == 0 else r.get("场次内序号"),
            "song": str(r.get("曲目") or "").strip(),
            "note": str(r.get("备注") or "").strip(),
            "source": str(r.get("来源") or "").strip(),
        } for i, (_, r) in enumerate(g.iterrows())]
        rows = place(rows, date, scene, positions, title="song", order="no")
        city = clean_city(scene)
        filename = f"t{NUM[lun]}-{city}-{date.replace('-', '')}.html"
        if date in skip and not skip[date].startswith("t"):
            skipped += 1  # 保护人工精修页
            continue
        (LIVE / filename).write_text(page_html(date, scene, lun, rows, filename, scene_notes.get((date, scene), ())), encoding="utf-8")
        made += 1
    print(f"生成 {made} 个单场详情页；跳过人工页 {skipped} 个 → {LIVE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
