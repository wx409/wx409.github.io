#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_today.py —— 今天页：只呈现已核演出事实与公开材料索引（非声学日记）。

旧版每日旧声学读数/最低稳定音小作文已停止：不得把旧声学数据改写成当前能力，
不写 E 本地归档，不访问音源；今日页仅使用歌单单一事实源 data/setlists.json
的登记日期、城市、场馆与曲目数等可核事实。
"""
from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "today.html"
JSONOUT = DATA / "today.json"
SITE = "https://wx409.github.io"


def esc(s) -> str:
    return html.escape(str(s or ""))


def load(p: Path, fb=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return fb if fb is not None else {}


def recent_shows(limit: int = 8):
    raw = (load(DATA / "setlists.json", {}) or {}).get("setlists") or {}
    rows = []
    for d, v in raw.items():
        if not isinstance(v, dict):
            continue
        songs = [x.get("title") if isinstance(x, dict) else x for x in (v.get("songs") or [])]
        songs = [x for x in songs if x]
        rows.append({"date": str(d), "city": v.get("city") or "", "tour": v.get("tour") or "",
                     "venue": v.get("venue") or "", "songs": len(songs)})
    rows.sort(key=lambda x: x["date"], reverse=True)
    return rows[:limit]


def main() -> int:
    today = date.today().isoformat()
    shows = recent_shows()
    lis = "".join(
        f'<li><b>{esc(x["date"])}</b> · {esc(x["tour"] or "演出")} · {esc(x["city"])}'
        + (f' · {esc(x["venue"])}' if x["venue"] else "")
        + f'：登记歌单 <b>{x["songs"]}</b> 首</li>'
        for x in shows)
    raw_html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>今天，听王晰听到什么｜王晰数字档案</title>
<meta name="description" content="已核演出时间与歌单索引：仅列巡演歌单登记的演出日期、城市、场馆与曲目数；旧版声学测量结果停止现行引用，现行声学仅见 acoustic-v1.html。">
<meta name="robots" content="index, follow"><meta name="llms" content="1"><link rel="canonical" href="{SITE}/today.html">
<link rel="alternate" type="application/atom+xml" title="王晰数字档案 Atom Feed" href="{SITE}/feed.xml">
<style>body{{margin:0;background:#faf9f7;color:#1f2328;font:17px/1.9 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}}
main{{max-width:760px;margin:0 auto;padding:30px 22px 70px}}h1{{font-size:29px;line-height:1.35;margin:6px 0 4px}}
.meta{{color:#8a8175;font-size:13px}}.sub{{color:#777;font-size:13.5px}}a{{color:#a8323d;text-decoration:none}}
.notice{{background:#fff;border:1px solid #e6e2dc;border-radius:10px;padding:12px 16px;margin:14px 0;font-size:14px}}
li{{margin:7px 0}}</style></head><body>
<!-- NAV_START --><!-- NAV_END -->
<main>
<h1>今天，听王晰听到什么</h1>
<p class="meta">{today} ｜ 已核演出事实与公开材料索引（非声学日记）</p>
<div class="notice">本页只呈现可核事实：演出日期、城市、场馆与登记歌单曲目数；不生成旧声学日记，不把旧测量结果写成现行能力。</div>
<h2>近期已登记演出（歌单单一事实源）</h2>
<ul>{lis or '<li>暂无已登记演出。</li>'}</ul>
<p class="sub">数据源：<a href="/live/setlists.html">巡演歌单单一事实源</a>（<code>data/setlists.json</code>）；仅含已登记日期与歌单。</p>
<p class="sub">旧版声学测量结果已停止现行引用，现行唯一推荐口径见 <a href="/acoustic-v1.html">《王晰声学数据可用版 v1.0（严格限用版）》</a>；公开观众材料见 <a href="/live-reviews.html">现场实录</a> 与 <a href="/voices.html">听众之声</a>。</p>
</main>
<!-- FOOTER_NAV_START --><!-- FOOTER_NAV_END -->
<script>window.__ANALYTICS__={{site:"wx409"}};</script>
<script src="/assets/analytics.js" defer></script>
</body></html>
"""
    # 单一导航事实源注入顶部导航/底部索引（不改变正文事实）。
    try:
        import sys
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import build_nav
        res = build_nav.update_page(OUT.resolve(), raw_html)
        page = res[0] if isinstance(res, tuple) else res
    except Exception:
        page = raw_html
    OUT.write_text(page, encoding="utf-8")
    summary = {"date": today, "facts_source": "data/setlists.json", "recent_shows_listed": len(shows),
               "acoustic_readings": "retired_not_published", "updated_at": today}
    JSONOUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"today {today}｜已核近期演出 {len(shows)} 条（仅歌单事实；旧声学读数不发布）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
