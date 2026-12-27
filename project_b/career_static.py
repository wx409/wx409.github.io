"""Accessible server-rendered tour exhibition from the same verified VNEXT payload."""
import html
import re
from collections import defaultdict

def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)

def manifest_index(manifest):
    result = defaultdict(list)
    for row in manifest:
        link = str(row.get("link") or "")
        if not link.startswith("live/") or not link.endswith(".html") or len(link.split("/")) != 2 or any(x in link for x in ("\\\\", ":", "?", "#", "..")):
            continue
        result[(str(row.get("date")), str(row.get("city")))].append(link)
    return result

def render_tours(tours, manifest):
    idx = manifest_index(manifest)
    summary, groups = tours["summary"], tours["groups"]
    strip = "".join(f"<span>{esc(label)} <strong>{int(summary[key])}</strong> {unit}</span>" for label,key,unit in [
        ("有歌单记录","shows_all","场"),("六轮个人巡演","tour","场"),("签唱会","signing","场"),("其他演出","other","场"),("覆盖","cities","城")])
    nav = "".join(f'<a class="filter-btn" href="#tour-{esc(g["key"])}">{esc(g["key"])} · {g["count"]} 场</a>' for g in groups)
    levels={"official":"官方","official_external":"官方外链","verified":"已核","archive_index":"索引","single":"单源"}
    out=[]
    for n,g in enumerate(groups):
        key=g["key"]; tour=g["type"]=="tour"; complete=g["status"]=="已收官"
        if not tour and n and groups[n-1]["type"]=="tour":
            out.append('<h3 class="career-nontour-title">六巡之外：签唱会与其他有歌单演出</h3><p class="small">下面单列，不计入个人巡演场数。</p>')
        status="tag tag-red" if g["status"]=="进行中" else "tag"
        out.append(f'<section class="tour-group" id="tour-{esc(key)}" data-group="{esc(key)}" data-type="{esc(g["type"])}">'
                   f'<div class="tour-head"><div class="th-top"><span class="{status}">{esc(g["status"])}</span> '
                   f'<span class="th-dates">{esc(g["date_start"])} — {esc(g["date_end"])}</span></div>'
                   f'<h3>王晰 · {esc(g["title"])}</h3><div class="tour-stats"><span><b>{g["count"]}</b> 场有歌单记录</span>'
                   f'<span><b>{g["city_count"]}</b> 城</span></div><p class="th-note">{esc(g["status_note"])}</p>'
                   '<button type="button" class="filter-btn career-expand" data-expand-songs hidden>展开本组全部歌单</button></div>'
                   '<div class="tour-stop-list">')
        for i,s in enumerate(g["shows"]):
            date=s["date"];city=s["city"];venue=s.get("venue") or "场馆待补"
            if venue=="待补": venue="场馆待补"
            mark=[]
            if tour and i==0: mark.append("首场")
            if tour and i==len(g["shows"])-1: mark.append("收官场" if complete else "最新有歌单记录场次")
            if s.get("note") and s["note"] not in mark: mark.append(s["note"])
            flag=" · ".join(mark)
            paths=idx[(date,city)]
            direct=f'<a class="career-detail" href="../{esc(paths[0])}">本场独立档案 →</a>' if tour and len(paths)==1 else '<span class="ts-empty">暂无独立场次页</span>'
            index=f'<a class="career-setlist" href="../live/setlists.html#show-{esc(date)}">旧歌单页对应场次 →</a>'
            source_links="".join(f'<a href="{esc(l["url"])}" target="_blank" rel="noopener noreferrer"><span class="lvl">{esc(levels.get(l.get("level"),"来源索引"))}</span>{esc(l["platform"])} · {esc(l["title"])} ↗</a>' for l in s.get("links",[]) if str(l.get("url","")).startswith(("https://","http://")))
            songs=s.get("songs") or []
            out.append(f'<article class="tour-stop" id="stop-{esc(date)}" data-show-id="{esc(s["id"])}">'
                       f'<h4 class="career-stop-title"><time datetime="{esc(date)}">{esc(date)}</time> <span>{esc(city)}</span>'
                       f'{(" · "+esc(flag)) if flag else ""}</h4><p class="career-stop-meta">歌手：王晰 · {esc(venue)}</p>'
                       f'<div class="career-stop-links">{direct}{index}</div>')
            if songs:
                first_prefix = "首曲待核 · " if s["first_listed_status"] == "首曲待核" else ""
                out.append(f'<details class="career-song-detail"><summary>展开本场歌单（{len(songs)} 条曲目） · {first_prefix}歌单首条《{esc(s["first_listed"])}》 · 末条《{esc(s["last_listed"])}》</summary><ol class="song-list">')
                for j,x in enumerate(songs):
                    order=x.get("order")
                    if order in (0, None): order="待核"
                    note=esc(x.get("note"))
                    note_html='<span class="snote"> · '+note+'</span>' if note else ""
                    out.append(f'<li><span class="so">{esc(order)}</span><span><span class="sn">{esc(x["title"])}</span>'
                               f'{note_html}</span></li>')
                    for e in s.get("events", []):
                        if e["after_order"] == order:
                            out.append(f'<li data-event="{esc(e["type"])}">{esc(e["label"])}（非曲目）</li>')
                out.append("</ol></details>")
            else: out.append('<p class="ts-empty">歌单资料待补</p>')
            if source_links: out.append(f'<details class="career-source-detail"><summary>公开来源索引</summary><div class="ts-links">{source_links}</div></details>')
            out.append("</article>")
        out.append("</div></section>")
    return strip,nav,"\n".join(out)
