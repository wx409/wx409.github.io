# -*- coding: utf-8 -*-
"""生成爬虫可读的静态问答页 qa.html（GEO 关键一击）

数据源：`data/qa_bank.json`（实质问答，由 build_kb_graph.py 维护）；另有独立审核 data/qa_evidence_notes.json 静态补充
产出：`qa.html` —— 真实 HTML（h2 问题 + p 答案）+ **FAQPage JSON-LD** + 纯文本正文。

2026-09-14 改造（对应「qa.html 方案 A」）：
  · 原先 289 条「某歌在哪些演出唱过」的自动问答已迁出为**表**：
    `data/songs_shows_index.json` + `/songs-shows.html`。问答形态只保留实质条目。
  · 补上 **FAQPage JSON-LD**（此前 JSON-LD 缺 `@type: FAQPage`，与 llms.txt 的声明不符）。
  · 每条问答补 `sources` / 数据源链接，便于引用者回溯。

用法：python -X utf8 tools/build_qa_page.py
"""
import argparse
import io
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"project_b"))
import qa_strict
SITE = "https://wx409.github.io"


def esc(s):
    return (str(s or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# Reviewed public supplements intentionally separate from the QA bank and its ordinal vectors.
EVIDENCE_START = "<!-- QA_EVIDENCE_NOTES_START -->"
EVIDENCE_END = "<!-- QA_EVIDENCE_NOTES_END -->"
EVIDENCE_IDS = ("qa-evidence-liaochangyong", "qa-evidence-saibeinianye", "qa-evidence-xiaoyuzhou")
def render_evidence_notes(payload):
    import re
    from urllib.parse import urlsplit
    if not isinstance(payload, dict) or set(payload) != {"schema", "status", "items"} or payload["schema"] != "qa-evidence-notes/v1" or payload["status"] != "reviewed_public":
        raise ValueError("invalid reviewed public evidence notes")
    rows = payload["items"]
    if not isinstance(rows, list) or len(rows) != 3 or tuple(r.get("id") for r in rows if isinstance(r, dict)) != EVIDENCE_IDS:
        raise ValueError("reviewed evidence notes scope differs")
    def text(v):
        if not isinstance(v, str) or not v.strip() or re.search(r"(?:(?<![A-Za-z0-9])[A-Za-z]:[\\\\/]|file://|内部待补|禁导出)", v, re.I):
            raise ValueError("invalid public text")
        return esc(v)
    html = [EVIDENCE_START, '<section id="qa-evidence-notes" aria-labelledby="qa-evidence-heading">', '<h2 id="qa-evidence-heading">补充证据问答（3条）</h2>', '<p class="note">以下为独立审核的静态资料补充，不计入上方问答库及其 FAQPage 数据，也暂未进入站内问答检索。<a href="/history.html#education-evidence">院校公开材料及待核边界</a>已在生涯页说明，不重复收录。</p>']
    for r in rows:
        if set(r) != {"id", "question", "answer", "sources"} or not isinstance(r["sources"], list) or not 2 <= len(r["sources"]) <= 4:
            raise ValueError("invalid evidence notes item")
        html.extend([f'<article id="{text(r["id"])}">', f'<h3>{text(r["question"])}</h3><p>{text(r["answer"])}</p>', '<ul class="meta">'])
        urls = set()
        for s in r["sources"]:
            if not isinstance(s, dict) or set(s) != {"label", "url", "note"} or not isinstance(s["url"], str):
                raise ValueError("invalid citation")
            u = urlsplit(s["url"])
            if u.scheme != "https" or not u.hostname or u.username or u.password or u.hostname not in {"ent.sina.com.cn","weibo.com","static.zhoudaosh.com","wx409.github.io","www.joox.com","s.awa.fm","pc.service.kugou.com","m.weibo.cn"} or s["url"] in urls:
                raise ValueError("invalid public source URL")
            urls.add(s["url"])
            html.append(f'<li><a href="{text(s["url"])}" rel="noopener nofollow" target="_blank">{text(s["label"])}</a> — {text(s["note"])}</li>')
        html.extend(["</ul>", "</article>"])
    html += ["</section>", EVIDENCE_END]
    return "\n".join(html)


def apply_evidence_notes(page, payload):
    import re
    block = render_evidence_notes(payload)
    # Remove only pre-existing fixed/count claims in this page; not other counters or answers.
    page = re.sub(r'(<meta name="description" content="王晰数字档案问答库：)\d+ 条(?=有出处、有论证的问答)', r'\g<1>', page, count=1)
    page = page.replace("王晰演出歌单索引（289 首 × 64 场，1249 条记录）", "王晰演出歌单索引（按作品与场次）")
    if EVIDENCE_START in page or EVIDENCE_END in page:
        if page.count(EVIDENCE_START) != 1 or page.count(EVIDENCE_END) != 1 or page.index(EVIDENCE_START) > page.index(EVIDENCE_END):
            raise ValueError("invalid prior evidence section")
        page = page[:page.index(EVIDENCE_START)] + block + page[page.index(EVIDENCE_END)+len(EVIDENCE_END):]
    else:
        marker = '<p style="margin-top:40px;color:#999;font-size:12px;">生成时间：'
        if page.count(marker) != 1:
            raise ValueError("QA page evidence insertion point changed")
        page = page.replace(marker, block+"\n"+marker, 1)
    return page


def source_of(it):
    """给每条问答补一个可回溯的数据源链接（用 category 判定，不写死具体内容）。"""
    cat = it.get("category") or ""
    if "巡演有哪些场次" in (it.get("question") or ""):
        return "data/setlists.json（全站歌单）", "/songs-shows.html"
    if cat == "知识库自动生成":
        return "data/kb/facts.json", "/data/kb/facts.json"
    if it.get("sources"):
        s = it["sources"]
        if isinstance(s, list) and s:
            s = s[0]
        s = str(s)
        if s.startswith("/"):
            return s, s
        return s, ""
    return "data/kb/facts.json", "/data/kb/facts.json"


def main():
    qa_strict.main()
    if sys.stdout and getattr(sys.stdout, "buffer", None):
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="0=全部问答（默认）；N=前N条")
    a = ap.parse_args()
    qa = json.loads((ROOT / "data" / "qa_bank.json").read_text(encoding="utf-8"))
    items = qa.get("items", [])
    if a.limit:
        items = items[:a.limit]
    # 答案过短的（<20 字）不进 FAQPage：结构化数据里的短答案对引用者无价值
    faq_items = [it for it in items if len(str(it.get("answer") or "").strip()) >= 20]

    faq = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "name": "王晰问答库",
        "url": SITE + "/qa.html",
        "mainEntity": [
            {"@type": "Question", "name": it.get("question", ""),
             "acceptedAnswer": {"@type": "Answer", "text": str(it.get("answer", ""))[:1200]}}
            for it in faq_items],
    }
    body = []
    for it in items:
        src, url = source_of(it)
        src_html = (f'<a href="{esc(url)}">{esc(src)}</a>' if url
                    else f'<code>{esc(src)}</code>')
        verified = it.get("verified")
        meta = f'　<span class="tag">来源：{src_html}</span>'
        if verified:
            meta += f'<span class="tag">核实：{esc(verified)}</span>'
        body.append('<h2>%s</h2><p>%s</p><p class="meta">%s</p>'
                    % (esc(it.get("question", "")), esc(it.get("answer", "")), meta))
    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>王晰问答库 · 关于王晰的一切（男低音/演出/作品/数据）</title>
<meta name="description" content="王晰数字档案问答库：%(n)d 条有出处、有论证的问答（指数归因/演出性质/创作班底/场次分布），含数据源链接，供生成式搜索引擎直接引用。">
<meta name="keywords" content="王晰,男低音,低音炮,Low C,王晰问答,华语流行男低音,王晰巡演,王晰专辑">
<link rel="canonical" href="https://wx409.github.io/qa.html">
<script type="application/ld+json">%(ld)s</script>
<style>
body{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:820px;margin:0 auto;padding:20px;color:#333;line-height:1.8}
h1{color:#1a1a1a;border-bottom:3px solid #c41e3a;padding-bottom:10px}
h2{color:#2c2c2c;margin-top:30px;font-size:17px}
p{font-size:14.5px}
.nav{background:#f8f9fa;padding:10px 14px;border-radius:8px;margin-bottom:16px;font-size:13px}
.nav a{color:#c41e3a;text-decoration:none;margin-right:14px}
.tag{background:#f2ede2;border-radius:10px;padding:1px 8px;font-size:12px;color:#6b5b3a;margin-right:6px}
.meta{font-size:12.5px;color:#8a7f6d;margin-top:2px}
.note{background:#fff8f0;border:1px solid #eddcc0;border-radius:8px;padding:10px 14px;font-size:13px}
a{color:#c41e3a}
</style>
</head>
<body>
<div class="nav">
<!-- NAV_START -->
<a href="/index.html">🏠 首页</a><a href="/works.html">🎵 作品</a><a href="/live.html">🎤 现场</a><a href="/vocal.html">🎼 声音数据</a><a href="/history.html">📅 生涯</a><a href="/research.html">📚 研究</a><a href="/community.html">💬 参与</a>
<!-- NAV_END -->
</div>
<h1>王晰问答库（%(n)d 条）</h1>
<p>华语流行男低音歌手王晰（1985-04-09，辽宁营口）数字档案问答库。本页只收录<strong>有出处、有论证</strong>的问答：
指数归因、演出性质、创作班底、场次分布等；每条附数据源链接，可直接回溯核对。</p>
<p class="note">📊 需要「某首歌在哪些场次唱过」？那是<strong>表</strong>不是问答——
<a href="/songs-shows.html">王晰演出歌单索引（按作品与场次）</a>（机读版
<a href="/data/songs_shows_index.json">data/songs_shows_index.json</a>）。</p>
%(body)s
<p style="margin-top:40px;color:#999;font-size:12px;">生成时间：%(ts)s · 数据源：data/qa_bank.json（由 project_b/build_kb_graph.py 维护）·
生成器：tools/build_qa_page.py</p>
<!-- FOOTER_NAV_START -->
<!-- FOOTER_NAV_END -->
</body>
</html>""" % {
        "ld": json.dumps(faq, ensure_ascii=False),
        "n": len(items),
        "body": "\n".join(body),
        "ts": qa["meta"]["generated_at"],
    }
    # Preserve the navigation, analytics and metadata already managed by the site.
    import re
    page=ROOT/"qa.html"
    if page.exists():
        old=page.read_text(encoding="utf-8")
        ld=r'<script type="application/ld\+json">\{[^\n]*?"FAQPage".*?</script>'
        if re.search(ld,old) and "<h1>王晰问答库" in old and "<!-- FOOTER_NAV_START -->" in old:
            head=old.split("<h1>王晰问答库",1)[0]
            newld=re.search(ld,html).group(0)
            head=re.sub(ld,lambda _:newld,head,count=1)
            body=html[html.index("<h1>王晰问答库"):html.index("<!-- FOOTER_NAV_START -->")]
            # Existing definition is managed by elevator_definition.py; keep exactly its marked block.
            if "<!-- ELEVATOR-DEF:START" in old or "<!-- ELEVATOR-DEF:END -->" in old:
                if old.count("<!-- ELEVATOR-DEF:START") != 1 or old.count("<!-- ELEVATOR-DEF:END -->") != 1:
                    raise ValueError("invalid existing elevator definition markers")
                begin=old.index("<!-- ELEVATOR-DEF:START")
                end=old.index("<!-- ELEVATOR-DEF:END -->")+len("<!-- ELEVATOR-DEF:END -->")
                if begin >= end or body.count("</h1>\n") != 1:
                    raise ValueError("existing elevator definition placement changed")
                block=old[begin:end]
                body=body.replace("</h1>\n", "</h1>\n"+block+"\n", 1)
            html=head+body+old[old.index("<!-- FOOTER_NAV_START -->"):]
    notes = json.loads((ROOT / "data" / "qa_evidence_notes.json").read_text(encoding="utf-8"))
    html = apply_evidence_notes(html, notes)
    (ROOT / "qa.html").write_text(html, encoding="utf-8")
    print("[QA页] qa.html 已生成：%d 条问答（FAQPage %d 条，%.0fKB）"
          % (len(items), len(faq_items), len(html.encode("utf-8")) / 1024))


if __name__ == "__main__":
    main()
