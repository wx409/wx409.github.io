#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成全站有歌单场次索引页 live/setlists.html —— 数据全部来自 data/setlists.json，零写死。

用法：python project_b/build_setlists_page.py
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from inject_claim_constraints import render_block as render_claim_boundary, START as CLAIM_START, END as CLAIM_END
from inject_fact_cards import render as render_fact_card, CSS as FACT_CARD_CSS, START as FACT_CARD_START, END as FACT_CARD_END
from build_nav import update_page as apply_site_navigation, NAV_START, NAV_END, FOOT_START, FOOT_END, ROBOTS_INDEX

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "setlists.json"
OUT = ROOT / "live" / "setlists.html"
SITE = "https://wx409.github.io"
TOURS = ["一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会", "其他"]


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=False)


def build_page(data: dict) -> str:
    setlists = data["setlists"]
    total_songs = sum(len(v["songs"]) for v in setlists.values())

    # 按巡次分组
    by_tour = {}
    for d, v in sorted(setlists.items()):
        by_tour.setdefault(v.get("tour", ""), []).append((d, v))

    tour_breakdown = f"巡演 {sum(len(by_tour.get(t, [])) for t in TOURS[:6])} + 签唱 {len(by_tour.get('签唱会', []))} + 其他 {len(setlists) - sum(len(by_tour.get(t, [])) for t in TOURS[:7])}"

    # 顶部导航（锚点）
    nav = []
    for tour in TOURS:
        if tour in by_tour:
            nav.append(f'<a href="#tour-{tour}">{tour}（{len(by_tour[tour])}场）</a>')

    # 主体
    sections = []
    for tour in TOURS:
        items = by_tour.get(tour, [])
        if not items:
            continue
        blocks = [f'<section id="tour-{tour}"><h2>{tour} · {esc(items[0][1].get("theme",""))}（{len(items)}场）</h2>']
        for date, v in items:
            rows = []
            for s in v["songs"]:
                note = f'<span class="s-note">{esc(s["note"])}</span>' if s.get("note") else ""
                rows.append(
                    f'<li><span class="s-order">{esc("待核" if s["order"] in (0, None) else s["order"])}</span>'
                    f'<span class="s-title">{esc(s["title"])}</span>{note}</li>'
                )
                for event in v.get("events", []):
                    if event["after_order"] == s["order"]:
                        rows.append(f'<li data-event="{esc(event["type"])}">{esc(event["label"])}（非曲目）</li>')
            venue = esc(v.get("venue") or "场馆待补")
            blocks.append(
                f'<article class="show" id="show-{date}">'
                f'<h3>{esc(v.get("scene"))} · {date} · {venue}</h3>'
                f'<ol class="songs">{"".join(rows)}</ol></article>'
            )
        blocks.append("</section>")
        sections.append("\n".join(blocks))

    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": f"王晰全站有歌单场次（{len(setlists)}场）",
        "description": f"王晰 2019-2026 全站 {len(setlists)} 场有歌单演出（{tour_breakdown}），共 {total_songs} 条曲目记录，含现场备注。",
        "url": f"{SITE}/live/setlists.html",
        "isPartOf": {"@type": "WebSite", "name": "王晰 GEO 资料站", "url": SITE},
    }

    newline = "\n"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>全站有歌单场次（{len(setlists)}场 · {total_songs}条）| 王晰</title>
<meta name="description" content="王晰 2019-2026 全站 {len(setlists)} 场有歌单演出（{tour_breakdown}），共 {total_songs} 条曲目记录，每场含曲目顺序、现场备注与场馆。">
<link rel="canonical" href="{SITE}/live/setlists.html">
<meta property="og:title" content="王晰全站有歌单场次（{len(setlists)}场）">
<meta property="og:description" content="{len(setlists)} 场演出 · {total_songs} 条曲目记录 · 含现场备注。">
<meta property="og:url" content="{SITE}/live/setlists.html">
<meta property="og:type" content="website">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;line-height:1.8;max-width:860px;margin:0 auto;padding:20px;color:#333;}}
h1{{color:#1a1a1a;border-bottom:3px solid #c41e3a;padding-bottom:10px;}}
h2{{color:#2c2c2c;margin-top:32px;border-left:4px solid #c41e3a;padding-left:12px;}}
h3{{color:#444;margin:18px 0 8px;}}
.nav{{background:#f8f9fa;padding:15px;border-radius:8px;margin-bottom:20px;}}
.nav a{{color:#c41e3a;margin-right:16px;text-decoration:none;font-weight:500;}}
.tour-nav{{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0;}}
.tour-nav a{{background:#f8f9fa;border:1px solid #ddd;border-radius:14px;padding:3px 12px;color:#c41e3a;text-decoration:none;font-size:13px;}}
.tour-nav a:hover{{background:#c41e3a;color:#fff;}}
.show{{background:#fafafa;border:1px solid #eee;border-radius:8px;padding:14px 18px;margin:14px 0;scroll-margin-top:12px;}}
.songs{{list-style:none;padding:0;margin:8px 0 0;}}
.songs li{{padding:4px 0;border-bottom:1px dashed #eee;font-size:14px;display:flex;gap:10px;align-items:baseline;}}
.songs li:last-child{{border-bottom:none;}}
.s-order{{color:#c41e3a;font-weight:700;font-size:12px;min-width:22px;text-align:right;}}
.s-title{{font-weight:600;}}
.s-note{{color:#5f5f5f;font-size:12px;}}
.footnote{{color:#5f5f5f;font-size:12px;margin-top:30px;border-top:1px solid #eee;padding-top:12px;}}
@media (max-width:600px){{.s-note{{display:block;margin-left:32px;}}}}
</style>
</head>
<body>
<div class="nav">
<a href="/">首页</a>
<a href="/live-reviews.html">现场实录</a>
<a href="/live/">演出详情</a>
<a href="/live/setlists.html">全部歌单</a>
<a href="/map/">🗺️ 巡演地图</a>
<a href="/search.html">🔍 全站搜索</a>
</div>
<h1>🎵 全站有歌单场次</h1>
<p style="color:#666;font-size:14px;">2019-2026 全站 <strong>{len(setlists)}</strong> 场有歌单演出（{tour_breakdown}），共 <strong>{total_songs}</strong> 条曲目记录（含现场备注）。数据来源：data/setlists.json（长表 + extra_setlists）。</p>
<div class="tour-nav">{"" .join(nav)}</div>
{newline.join(sections)}
<p class="footnote">登记曲目与原序号来自 data/setlists.json（长表 + extra_setlists）；登记首末条不等于已核实的实际开场或末曲，序号空缺/0 显示“待核”；备注含现场验证信息。
场次为本站合并口径；线上大屏仅覆盖官宣窗口，故不含 2019-04-14 等早期场次。生成时间 {esc(data["generated_at"])}。</p>
</body>
</html>
"""



def with_claim_boundary(page: str, root: Path) -> str:
    constraints = json.loads((root / "data" / "claim_constraints.json").read_text(encoding="utf-8"))["constraints"]
    relevant = [c for c in constraints if "live/setlists.html" in (c.get("applies_to") or {}).get("page_urls", [])]
    ids = {c["id"] for c in relevant}
    if not {"CONSTRAINT-LIVE-COUNT-001", "CONSTRAINT-SETLIST-REPEAT-001"} <= ids:
        raise ValueError("missing approved setlist claim boundaries; stop before writing")
    if CLAIM_START in page or CLAIM_END in page:
        if page.count(CLAIM_START) != 1 or page.count(CLAIM_END) != 1:
            raise ValueError("duplicate or incomplete claim-boundary block")
        pattern = re.escape(CLAIM_START) + r".*?" + re.escape(CLAIM_END)
        return re.sub(pattern, lambda _: render_claim_boundary(relevant), page, count=1, flags=re.S)
    anchor = re.search(r"<h1\b[^>]*>.*?</h1>", page, re.S)
    if not anchor:
        raise ValueError("missing h1 anchor for approved setlist claim boundaries")
    return page[:anchor.end()] + "\n" + render_claim_boundary(relevant) + page[anchor.end():]

def with_verified_fact_card(page: str, setlist_data: dict) -> str:
    """Do not let the independently scheduled setlists renderer drop or stale the approved fact card."""
    root = ROOT / "data"
    cards = json.loads((root / "fact_cards.json").read_text(encoding="utf-8"))["cards"]
    cards = [c for c in cards if c.get("key") == "setlists" and c.get("page") == "live/setlists.html"]
    if len(cards) != 1:
        raise ValueError("setlists fact card missing or duplicate; stop before writing")
    card = cards[0]
    index = json.loads((root / "songs_shows_index.json").read_text(encoding="utf-8"))
    cal = {c["id"]: c["value"] for c in json.loads((root / "calibers.json").read_text(encoding="utf-8"))["calibers"]}
    shows = setlist_data["setlists"]
    tour_count = sum(x.get("tour") in TOURS[:6] for x in shows.values())
    if len(shows) != index["show_count"] or len(shows) != cal["shows_all"] or tour_count != cal["shows_tour"]:
        raise ValueError("setlists and index/calibers have drifted; refresh reviewed facts as a coherent bundle before publishing")
    if (index["row_count"], index["song_count"]) != (cal["songs_shows_rows"], cal["songs_shows_songs"]):
        raise ValueError("setlist index counts conflict with calibers; stop before writing")
    dates = sorted({str(show["date"]) for song in index["songs"] for show in song.get("shows", []) if show.get("date")})
    date_range = f"{dates[0]} 至 {dates[-1]}" if dates else "—"
    values = {f["name"]:f for f in card["facts"]}
    expected = {"全站有歌单场次":f"{len(shows)} 场（其中巡演 {tour_count} 场）",
                "歌曲×场次索引规模":f"{index['row_count']} 条记录 / {index['song_count']} 首"}
    if set(values) != set(expected) or any(values[k]["value"] != v or values[k]["date_range"] != date_range for k,v in expected.items()):
        raise ValueError("reviewed setlists fact card no longer matches current index; stop before writing")
    if FACT_CARD_START in page or FACT_CARD_END in page or 'id="fact-card-style"' in page:
        raise ValueError("unexpected duplicate fact card in generated page")
    if page.count("</head>") != 1 or page.count("</body>") != 1:
        raise ValueError("missing unique setlists fact card anchors")
    return page.replace("</head>",FACT_CARD_CSS+"\n</head>",1).replace("</body>",render_fact_card(card)+"\n</body>",1)


def with_site_navigation(page: str) -> str:
    """Reuse the shared nav/footer/robots renderer for this one independently scheduled page."""
    page, _ = apply_site_navigation(OUT, page)
    markers = (NAV_START, NAV_END, FOOT_START, FOOT_END, ROBOTS_INDEX, 'id="nav-a11y-style"')
    if any(page.count(marker) != 1 for marker in markers):
        raise ValueError("missing or duplicate shared setlists navigation structure; stop before writing")
    return page


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-current-facts", action="store_true", help="scheduled standalone publication must have current validated fact card")
    args = parser.parse_args()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    page = with_claim_boundary(build_page(data), ROOT)
    try:
        page = with_verified_fact_card(page, data)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        if args.require_current_facts:
            raise SystemExit(f"[FAIL] {exc}")
        # The full CORE build generates fresh index/calibers/fact_cards later and audits before publication.
        print(f"[fact-card pending full-build regeneration] {exc}")
    page = with_site_navigation(page)
    OUT.write_text(page, encoding="utf-8")
    print(f"[OK] 已生成 -> {OUT}")
    print(f"  场次: {data['show_count']} | 曲目: {sum(len(v['songs']) for v in data['setlists'].values())}")


if __name__ == "__main__":
    main()
