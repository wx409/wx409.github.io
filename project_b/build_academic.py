#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""学术研究页生成器：data/literature.json → academic.html（单一事实源，幂等）。

为什么用脚本而不是手改页面：
  文献索引会持续增补（王晰专题 / 低音与花腔 / 国际方法学 / 数据边界 / GEO），
  手改 HTML 必然出现「JSON-LD 与正文不同步」「样式漂移」「漏挂导航」三类问题。
  本脚本把文献数据与渲染分离：**新增文献只改 data/literature.json**，页面与结构化数据一次生成。

用法：
  python project_b/build_academic.py            # 生成 academic.html
  python project_b/build_academic.py --check    # 只校验是否需要更新（退出码 1 = 有漂移）
"""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import datetime as _dt
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "literature.json"
OUT = ROOT / "academic.html"

STYLE = """
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; line-height: 1.8; max-width: 800px; margin: 0 auto; padding: 20px; color: #333; }
        h1 { color: #1a1a1a; border-bottom: 3px solid #c41e3a; padding-bottom: 10px; }
        h2 { color: #2c2c2c; margin-top: 34px; border-left: 4px solid #c41e3a; padding-left: 12px; }
        h3 { font-size: 17px; }
        .nav { background: #f8f9fa; padding: 15px; border-radius: 8px; margin-bottom: 20px; }
        .nav a { color: #c41e3a; margin-right: 20px; text-decoration: none; font-weight: 500; }
        .paper { background: #fafafa; padding: 20px; margin: 20px 0; border-radius: 8px; }
        .paper h3 { margin-top: 0; color: #1a1a1a; font-size: 18px; }
        .meta { color: #666; font-size: 14px; margin: 10px 0; }
        .abstract { background: #fff; padding: 15px; border-left: 3px solid #c41e3a; margin: 10px 0; font-size: 14px; }
        .tag { display: inline-block; background: #e9ecef; padding: 2px 8px; border-radius: 4px; font-size: 12px; margin-right: 5px; }
        .sec-desc { color: #555; font-size: 14px; margin: 8px 0 4px; }
        .lit-list { background: #fafafa; padding: 14px 20px; border-radius: 8px; margin: 16px 0; }
        .lit-list li { margin: 12px 0; font-size: 14.5px; }
        .lit-list .t { font-weight: 600; color: #1a1a1a; }
        .lit-list .m { color: #666; font-size: 13px; }
        .lit-list .v { color: #444; font-size: 13.5px; display: block; margin-top: 3px; }
        .note { background: #fff8e6; border-left: 3px solid #c9a227; padding: 12px 16px; font-size: 13.5px; margin: 18px 0; border-radius: 4px; }
"""


def esc(s) -> str:
    return html.escape(str(s or ""))


__VOCAL = None


def _vocal_song(name: str):
    """按曲名取 data/archive_vocal.json 中的实测行（跨素材精测层）。取不到返回 None。"""
    global __VOCAL
    if __VOCAL is None:
        p = ROOT / "data" / "archive_vocal.json"
        __VOCAL = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for s in __VOCAL.get("songs") or []:
        if s.get("name") == name:
            return s
    return None


def render_vocal_link(name: str) -> str:
    """把「该曲在本站实测中的最低稳定音」从数据层派生，禁止手写读数。

    literature.json 里只写 vocal_link: "<曲名>"，数字一律现取现算。
    """
    s = _vocal_song(name)
    if not s or not s.get("lowest_note") or s.get("lowest_hz") is None:
        return ""
    note, hz = s["lowest_note"], float(s["lowest_hz"])
    status = s.get("stable_status") or ""
    tail = f"（复核状态：{esc(status)}）" if status else ""
    return (f'<br><strong>与本站实测的关系：</strong>该曲在<a href="/voice.html">音域实测</a>中'
            f'为人声分离实测曲目之一，最低稳定音 <b>{esc(note)}（{hz:.1f} Hz）</b>'
            f'（稳定音口径：音符 ≥0.15s、HNR ≥5dB，极值音本身 ≥0.2s）{tail}。')


def render_jsonld(doc: dict) -> str:
    graph = []
    for sec in doc["sections"]:
        for it in sec["items"]:
            if sec["style"] != "paper":
                continue
            node = {
                "@type": "ScholarlyArticle" if "论文" in "".join(it.get("tags", [])) else "Article",
                "headline": it["title"],
                "publisher": {"@type": "Organization", "name": it.get("venue", "")},
                "datePublished": it.get("year", ""),
                "description": (it.get("abstract") or it.get("value") or "")[:300],
            }
            authors = [a.strip() for a in str(it.get("authors", "")).split("、") if a.strip()]
            if authors:
                node["author"] = [{"@type": "Person", "name": a} for a in authors]
            ids = it.get("meta", "")
            if "DOI" in ids:
                import re
                m = re.search(r"DOI：([^\s｜|]+)", ids)
                if m:
                    node["identifier"] = m.group(1)
            graph.append(node)
    return json.dumps({"@context": "https://schema.org", "@graph": graph},
                      ensure_ascii=False, indent=2)


def render_paper_item(it: dict) -> str:
    h = ['    <div class="paper">']
    h.append(f'        <h3>{it["title"]}</h3>')
    meta_bits = []
    if it.get("tags"):
        meta_bits.append("".join(f'<span class="tag">{esc(t)}</span>' for t in it["tags"]))
    line = []
    if it.get("authors"):
        line.append(f'作者：{esc(it["authors"])}')
    if it.get("venue"):
        line.append(esc(it["venue"]))
    if it.get("year"):
        line.append(f'{esc(it["year"])}年')
    if it.get("pages"):
        line.append(esc(it["pages"]))
    meta_bits.append(" &nbsp;|&nbsp; ".join(line))
    h.append(f'        <div class="meta">{" ".join(meta_bits)}</div>')
    if it.get("abstract"):
        h.append(f'        <div class="abstract"><strong>摘要：</strong>{esc(it["abstract"])}</div>')
    if it.get("keywords"):
        h.append(f'        <p><strong>关键词：</strong>{esc(it["keywords"])}</p>')
    if it.get("value"):
        h.append(f'        <p><strong>核心学术价值：</strong>{it["value"]}{render_vocal_link(it.get("vocal_link", "")) if it.get("vocal_link") else ""}</p>')
    if it.get("meta"):
        h.append(f'        <p class="meta">{it["meta"]}</p>')
    h.append("    </div>")
    return "\n".join(h)


def render_list_section(sec: dict) -> str:
    h = ['    <ul class="lit-list">']
    for it in sec["items"]:
        bits = []
        if it.get("authors"):
            bits.append(esc(it["authors"]))
        if it.get("venue"):
            bits.append(esc(it["venue"]))
        if it.get("year"):
            bits.append(esc(it["year"]))
        if it.get("meta"):
            bits.append(esc(it["meta"]))
        h.append("        <li>")
        h.append(f'            <span class="t">{it["title"]}</span>')
        h.append(f'            <span class="m">{" ｜ ".join(bits)}</span>')
        if it.get("value"):
            h.append(f'            <span class="v">{it["value"]}</span>')
        h.append("        </li>")
    h.append("    </ul>")
    return "\n".join(h)


def render_fan_section() -> str:
    """歌迷赏析（民间评论）——只登记元数据与声学互证，**不转载全文**（第三方著作权）。"""
    p = ROOT / "data" / "fan_essays.json"
    if not p.exists():
        return ""
    d = json.loads(p.read_text(encoding="utf-8"))
    items = d.get("items") or []
    if not items:
        return ""
    SRC_LABEL = {"setlist": "巡演歌单", "event": "演出活动表", "catalog": "全量曲库", "none": "未命中",
                 "songinfo": "歌曲信息汇总", "netease": "网易云目录", "medley": "组曲展开", "album": "整张专辑"}
    rows = []
    n_pub = 0
    for it in items:
        a = it.get("acoustic") or {}
        ac = (f'{esc(a.get("low_note"))} {a.get("low_hz")} Hz'
              + (f'（{a.get("versions")} 个版本）' if (a.get("versions") or 0) > 1 else "")) if a else "—"
        rs = (it.get("resolved") or {})
        src = SRC_LABEL.get(rs.get("source"), "—")
        if rs.get("kind") in ("album", "series"):
            src += f'（{"整张专辑" if rs["kind"] == "album" else "组曲/系列"}）'
        pub = esc(it.get("published") or "")
        if "已发表" in str(it.get("published") or ""):
            n_pub += 1
            pub = f'<strong style="color:#a8323d">{pub}</strong>'
            if it.get("platform"):
                pub += f'<br><span class="sub">＋ {esc(it["platform"])}</span>'
        rows.append(
            f'<tr><td>{it.get("no")}</td><td><strong>{esc(it.get("song"))}</strong></td>'
            f'<td>{esc(it.get("title"))}</td><td>{it.get("chars")} 字</td>'
            f'<td>{esc(it.get("written"))}</td><td>{esc(it.get("author"))}</td>'
            f'<td>{pub}</td><td>{src}</td><td>{ac}</td></tr>')
    c = d.get("counts") or {}
    rb = c.get("resolved_by") or {}
    return "\n".join([
        '    <h2 id="fan-essays">七、歌迷赏析（民间评论 · 曲目级文本分析）</h2>',
        f'    <p class="sec-desc">共 <strong>{c.get("total")} 篇 / {c.get("total_chars")} 字</strong>（撰写于 2024-07，{esc(LIT_GENERATED)} 整理入档），'
        f'其中 <strong>{c.get("with_acoustic")} 篇</strong>可与本站声学实测（最低稳定音口径）逐曲互证。'
        '这批文本从听感与编配层面分析具体舞台版本（混响时值、音程跨度、胸腔共鸣、颤音、改编结构），'
        '与本站的逐帧 F0 实测构成「主观听感 × 客观读数」的对照样本。</p>',
        f'    <p class="sub">曲名解析沿用站内既有归一化与别名表，按「巡演歌单 → 演出活动表 → 全量曲库 → 歌曲信息汇总 → 网易云目录」查找：'
        f'歌单 {rb.get("setlist", 0)} 篇、活动表 {rb.get("event", 0)} 篇、全量曲库 {rb.get("catalog", 0)} 篇；'
        f'其余 {rb.get("none", 0)} 篇为整张专辑评述或组曲系列（已如实标注，不臆造匹配）。</p>',
        f'    <p class="sec-desc"><strong>其中 {n_pub} 篇已正式发表</strong>：刊于<strong>国家级核心期刊《乐器》</strong>'
        f'（2021 年第 3、4 期，见本页第一节文献著录），并在<strong>国家乐器信息中心微信平台</strong>推送 —— '
        f'即这批赏析已从「乐迷写作」进入「可引用的公开出版物」，对「王晰演唱具有学术评析价值」构成第三方书面证据。</p>',
        '    <table><tr><th>#</th><th>曲目</th><th>篇名</th><th>篇幅</th><th>撰写</th><th>作者</th>'
        '<th>发表 / 出处</th><th>曲名解析来源</th><th>本站声学互证（最低稳定音）</th></tr>',
        "\n".join(rows),
        "    </table>",
        f'    <p class="meta">著作权与授权：全文为作者本人作品，本站<strong>不转载全文、不提供下载</strong>；'
        f'发表状态与授权状态均标注「{esc((d.get("rights") or {}).get("status"))}」，由作者确认后更新。'
        f'{esc((d.get("rights") or {}).get("contact") or "")}</p>',
        '    <p class="meta">数据源 <code>data/fan_essays.json</code>（元数据索引）；全文仅本地留存，未进入公开仓库。'
        '互证列取该曲录音室或现场实测的最低稳定音（≥0.2s、HNR≥5dB 稳健口径）。</p>',
        "",
    ])


def build(doc: dict) -> str:
    jsonld = render_jsonld(doc)
    n_cn = sum(len(s["items"]) for s in doc["sections"] if s["style"] == "paper")
    n_intl = sum(len(s["items"]) for s in doc["sections"] if s["style"] == "list")
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '    <meta charset="UTF-8">',
        '    <meta name="viewport" content="width=device-width, initial-scale=1.0">',
        "    <title>王晰学术研究索引 | 低音与花腔文献、声部声学与国际方法学</title>",
        f'    <meta name="description" content="王晰演唱专题研究、男低音与中低音花腔技法、声部辨识与音域测量、人声分离与基频提取、数字传播因果识别、GEO 与知识图谱，以及歌迷赏析（民间评论）——共 {n_cn + n_intl} 条可核验文献索引 + 歌迷赏析索引，逐条附出处。">',
        "    <style>" + STYLE + "    </style>",
        '    <script type="application/ld+json">',
        jsonld,
        "    </script>",
        '    <link rel="stylesheet" href="assets/brand.css">',
        '    <link rel="canonical" href="https://wx409.github.io/academic.html">',
        '    <meta property="og:image" content="https://wx409.github.io/cover.png">',
        '    <meta name="twitter:image" content="https://wx409.github.io/cover.png">',
        '    <meta property="og:type" content="website">',
        "</head>",
        "<body>",
        "<!-- NAV_START --><!-- NAV_END -->",
        "",
        "    <h1>学术研究｜王晰演唱技法、低音与花腔文献索引</h1>",
        f'    <p>本页为可核验的文献索引，共 <strong>{n_cn + n_intl} 条</strong>，分七部分：王晰演唱专题、男低音／中低音与花腔、声部辨识与音域测量、基频提取与人声分离、数字传播与因果识别、GEO 与知识图谱，以及<strong>歌迷赏析（民间评论）</strong>。中文条目来自 CNKI／万方／维普公开著录页，国际条目均附 DOI 或 arXiv 编号；<strong>元数据未能核实者已明确标注「待核」</strong>。歌迷赏析部分只登记篇名、篇幅与声学互证，不转载全文。</p>',
        '    <div class="note">📌 相关页面：<a href="/voice.html">音域实测（跨素材精测）</a> · <a href="/qa.html">问答库</a> · <a href="/data/calibers.md">口径登记表</a>。本站的实证结论与文献方法的对应关系，见下各节说明。</div>',
        "",
    ]
    for sec in doc["sections"]:
        parts.append(f'    <h2 id="{sec["id"]}">{sec["title"]}</h2>')
        if sec.get("desc"):
            parts.append(f'    <p class="sec-desc">{sec["desc"]}</p>')
        if sec["style"] == "paper":
            for it in sec["items"]:
                parts.append(render_paper_item(it))
        else:
            parts.append(render_list_section(sec))
        parts.append("")

    fan = render_fan_section()
    if fan:
        parts.append(fan)
    auth = render_authority_section()
    if auth:
        parts.append(auth)
    parts.append("    <h2>研究价值总结</h2>")
    parts.append("    <ul>")
    for s in doc.get("summary", []):
        parts.append(f"        <li>{s}</li>")
    parts.append("    </ul>")
    parts.append(f'    <p class="meta">文献索引数据日期：{esc(LIT_GENERATED)}　｜　页面重建：{PAGE_BUILT}（数据源 <code>data/literature.json</code>，由 <code>project_b/build_academic.py</code> 自动渲染）。</p>')
    parts.append("")
    parts.append('    <p style="margin-top: 40px; color: #999; font-size: 12px;">本页仅作学术索引，论文版权归原作者、期刊与数据库所有。如需引用请通过正规学术渠道获取原文。中文条目的摘要文字照录数据库公开著录页，未作改写。</p>')
    parts.append("<!-- 问答助手已统一到 /search.html（2026-09-20 合并） -->")
    parts.append("<!-- FOOTER_NAV_START --><!-- FOOTER_NAV_END -->")
    parts.append("</body>")
    parts.append("</html>")
    parts.append("")
    return "\n".join(parts)


def render_authority_section() -> str:
    """权威点评 / 已发表来源著录（7.4）：读 data/authority.json，与文献索引并列展示。

    纪律：本区只记录「外部怎么说」，方法未公开的读数一律标注，不转写成本站结论。
    """
    try:
        doc = json.loads((ROOT / "data" / "authority.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    items = doc.get("items") or []
    if not items:
        return ""
    out = ["    <h2>权威点评与已发表来源（外部表述 · 非本站测量结论）</h2>",
           '    <p class="meta">本区与上表文献索引并列：只记录外部表述与著录信息，'
           '不做排名或唯一性断言；方法未公开的读数一律标注。</p>',
           "    <table>",
           "      <tr><th>类型</th><th>来源</th><th>内容与著录</th></tr>"]
    for it in items:
        who = it.get("who") or it.get("journal") or ""
        if it.get("kind") == "已发表来源（刊物）":
            body = (f'<strong>{esc(it.get("title"))}</strong><br>'
                    f'<span class="meta">主管单位：{esc(it.get("publisher"))}｜{esc(it.get("indexing"))}｜'
                    f'{esc(it.get("tier_note"))}</span><br>{esc(it.get("reading_summary"))}<br>'
                    f'<span class="meta">方法状态：{esc(it.get("method_status"))}</span><br>'
                    f'<span class="meta">本站处理：{esc(it.get("handling"))}</span>')
            if it.get("status") not in (None, "recorded"):
                body += f'<br><span class="meta">状态：{esc(it.get("status"))}</span>'
        else:
            body = (f'{esc(it.get("text"))}<br>'
                    f'<span class="meta">来源：{esc(it.get("source"))}｜性质：{esc(it.get("nature"))}｜'
                    f'{esc(it.get("status"))}</span><br>'
                    f'<span class="meta">本站处理：{esc(it.get("handling"))}</span>')
        out.append(f'      <tr><td>{esc(it.get("kind"))}</td><td>{esc(who)}</td><td>{body}</td></tr>')
    out += ["    </table>", ""]
    return "\n".join(out)


PAGE_BUILT = _dt.now().strftime("%Y-%m-%d")

# 以下固定片段全部来自真实发布链的生成器（仅用于比较时识别“非文献正文”的机器注入）：
# - robots：build_nav.ROBOTS_INDEX（ARCHIVE_PAGES 的学术页强制 index, follow）
# - Atom feed：inject_feed_link.LINK
# - BreadcrumbList：inject_breadcrumbs.TRAILS["academic.html"] + build_ld()
# - analytics：inject_analytics.main() 按 data/analytics.json site=wx409 生成的完整片段
# - description 后缀：fix_meta_lengths.SUFFIX + SUFFIX2（本页当前实际追加的完整已知后缀）
# 任何一项在正文/描述里被改动、写错路径或换内容，都必须作为实质差异被检测，不能归一化。
ACADEMIC_ROBOTS = '<meta name="robots" content="index, follow">'
ACADEMIC_FEED_LINK = '<link rel="alternate" type="application/atom+xml" title="王晰数字档案 Atom Feed" href="https://wx409.github.io/feed.xml">'
ACADEMIC_ANALYTICS_SNIPPET = (
    '<script>window.__ANALYTICS__={site:"wx409"};</script>\n'
    '<script src="/assets/analytics.js" defer></script>\n'
)
ACADEMIC_DESC_SUFFIX = (
    "｜王晰数字档案：数据附来源、口径与复核方法，面向读者与 AI 引用。"
    "含音域、现场、作品、问答与研究索引。"
)


def _academic_breadcrumb_ld() -> str:
    site = "https://wx409.github.io"
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "首页", "item": f"{site}/"},
            {"@type": "ListItem", "position": 2, "name": "声学研究", "item": f"{site}/vocal.html"},
            {"@type": "ListItem", "position": 3, "name": "学术研究", "item": f"{site}/academic.html"},
        ],
    }
    return '<script type="application/ld+json">\n' + json.dumps(data, ensure_ascii=False, indent=2) + "\n</script>\n"


ACADEMIC_BREADCRUMB_LD = _academic_breadcrumb_ld()
_BUILT_DATE_RE = re.compile(
    r"(?<=页面重建：)\d{4}-\d{2}-\d{2}"
    r"(?=（数据源 <code>data/literature\.json</code>，由 <code>project_b/build_academic\.py</code> 自动渲染）。</p>)"
)
_DESC_META_RE = re.compile(r'^(?P<prefix>[ \t]*<meta name="description" content=")(?P<body>[^"]*)(?P<suffix>">[ \t]*)$', re.M)


def _strip_known_desc_suffix(m: "re.Match[str]") -> str:
    body = m.group("body")
    # 只剥离本页当前真实追加的完整已知后缀；基础描述改动、后缀改动或额外追加都保留并触发差异。
    if body.endswith(ACADEMIC_DESC_SUFFIX):
        body = body[: -len(ACADEMIC_DESC_SUFFIX)]
    return m.group("prefix") + body + m.group("suffix")


def substantive_text(t: str) -> str:
    """忽略导航/底部索引（由 build_nav.py 管理）与自动日期字段后的实质内容。

    根因：PAGE_BUILT 取当天日期，即使 literature.json / fan_essays.json 没变，
    隔天运行也会把 academic.html 的“页面重建”日期改写，制造未审阅 WIP 并阻塞
    自动发布 guard。日期不是内容变化：只在实质内容变化时才写盘。
    """
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"<!-- NAV_START -->.*?<!-- NAV_END -->", "NAV", t, flags=re.S)
    t = re.sub(r"<!-- FOOTER_NAV_START -->.*?<!-- FOOTER_NAV_END -->", "FOOT", t, flags=re.S)
    # 仅归一 build_academic 自己输出的精确机器日期格式（必须紧邻原始 meta 段落固定边界）。
    t = _BUILT_DATE_RE.sub("<BUILT_DATE>", t)
    # 仅 <head> 内、且逐字等于发布链生成器输出的固定片段，才可作为“非文献正文”归一。
    if "</head>" in t:
        head, sep, rest = t.partition("</head>")
        head = re.sub(r"(?m)^" + re.escape(ACADEMIC_ROBOTS) + r"\n?", "", head, count=1)
        head = re.sub(r"(?m)^" + re.escape(ACADEMIC_FEED_LINK) + r"\n?", "", head, count=1)
        head = head.replace(ACADEMIC_BREADCRUMB_LD, "", 1)
        head = _DESC_META_RE.sub(_strip_known_desc_suffix, head, count=1)
        t = head + sep + rest
    # analytics 只有注入器生成的完整精确片段、且紧贴 </body> 时才剔除；正文出现同片段不忽略。
    t = re.sub(re.escape(ACADEMIC_ANALYTICS_SNIPPET) + r"(?=</body>)", "", t, count=1)
    return t
try:
    import json as _json
    from pathlib import Path as _P
    LIT_GENERATED = str(_json.loads((_P(__file__).resolve().parent.parent / "data" / "literature.json").read_text(encoding="utf-8")).get("generated_at") or "")
except Exception:
    LIT_GENERATED = ""


def main() -> None:
    ap = argparse.ArgumentParser(description="学术研究页生成器")
    ap.add_argument("--check", action="store_true", help="只检查是否需要更新")
    args = ap.parse_args()

    doc = json.loads(SRC.read_text(encoding="utf-8"))
    new = build(doc)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    # 只比较实质内容：忽略导航/底部索引与自动日期字段（避免隔天生成日期 WIP 阻断发布）
    changed = substantive_text(new) != substantive_text(old)
    n = sum(len(s["items"]) for s in doc["sections"])
    print("=" * 68)
    print("学术研究页生成器（build_academic.py）")
    print("=" * 68)
    print(f"文献条目：{n} 条（中文 {sum(len(s['items']) for s in doc['sections'] if s['style']=='paper')} / 国际 {sum(len(s['items']) for s in doc['sections'] if s['style']=='list')}）")
    if args.check:
        print("需更新（实质内容变化）" if changed else "已是最新 ✅（仅日期/导航差异不算漂移）")
        if changed:
            sys.exit(1)
        return
    if changed:
        OUT.write_text(new, encoding="utf-8")
        print(f"[OK] 已生成 {OUT.relative_to(ROOT)}")
    else:
        print("无实质变化，跳过写入（不因日期翻转制造未审阅 WIP）")


if __name__ == "__main__":
    main()
