# -*- coding: utf-8 -*-
"""build_show_story.py v2 —— 全量故事页工厂（64 场体检 → 门槛 → 三幕页 + 索引两区）

门槛：曲目 ≥10 且（现场素材 ≥1 或 有反馈）→ 可生成；否则进「待补」，不生成空壳页。
slug：`story-<city拼音>-<YYYYMMDD>.html`；已上线的沉响两页沿用原 slug。
每页三幕；缺数据的一幕如实写「本场未采集」。页底互链：同城其它场次 / 同巡其它场（各 ≤5）。
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import story_meta

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SITE = Path(__file__).resolve().parent.parent
D = SITE / "data"
KEEP_SLUG = {"2026-10-09": "chenxiang-20261009", "2026-10-10": "chenxiang-20261010"}
PINYIN = {"北京": "beijing", "上海": "shanghai", "广州": "guangzhou", "深圳": "shenzhen",
          "杭州": "hangzhou", "南京": "nanjing", "武汉": "wuhan", "长沙": "changsha",
          "成都": "chengdu", "重庆": "chongqing", "西安": "xian", "郑州": "zhengzhou",
          "厦门": "xiamen", "珠海": "zhuhai", "太原": "taiyuan", "海口": "haikou",
          "大连": "dalian", "昆明": "kunming", "南昌": "nanchang", "青岛": "qingdao", "沈阳": "shenyang",
          "天津": "tianjin", "苏州": "suzhou", "宁波": "ningbo", "佛山": "foshan",
          "合肥": "hefei", "福州": "fuzhou", "贵阳": "guiyang", "南宁": "nanning"}


def load(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def slug_for(date: str, city: str) -> str:
    if date in KEEP_SLUG:
        return KEEP_SLUG[date]
    return f"{PINYIN.get(city, 'shows')}-{date.replace('-', '')}"


def bar_svg(items, color="#a8323d"):
    if not items:
        return ""
    mx = max(v for _, v in items) or 1
    h, w = 18, 320
    rows = []
    for i, (k, v) in enumerate(items):
        bw = int(v / mx * (w - 110))
        rows.append(f'<text x="0" y="{i*h+12}" font-size="11" fill="#444">{html.escape(str(k))}</text>'
                    f'<rect x="90" y="{i*h+3}" width="{bw}" height="10" fill="{color}" opacity="0.85"/>'
                    f'<text x="{95+bw}" y="{i*h+12}" font-size="10" fill="#666">{v}</text>')
    return f'<svg width="{w}" height="{len(items)*h+6}" role="img">' + "".join(rows) + "</svg>"


def classify_repo(r: dict) -> str:
    """Evidence typing for public repo entries.

    - official: organizer / media / official studio graphics or reports
    - public_video: public video clips (B站视频/饭拍, 微博视频), NOT audience comments
    - audience_text: non-official textual audience repos/posts (豆瓣、B站专栏、微博/小红书/贴吧文本帖…)
    - other: unknown non-official text (not counted unless classified)
    """
    level = str(r.get("level") or "")
    plat = str(r.get("platform") or "")
    url = str(r.get("url") or "")
    title = str(r.get("title") or "")
    if level == "official" or any(k in plat for k in ("媒体", "官方", "工作室", "CANALI", "央视", "新华")) or "（王晰）" in plat:
        return "official"
    is_video = ("bilibili.com/video" in url or "/tv/show/" in url or (("哔哩哔哩" in plat or "B站" in plat) and "专栏" not in plat)
                or any(k in title for k in ("饭拍", "现场视频", "(视频)", "（视频）")))
    if is_video:
        return "public_video"
    if any(k in plat for k in ("豆瓣", "专栏", "微博", "小红书", "贴吧", "新浪", "PICO社区", "B站", "哔哩哔哩")):
        return "audience_text"
    return "other"


def public_platform_name(plat: str) -> str:
    p = str(plat or "").strip()
    if "豆瓣" in p:
        return "豆瓣"
    if "专栏" in p:
        return "B站专栏"
    if "哔哩哔哩" in p or "B站" in p:
        return "B站"
    if p.startswith("微博"):
        return "微博"
    return p or "公开文本"


def evidence_for(date: str, repos: dict, structured_fb: dict):
    rs = repos.get(date) or []
    cls = Counter(classify_repo(r) for r in rs)
    structured_total = int((structured_fb or {}).get("total") or 0)
    audience_total = cls.get("audience_text", 0)
    # Prefer curated structured feedback (with dimensions) when present; otherwise use non-official audience text only.
    total = structured_total if structured_total else audience_total
    mix = Counter(public_platform_name(r.get("platform")) for r in rs if classify_repo(r) == "audience_text")
    return {"total": total, "audience_text": audience_total, "public_video": cls.get("public_video", 0), "official": cls.get("official", 0), "other": cls.get("other", 0), "structured": structured_total, "mix": dict(mix)}


def main() -> int:
    setl = (load(D / "setlists.json", {}) or {}).get("setlists") or {}
    stage = load(D / "archive_stage_tour.json", {}) or {}
    rows = stage.get("rows") or []
    mat = Counter(str(r.get("date")) for r in rows if r.get("date"))
    by_date = defaultdict(list)
    for r in rows:
        by_date[str(r.get("date"))].append(r)
    fb = {}
    for f in (D / "show_blocks").glob("*.json"):
        m = re.search(r"(20\d{2})(\d{2})(\d{2})", f.name)
        if m:
            fb[f"{m.group(1)}-{m.group(2)}-{m.group(3)}"] = (load(f, {}) or {}).get("feedback") or {}
    repos = (load(D / "live_repos.json", {}) or {}).get("repos") or {}
    shows = []
    for date, v in setl.items():
        songs = [x.get("title") if isinstance(x, dict) else x for x in (v.get("songs") or [])]
        songs = [x for x in songs if x]
        ev = evidence_for(date, repos, fb.get(date) or {})
        shows.append({"date": date, "city": v.get("city") or "", "tour": v.get("tour") or "",
                      "venue": v.get("venue") or "", "songs": songs,
                      "materials": mat.get(date, 0), "feedback": ev["total"], "evidence": ev})
    shows.sort(key=lambda x: x["date"])
    gate = lambda s: len(s["songs"]) >= 10 and (s["materials"] >= 1 or s["feedback"] >= 1)
    ok = [s for s in shows if gate(s)]
    pend = [s for s in shows if not gate(s)]

    built = []
    for s in ok:
        slug = slug_for(s["date"], s["city"])
        rr = by_date.get(s["date"]) or []
        spans = [r.get("span_octaves") for r in rr if r.get("span_octaves")]
        f = fb.get(s["date"]) or {}
        dims = f.get("dimensions") or {}
        _lows = [r for r in rr if r.get("low_hz")]
        low_row = min(_lows, key=lambda r: r["low_hz"]) if _lows else None
        title = f"{s['tour'] or '演出'}·{s['city']} {s['date']}"
        H = ["<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
             "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
             f"<meta name=\"description\" content=\"{html.escape(story_meta.safe_description(title, s['venue'] or s['city'], s['date'], len(s['songs']), s['evidence']['total'], s['evidence']['public_video'], s['evidence']['official']), quote=True)}\">",
             f"<title>{html.escape(title)}｜三幕故事</title>",
             f"<link rel=\"canonical\" href=\"https://wx409.github.io/stories/story-{slug}.html\">",
             "<script type=\"application/ld+json\">" + json.dumps({
                 "@context": "https://schema.org", "@type": "Article", "headline": title,
                 "datePublished": s["date"],
                 "about": {"@type": "MusicEvent", "name": title, "startDate": s["date"],
                           "location": {"@type": "Place", "name": s["venue"] or s["city"]}},
                 "isAccessibleForFree": True,
                 "url": f"https://wx409.github.io/stories/story-{slug}.html"}, ensure_ascii=False) + "</script>",
             "<style>body{font:15px/1.8 -apple-system,Segoe UI,Microsoft YaHei,sans-serif;max-width:820px;"
             "margin:24px auto;padding:0 16px}h2{margin-top:1.6em;font-size:1.15em}.meta{color:#666;font-size:.9em}"
             "figure{margin:14px 0;padding:10px;background:#fafafa;border-radius:6px}figcaption{color:#555;"
             "font-size:.9em;margin-top:6px}ul{margin:6px 0 6px 18px}</style></head><body>",
             "<!-- NAV_START --><!-- NAV_END -->",
             f"<h1>{html.escape(title)}</h1>",
             f"<p class=\"meta\">{s['date']}｜{html.escape(s['venue'] or s['city'])}｜数据截至 {stage.get('generated_at','')[:10]}</p>"]
        H.append("<h2>一 · 开场</h2>")
        H.append(f"<p>这一场登记曲目 <b>{len(s['songs'])}</b> 首，城市 {html.escape(s['city'])}。"
                 f"现场层里能对上读数的素材 <b>{s['materials']}</b> 条。</p>")
        H.append("<figure>" + bar_svg([("曲目", len(s["songs"])), ("可用素材", s["materials"])]) +
                 "<figcaption>图 1：曲目规模与可用素材条数。素材少于曲目数是常态——能测的只有拿到音轨的那些。</figcaption></figure>")
        H.append(f"<p class=\"meta\">证据：setlists.json#{s['date']}；archive_stage_tour.json#rows[date={s['date']}]</p>")
        H.append("<h2>二 · 中场</h2>")
        _seg_f = D / "show_segments_auto" / f"{slug}.json"
        _seg = load(_seg_f, {}) or {}
        if _seg.get("segments"):
            _ss = _seg["segments"]
            H.append("<table><tr><th>已验证曲目</th><th>自动切分</th><th>本场未切分</th></tr>"
                     f"<tr><td>0</td><td>{len(_ss)}</td><td>{max(0, len(s['songs']) - len(_ss))}</td></tr></table>")
            H.append("<p class=\"meta\">自动切分为整场音频按谷底+歌单顺序推定，边界误差约 ±5 秒，"
                     "等级「自动切分·待核」，不进能力汇总。</p>")
            H.append("<table><tr><th>曲目</th><th>起</th><th>止</th><th>时长</th><th>置信度</th></tr>"
                     + "".join(f"<tr><td>{html.escape(str(x['song']))}</td><td>{x['start']}s</td>"
                               f"<td>{x['end']}s</td><td>{x['dur']}s</td><td>{x['confidence']}</td></tr>"
                               for x in _ss[:5])
                     + "</table>")
            H.append("<p class=\"meta\">上表仅列前 5 段；全部段落见 "
                     f"<code>data/show_segments_auto/{slug}.json</code>。</p>")
        elif s["materials"] >= 1:
            _n_mat = s["materials"]
            _n_song = len(s["songs"])
            H.append(f"<p>本场素材 <b>{_n_mat}</b> 段，已覆盖 <b>{min(_n_mat, _n_song)}</b> 首，待补 <b>{max(0, _n_song - _n_mat)}</b> 首（夜间采集排队中）。</p>"
                     "<p class=\"meta\">整场切分实验中（experimental=true），暂不作为数据来源；夜间逐曲采集每晚上限 18 条，缺口少的场次优先。</p>")
        if low_row:
            H.append(f"<p>这一场测到的最低稳定音是 <b>{low_row.get('low_note')} {low_row.get('low_hz')} Hz</b>，"
                     f"出现在《{html.escape(str(low_row.get('song')))}》。口径：音符≥0.2s、HNR≥5dB、强度≥中位−25dB，"
                     "并过谐波列；极值音归属未定。</p>")
            if spans:
                H.append("<figure>" + bar_svg([(r.get("song"), r["span_octaves"]) for r in rr[:6]
                                               if r.get("span_octaves")]) +
                         "<figcaption>图 2：前几首曲目的跨度（八度）。跨度是整首的音域宽度，不评价唱得好不好。</figcaption></figure>")
        else:
            H.append("<p>本场未采集：没有可用的低音读数。</p>")
        H.append(f"<p class=\"meta\">证据：archive_stage_tour.json（date={s['date']}）</p>")
        if s["date"] in ("2026-10-09", "2026-10-10"):
            H.append("<h2>官方报道</h2><p>新华网 2026-10-14 报道（引用，非转载）："
                     "<a href=\"press.html\">媒体报道页</a>；"
                     "引文与链接状态见该页（未取得原文时标“引文待补”）。</p>")
        H.append("<h2>三 · 结尾</h2>")
        ev = s["evidence"]
        mix_txt = "、".join(f"{k} {v}" for k, v in sorted(ev["mix"].items()))
        if dims and ev["structured"]:
            items = sorted(dims.items(), key=lambda x: -x[1])[:6]
            H.append(f"<p>观众反馈共 <b>{f.get('total')}</b> 条，按维度最多的是"
                     f"「{html.escape(items[0][0])}」{items[0][1]} 条。</p>")
            H.append("<figure>" + bar_svg(items) +
                     "<figcaption>图 3：反馈维度分布。统计的是提到什么，不是评价好坏。</figcaption></figure>")
        elif ev["total"]:
            src_txt = f"文本来源：{mix_txt}；" if mix_txt else ""
            extra_txt = (f"另有公开视频 <b>{ev['public_video']}</b> 条、官方/媒体记录 <b>{ev['official']}</b> 条；" if (ev["public_video"] or ev["official"]) else "")
            H.append(f"<p>本场可核的观众文本反馈共 <b>{ev['total']}</b> 条（{src_txt}单条只作一条记录，不升级为群体结论）。{extra_txt}公开视频与官方图文不计入独立观众评论。</p>")
        else:
            H.append("<p>本场未采集：没有可核的观众文本反馈" + (f"（另有公开视频 {ev['public_video']} 条、官方/媒体记录 {ev['official']} 条，均不计入）" if (ev["public_video"] or ev["official"]) else "") + "。</p>")
        H.append(f"<p class=\"meta\">证据：{'show_blocks / ' if ev['structured'] else ''}live_repos.json#{s['date']}（观众文本反馈；公开视频与官方/媒体记录不计入独立评论）</p>")
        same_city = [x for x in ok if x["city"] == s["city"] and x["date"] != s["date"]][:5]
        same_tour = [x for x in ok if x["tour"] == s["tour"] and x["city"] != s["city"]][:5]
        H.append("<h2>同城其它场次 / 同巡其它场</h2><ul>")
        for x in same_city:
            H.append(f'<li>同城：<a href="story-{slug_for(x["date"], x["city"])}.html">{x["date"]} {html.escape(x["city"])}</a></li>')
        for x in same_tour:
            H.append(f'<li>同巡：<a href="story-{slug_for(x["date"], x["city"])}.html">{x["date"]} {html.escape(x["city"])}</a></li>')
        H.append('</ul><p class="meta"><a href="../stories.html">← 全部故事</a></p></body></html>')
        (SITE / "stories" / f"story-{slug}.html").write_text("\n".join(H), encoding="utf-8")
        built.append({**s, "slug": slug, "songs_n": len(s["songs"])})

    # 分组：巡次 + 双人/特别场 + 专题
    TOURS = ["六巡", "五巡", "四巡", "三巡", "二巡", "一巡"]
    groups = defaultdict(list)
    for v in sorted(built, key=lambda x: x["date"], reverse=True):
        g = v["tour"] if v["tour"] in TOURS else "双人/特别场"
        groups[g].append(v)
    # 沉响两页置顶（双人/特别场）
    groups["双人/特别场"] = sorted(groups.get("双人/特别场", []),
                                    key=lambda x: (0 if x["date"] in KEEP_SLUG else 1, x["date"]),
                                    reverse=False)
    I = ["<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
         "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
         "<title>场次故事｜三幕结构</title>",
         "<link rel=\"canonical\" href=\"https://wx409.github.io/stories.html\">",
         "<style>body{font:15px/1.7 -apple-system,Segoe UI,Microsoft YaHei,sans-serif;max-width:860px;"
         "margin:24px auto;padding:0 16px}li{margin:5px 0}.meta{color:#666;font-size:.9em}h3{margin-top:1.2em}</style>",
         "</head><body>", "<!-- NAV_START --><!-- NAV_END -->", "<h1>场次故事</h1>",
         f"<p class=\"meta\">三幕模板：开场→中场→结尾；已生成 <b>{len(built)}</b> 场，待补 <b>{len(pend)}</b> 场。"
         "门槛：曲目 ≥10 且（现场素材 ≥1 或有反馈）。</p>"]
    for g in TOURS + ["双人/特别场"]:
        vs = groups.get(g) or []
        if not vs:
            continue
        I.append(f"<h2>{g}（{len(vs)} 场）</h2><ul>")
        for v in vs:
            I.append(f'<li><a href="stories/story-{v["slug"]}.html">{v["date"]} {html.escape(v["city"])}</a>'
                     f'<span class="meta">（曲目 {v["songs_n"]}｜素材 {v["materials"]}'
                     + (f'｜反馈 {v["feedback"]}' if v["feedback"] else "") + '）</span></li>')
        I.append("</ul>")
    I.append("<h2>专题</h2><ul><li><a href=\"stories/story-hui-guangzhou-2026.html\">六巡广州站单场复盘</a>"
             "<span class=\"meta\">（专题页）</span></li></ul>")
    # 磁盘集合校验：未入索引的 story-*.html 自动补一条并告警
    listed = {f"story-{v['slug']}.html" for v in built}
    disk = {x.name for x in (SITE / "stories").glob("story-*.html")}
    missing = sorted(disk - listed - {"story-hui-guangzhou-2026.html"})
    if missing:
        I.append(f"<h2>未入索引（自动补 {len(missing)}）</h2><ul>")
        for m in missing:
            I.append(f'<li><a href="stories/{m}">{m}</a><span class="meta">（磁盘存在，索引生成时未覆盖，已自动补链）</span></li>')
        I.append("</ul>")
        print(f"[warn] 有 {len(missing)} 个故事页未入索引，已补链：{missing[:5]}")
    I.append(f"<h2>待补（{len(pend)} 场）</h2><ul>")
    for v in pend:
        miss = []
        if len(v["songs"]) < 10:
            miss.append("曲目 <10")
        if v["materials"] < 1:
            miss.append("无现场素材")
        if not v["feedback"]:
            miss.append("无观众文本反馈")
        I.append(f'<li>{v["date"]} {html.escape(v["city"])}<span class="meta">（缺：{"、".join(miss)}；'
                 '可补来源：B站分P / 现场录音 / 反馈抓取）</span></li>')
    I.append("</ul><p class=\"meta story-disclaimer\">反馈口径：只把非官方的观众文字 repo/帖子计为观众文本反馈；公开视频（饭拍、现场视频）与官方/媒体图文单列，不计入独立观众评论；结构化反馈以 show_blocks 为准。</p></body></html>")
    (SITE / "stories.html").write_text("\n".join(I), encoding="utf-8")
    # keep special topic pages cross-linked (idempotent, same markers as the phase-2 guard)
    MARK = "<!-- VNEXT-STORY-CROSSLINKS -->"
    special_blocks = {
        "story-hui-guangzhou-2026.html": MARK + '<p class="meta story-cross" data-vnext-crosslinks="1"><a href="../stories.html">← 全部故事</a> · 同城：<a href="story-guangzhou-20260823.html">2026-08-23 广州</a> · 同巡：<a href="story-chongqing-20260613.html">2026-06-13 重庆</a> · <a href="../live/setlists.html">歌单索引</a> · <a href="../live-reviews.html">现场实录</a></p>',
        "story-chenxiang-20261009.html": MARK + '<p class="meta story-cross" data-vnext-crosslinks="1">同系列：<a href="story-chenxiang-20261010.html">2026-10-10 北京</a> · <a href="../stories.html">← 全部故事</a> · <a href="../live/setlists.html">歌单索引</a> · <a href="../live-reviews.html">现场实录</a></p>',
        "story-chenxiang-20261010.html": MARK + '<p class="meta story-cross" data-vnext-crosslinks="1">同系列：<a href="story-chenxiang-20261009.html">2026-10-09 北京</a> · <a href="../stories.html">← 全部故事</a> · <a href="../live/setlists.html">歌单索引</a> · <a href="../live-reviews.html">现场实录</a></p>',
    }
    for fn, block in special_blocks.items():
        sp = SITE / "stories" / fn
        if sp.exists():
            st = sp.read_text(encoding="utf-8")
            if 'data-vnext-crosslinks="1"' not in st:
                if "<!-- FOOTER_NAV_START -->" in st:
                    st = st.replace("<!-- FOOTER_NAV_START -->", block + "\n<!-- FOOTER_NAV_START -->", 1)
                elif "</body>" in st:
                    st = st.replace("</body>", block + "\n</body>", 1)
                sp.write_text(st, encoding="utf-8")
    print(f"[ok] 生成 {len(built)} 页｜待补 {len(pend)} 场")
    for v in pend[:6]:
        print("  待补", v["date"], v["city"], "曲目", len(v["songs"]), "素材", v["materials"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
