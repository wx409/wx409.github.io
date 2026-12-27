#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按作品查版本入口（preferred + 来源行 + 指数峰值 + 变体待核）

数据：
  data/graph/song_registry.json   work / preferred_mid / preferred_reason
  dashboard/dashboard_data.json   A 的 per-mid song_index（唯一数字来源）

纪律（2026-12-13 用户确认）：
  1. 数字只从 A 的 per-mid 序列取；**绝不读 songs_meta.peak**。
  2. preferred 无数据 → 显示「—」，不显示 0。
  3. 来源行永远显示，不因“是原版”省略。
  4. 变体未判 → 卡片加一行“该名称下有 N 个版本，与「…」归属待核”。

用法：
  python -X utf8 project_b/build_works_registry_page.py
"""
from __future__ import annotations

import html
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "data" / "graph" / "song_registry.json"
from operational_raw import raw_path
DASH = raw_path("dashboard", ROOT)
SS = ROOT / "data" / "songs_shows_index.json"
OUT = ROOT / "works-registry.html"
SITE = "https://wx409.github.io"


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def fmt(n) -> str:
    try:
        return f"{int(round(float(n))):,}"
    except Exception:
        return "—"


def main() -> int:
    reg = json.loads(REG.read_text(encoding="utf-8"))
    dash = json.loads(DASH.read_text(encoding="utf-8"))
    # A 的唯一数字源：song_index 的 per-mid peak；不使用 songs_meta
    a_idx = {x.get("uid"): x for x in (dash.get("song_index") or []) if isinstance(x, dict)}
    # songs_shows_index 的 work_id：把“版本入口”接到“全部现场”
    shows_by_work = defaultdict(set)
    titles_by_work = defaultdict(list)
    try:
        ss = json.loads(SS.read_text(encoding="utf-8"))
        for s in ss.get("songs") or []:
            for wid in (s.get("work_ids") or ([s.get("work_id")] if s.get("work_id") else [])):
                if wid:
                    shows_by_work[wid].update(r["date"] for r in s["shows"])
                    titles_by_work[wid].append(s.get("title"))
    except Exception:
        pass

    import sys
    sys.path.insert(0, str(ROOT / "project_b"))
    from song_names import norm as sn

    works = [w for w in reg.get("works", []) if w.get("kind") == "song"]
    by_norm = defaultdict(list)
    for w in works:
        by_norm[sn(w.get("base_name"))].append(w.get("base_name"))

    cards = []
    with_data = 0
    for w in works:
        mid = str(w.get("preferred_mid") or "")
        row = a_idx.get(f"L:{mid}") if mid else None
        peak = (row or {}).get("peak")
        has_data = peak is not None and float(peak) > 0
        if has_data:
            with_data += 1
        others = [x for x in by_norm.get(sn(w.get("base_name")), []) if x != w.get("base_name")]
        variant = ""
        if int(w.get("version_count") or 0) > 1 or others:
            variant = f"该名称下有 {w.get('version_count')} 个版本"
            if others:
                variant += "；与「" + " / ".join(sorted(others)) + "」的归属关系待核"
            else:
                variant += "；版本归属关系待核"
        cards.append({
            "name": w.get("base_name"),
            "work_id": w.get("work_id"),
            "shows": len(shows_by_work[w.get("work_id")]),
            "n": int(w.get("version_count") or 0),
            "mid": mid,
            "peak": peak if has_data else None,
            "preferred_name": w.get("preferred_name"),
            "performers": w.get("preferred_performers"),
            "kind": w.get("preferred_version_kind"),
            "reason": w.get("preferred_reason"),
            "variant": variant,
        })

    cards.sort(key=lambda x: (-(float(x["peak"]) if x["peak"] else -1), str(x["name"])))
    tracked_n = sum(1 for w in works if w.get("source_id") == "xlsx_tracking")
    archive_n = sum(1 for w in works if w.get("source_id") == "song_archive")
    live_n = sum(1 for w in works if w.get("source_id") == "live_only")

    card_html = []
    for c in cards:
        num = fmt(c["peak"]) if c["peak"] else "—"
        if c["preferred_name"]:
            source = f"该值来自：{c['preferred_name']}｜{c['performers']}｜{c['kind']}"
        else:
            source = f"该值来自：{c['kind']}（无 QQ mid）｜{c['performers']}"
        if not c["peak"]:
            source += "｜该版本暂无指数数据"
        variant = f'<div class="variant">{esc(c["variant"])}</div>' if c["variant"] else ""
        shows = (f'<div class="shows"><a href="songs-shows.html">歌单收录 {c["shows"]} 场 →</a></div>'
                 if c["shows"] else "")
        badge = f"{c['n']} 版" if c["n"] else "档案"
        card_html.append(
            f'<article class="card" data-name="{esc(c["name"])}">'
            f'<h3>{esc(c["name"])} <span class="badge">{badge}</span></h3>'
            f'<div class="num">指数峰值 <b>{num}</b></div>'
            f'<div class="src">{esc(source)}</div>'
            f'{variant}{shows}'
            f'<div class="why">preferred 理由：{esc(c["reason"])}</div>'
            '</article>'
        )

    ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "王晰作品版本入口（preferred 版本 + 指数峰值）",
        "description": "按作品列出 preferred 版本、per-mid 指数峰值与来源行；无数据显示「—」。",
        "url": SITE + "/works-registry.html",
        "creator": {"@type": "Organization", "name": "王晰 GEO 数字档案站"},
        "variableMeasured": ["作品", "preferred 版本", "指数峰值", "版本归属"],
        "license": SITE + "/about.html",
    }, ensure_ascii=False, indent=2)

    body = f'''<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta name="robots" content="index, follow">
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>王晰作品版本入口 | preferred 版本与指数峰值</title>
<meta name="description" content="按作品查王晰的 preferred 版本、per-mid 指数峰值与来源行；无数据显示「—」，多版本归属未判的单独标注。">
<link rel="canonical" href="{SITE}/works-registry.html">
<script type="application/ld+json">
{ld}
</script>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;line-height:1.75;max-width:1100px;margin:0 auto;padding:20px;color:#2b2320;background:#faf6ef}}
h1{{border-bottom:3px solid #c41e3a;padding-bottom:10px}}
.sub{{color:#6b6b6b;font-size:13.5px}}
.tools{{margin:14px 0}}
.tools input{{width:100%;box-sizing:border-box;padding:10px 14px;border:1px solid #d8cfc0;border-radius:8px;font-size:14px;background:#fffdf8}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:14px}}
.card{{background:#fffdf8;border:1px solid #e6d9c4;border-radius:10px;padding:12px 14px}}
.card h3{{margin:0 0 6px;font-size:16px;color:#2b2320}}
.badge{{font-size:11px;color:#8a6d3b;background:#f3ead6;border-radius:999px;padding:1px 7px;font-weight:400}}
.num{{font-size:14px;color:#444;margin:2px 0 4px}}
.num b{{font-size:18px;color:#a8323d}}
.src{{font-size:12px;color:#7a6a55;margin:2px 0}}
.variant{{font-size:12px;color:#b26a00;background:#fff7e6;border-left:3px solid #e0a800;padding:3px 7px;margin:5px 0}}
.shows{{font-size:12px;margin:5px 0}}
.shows a{{color:#c41e3a;text-decoration:none;font-weight:600}}
.why{{font-size:11.5px;color:#999;margin-top:4px}}
.foot{{font-size:12px;color:#888;border-top:1px solid #e6d9c4;margin-top:22px;padding-top:10px}}
</style></head>
<body>
<h1>王晰作品版本入口</h1>
<p class="sub">{len(works)} 个作品（{tracked_n} 有指数追踪 + {archive_n} 巡演档案 + {live_n} 仅现场）｜有 per-mid 指数数据 {with_data} 个｜无数据显示「—」</p>
<div class="tools"><input id="q" placeholder="搜作品名…（例如 黎明前的黑暗 / Crystal）"></div>
<div class="grid" id="grid">
{chr(10).join(card_html)}
</div>
<p class="foot">口径：preferred_mid 只决定“选哪一条”；数字来自 <code>dashboard_data.song_index</code> 的同一 mid，不读 <code>songs_meta.peak</code>。
无数据的版本显示「—」，不显示 0。多版本/同名变体尚未人工判定的，标“归属待核”。
档案/仅现场作品没有 QQ mid，来源行标明 <code>song_archive</code>/<code>live_only</code>，不计入 361 个“有指数追踪”作品。</p>
<script>
(function(){{
  var q=document.getElementById('q');
  var cards=[].slice.call(document.querySelectorAll('.card'));
  q.addEventListener('input',function(){{
    var v=q.value.trim().toLowerCase();
    cards.forEach(function(c){{ c.style.display = (!v || c.dataset.name.toLowerCase().indexOf(v)>=0) ? '' : 'none'; }});
  }});
}})();
</script>
</body></html>'''
    OUT.write_text(body, encoding="utf-8")
    print(f"[OK] {OUT}｜works {len(works)}｜with_data {with_data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
