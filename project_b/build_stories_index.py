#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_stories_index.py —— 生成 stories/index.html（场次故事目录页）

目的：55 篇 story-*.html 之前只能靠 sitemap 被发现（Bing 14 篇从未抓取）。
建一个中心页 + 全量内链 + 加入 sitemap，抓取路径从「sitemap 队尾」变成「首页 2 跳」。

做法：
  1 扫 stories/story-*.html，读 <title> 与 description
  2 从 description 里解析「巡次 · 日期 · 城市」
  3 按日期倒序生成目录（带搜索框，纯前端过滤）
  4 同步 sitemap.xml：加入 stories/index.html 并刷新 lastmod
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORIES = ROOT / "stories"
SITE = "https://wx409.github.io"


def parse(p: Path):
    h = p.read_text(encoding="utf-8", errors="ignore")
    t = re.search(r"<title>(.*?)</title>", h, re.S)
    d = re.search(r'name="description"\s+content="([^"]*)"', h, re.I)
    title = re.sub(r"\s+", " ", t.group(1)).strip() if t else p.stem
    desc = re.sub(r"\s+", " ", d.group(1)).strip() if d else ""
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", title + desc + p.stem)
    d8 = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    tour = ""
    mt = re.match(r"(\S+?)·", title)
    if mt:
        tour = mt.group(1)
    city = ""
    mc = re.search(r"·\s*([^·\s｜]+)\s*20\d{2}", title) or re.search(r"城市\s*([^\s。；]+)", desc)
    if mc:
        city = mc.group(1).strip()
    return {"file": p.name, "title": title, "desc": desc, "date": d8, "tour": tour, "city": city}


def main() -> int:
    items = [parse(p) for p in sorted(STORIES.glob("story-*.html"))]
    items = [x for x in items if x["date"]]
    items.sort(key=lambda x: x["date"], reverse=True)
    today = date.today().isoformat()

    rows = []
    for x in items:
        desc = x["desc"]
        if len(desc) > 96:
            desc = desc[:94] + "…"
        rows.append(
            f'<tr data-k="{x["title"]}{x["city"]}{x["date"]}">'
            f'<td class="d">{x["date"]}</td>'
            f'<td class="t"><a href="/stories/{x["file"]}">{x["title"]}</a>'
            f'<div class="x">{desc}</div></td>'
            f'<td class="c">{x["tour"]}</td><td class="c">{x["city"]}</td></tr>'
        )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>场次故事目录｜{len(items)} 场演出逐场记录｜王晰数字档案</title>
<meta name="description" content="按日期排列的 {len(items)} 场演出逐场记录：每场登记歌单曲目数、城市、可核观众文本反馈、公开视频与官方/媒体记录，并链接到该场的三幕故事页。可直接按城市或演出检索。">
<link rel="canonical" href="{SITE}/stories/">
<link rel="alternate" type="application/atom+xml" title="王晰数字档案 Atom Feed" href="{SITE}/feed.xml">
<style>
:root{{--red:#c41e3a;--ink:#222;--mute:#777;--line:#eee}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:var(--ink);line-height:1.7}}
.wrap{{max-width:1000px;margin:0 auto;padding:28px 18px 60px}}
h1{{font-size:26px;margin:0 0 6px}}
.sub{{color:var(--mute);font-size:13.5px;margin:0 0 18px}}
input{{width:100%;max-width:360px;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px}}
table{{width:100%;border-collapse:collapse;margin-top:16px;font-size:14px}}
th{{text-align:left;border-bottom:2px solid var(--line);padding:8px 6px;color:var(--mute);font-weight:600;font-size:12.5px}}
td{{border-bottom:1px solid var(--line);padding:10px 6px;vertical-align:top}}
td.d{{white-space:nowrap;color:var(--mute);font-variant-numeric:tabular-nums}}
td.c{{white-space:nowrap;color:var(--mute)}}
a{{color:var(--red);text-decoration:none}}
a:hover{{text-decoration:underline}}
.x{{color:var(--mute);font-size:12.5px;margin-top:2px}}
.note{{margin-top:22px;font-size:12.5px;color:var(--mute)}}
</style>
</head>
<body>
<div class="wrap">
<h1>场次故事目录</h1>
<p class="sub">共 {len(items)} 场演出，按日期倒序。每场都有独立的“三幕故事”页：可核演出信息 → 登记歌单 → 公开观众材料。</p>
<input id="q" placeholder="输入城市、年份或巡次过滤，例如 北京 / 2023 / 五巡">
<table id="tbl">
<thead><tr><th>日期</th><th>场次</th><th>巡次</th><th>城市</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody>
</table>
<p class="note">口径：曲目数取自巡演歌单长表；可核观众文本反馈、公开视频与官方/媒体记录分别标注、不混算；“公开材料”不等于独立声学测量。索引页只做导航，不重复正文，避免与故事页重复内容。</p>
</div>
<script>
(function(){{
  var q=document.getElementById('q'), tbl=document.getElementById('tbl');
  q.addEventListener('input', function(){{
    var v=q.value.trim().toLowerCase();
    Array.prototype.forEach.call(tbl.tBodies[0].rows, function(tr){{
      tr.style.display = (!v || tr.dataset.k.toLowerCase().indexOf(v)>=0) ? '' : 'none';
    }});
  }});
}})();
</script>
</body>
</html>
"""
    out = STORIES / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"写出 {out.relative_to(ROOT)}（{len(items)} 场）")

    # sitemap：加入或更新 stories/index.html
    sm = ROOT / "sitemap.xml"
    xml = sm.read_text(encoding="utf-8")
    loc = f"{SITE}/stories/"
    if loc in xml:
        xml = re.sub(r"(<loc>" + re.escape(loc) + r"</loc><lastmod>)[^<]*(</lastmod>)",
                     rf"\g<1>{today}\g<2>", xml)
    else:
        entry = f'<url><loc>{loc}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq></url>'
        xml = xml.replace("</urlset>", entry + "</urlset>")
    sm.write_text(xml, encoding="utf-8")
    print("sitemap 已更新")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
