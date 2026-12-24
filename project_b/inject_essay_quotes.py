# -*- coding: utf-8 -*-
"""把歌迷赏析精彩句注入两处（标记块，幂等）：
  ① 旧版首页原貌 legacy-home.html「歌迷赏析摘录」——标注「歌迷赏析摘录」，不冒充观众repo；
     根 index.html 是新版资料馆入口（VNext 生成器保护），不注入旧区块。
  ② 巡演页 live/*.html——该页歌单含某曲目时，在「数据效应」前插入该曲赏析摘录。

数据源：data/essay_quotes.json（人工精选，作者授权引用；全文仅本地留存）
用法：python -X utf8 project_b/inject_essay_quotes.py [--check]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "essay_quotes.json"
# 旧版首页原貌保存在 legacy-home.html；根 index.html 由 VNext 生成器保护，不在这里注入旧区块。
INDEX = ROOT / "legacy-home.html"
LIVE = ROOT / "live"

IDX_START = "<!-- ESSAY-QUOTES-INDEX:START（由 project_b/inject_essay_quotes.py 生成，勿手改）-->"
IDX_END = "<!-- ESSAY-QUOTES-INDEX:END -->"
LIVE_START = "<!-- ESSAY-QUOTES-LIVE:START（同上，勿手改）-->"
LIVE_END = "<!-- ESSAY-QUOTES-LIVE:END -->"


def esc(t: str) -> str:
    return html.escape(str(t or ""), quote=True)


def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def block_index(items: list[dict]) -> str:
    rows = [IDX_START]
    for it in items:
        pub = f' · {esc(it["published"])}' if it.get("published") else ""
        rows.append(
            '<article class="quote-item" data-source-level="oral">'
            f'<blockquote><p>"{esc(it["punch"])}"</p>'
            f'<small>— 歌迷赏析《{esc(it["source_title"])}》，{esc(it["author"])}，2024.07</small></blockquote>'
            f'<span class="source-verification">来源：《{esc(it["song"])}》曲目赏析（曲目级文本分析{pub}）'
            f' · 作者授权引用，全文仅本地留存 <span class="src-badge oral">歌迷赏析</span></span>'
            '</article>')
    rows.append(IDX_END)
    return "\n".join(rows)


def normalized(title):
    import unicodedata
    text = unicodedata.normalize("NFKC", title).strip()
    if text.startswith("《") and text.endswith("》") and text.count("《")==1:
        text=text[1:-1].strip()
    return " ".join(text.casefold().split())


def page_map(shows):
    by_file = {"hui-回-广州-2026.html":"2026-08-23", "hui-回-重庆-2026.html":"2026-06-13"}
    for path in LIVE.glob("t*-*.html"):
        match = re.fullmatch(r"t(\d+)-(.+)-(\d{4})(\d\d)(\d\d)\.html",path.name)
        if not match:
            continue
        tour,city,y,m,d=match.groups()
        date=f"{y}-{m}-{d}"
        row=shows.get(date,{})
        if row.get("city")==city and row.get("tour")=="一二三四五六"[int(tour)-1]+"巡":
            by_file[path.name]=date
    for name,date in by_file.items():
        if date not in shows or not (LIVE/name).is_file() or shows[date]["city"] not in name:
            raise ValueError("Unresolved live page "+name)
    return by_file


def eligible(item,titles):
    key=normalized(item["song"])
    # No substring, album, category or component-of-medley inference.
    if not key or key in ("夜","“慢系列”","专辑b面图景"):
        return False
    if item.get("version_id") or item.get("work_id"):
        return False  # requires a separately reviewed identity join
    return key in {normalized(t) for t in titles}


def block_live(titles: list[str], items: list[dict]) -> str | None:
    hits = [it for it in items if eligible(it,titles)]
    if not hits:
        return None
    rows = [LIVE_START, '<h2>📖 曲目赏析摘录（歌迷评论）</h2>',
            '<p style="font-size:13px;color:#777;">以下为同名作品的一般赏析，未核定为本场演唱版本或到场反馈。'
            '仅选录获授权片段。</p>', '<ul>']
    for it in hits:
        pub = f' · {esc(it["published"])}' if it.get("published") else ""
        rows.append(f'<li>《{esc(it["song"])}》—— «{esc(it["quote"])}»'
                    f'<br><span style="color:#888;font-size:12px">摘自《{esc(it["source_title"])}》，'
                    f'{esc(it["author"])}{pub}</span></li>')
    rows.append('</ul>')
    rows.append(LIVE_END)
    return "\n".join(rows)


def inject_index(doc: dict, check: bool) -> str:
    if not INDEX.exists():
        return "legacy-home.html：不存在，跳过首页听众说注入（根 index.html 受 VNext 保护）"
    src = INDEX.read_text(encoding="utf-8")
    items = [it for it in doc["items"] if it.get("on_index")]
    block = block_index(items)
    if IDX_START in src and IDX_END in src:
        new = re.sub(re.escape(IDX_START) + r".*?" + re.escape(IDX_END), block, src, flags=re.S)
    else:
        anchor = "<h3>听众说</h3>"
        i = src.find(anchor)
        if i >= 0:
            j = src.find("</section>", i)
            if j < 0:
                j = src.find("<h2", i)
            if j < 0:
                raise SystemExit(f"{INDEX.name} 未找到「听众说」段落边界")
            new = src[:j] + block + "\n" + src[j:]
        else:
            # 实际路由：新版根 index.html 不承载旧听众说；旧版原貌在 legacy-home.html。
            # 首次注入发生在 build_compact 重建之前时，旧快照可能只有「全站检索」锚点，
            # 或已经带有空的 ESSAY-QUOTES-INDEX 标记（上一步处理）。这里按实际锚点插入，
            # 不再误报 index.html 未找到「听众说」。
            for fallback in ("<h2>全站检索</h2>", "<h2>七个入口"):
                j = src.find(fallback)
                if j >= 0:
                    new = src[:j] + block + "\n" + src[j:]
                    break
            else:
                if "<!-- NAV_END -->" in src:
                    j = src.find("<!-- NAV_END -->") + len("<!-- NAV_END -->")
                    new = src[:j] + "\n" + block + src[j:]
                else:
                    raise SystemExit(f"{INDEX.name} 未找到「听众说」/「全站检索」/导航锚点")
    if new != src and not check:
        INDEX.write_text(new, encoding="utf-8", newline="")
    return f"{INDEX.name}：{'更新' if new != src else '无变化'}（{len(items)} 条）"


def inject_live(doc: dict, check: bool) -> list[str]:
    out = []
    shows=json.loads((ROOT/"data/setlists.json").read_text(encoding="utf8"))["setlists"]
    for filename,date in sorted(page_map(shows).items()):
        p=LIVE/filename
        src = p.read_text(encoding="utf-8")
        block = block_live([x["title"] for x in shows[date]["songs"]], doc["items"])
        if block is None:
            if LIVE_START in src:
                new = re.sub(re.escape(LIVE_START) + r".*?" + re.escape(LIVE_END), "", src, flags=re.S)
                if new != src and not check:
                    p.write_text(new, encoding="utf-8", newline="")
                out.append(f"{p.name}：移除（歌单无匹配曲目）")
            continue
        if LIVE_START in src and LIVE_END in src:
            new = re.sub(re.escape(LIVE_START) + r".*?" + re.escape(LIVE_END), block, src, flags=re.S)
        else:
            m = re.search(r"<h2>📊 数据效应", src)
            if not m:
                m = re.search(r"<h2>[^<]*歌单", src)
            if not m:
                out.append(f"{p.name}：跳过（未找到插入锚点）")
                continue
            new = src[:m.start()] + block + "\n" + src[m.start():]
        if new != src and not check:
            p.write_text(new, encoding="utf-8", newline="")
        out.append(f"{p.name}：{'更新' if new != src else '无变化'}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    doc = load()
    print("[歌迷赏析摘录注入]", "（check 模式，不写盘）" if a.check else "")
    print(" ", inject_index(doc, a.check))
    for line in inject_live(doc, a.check):
        print(" ", line)
    print(f"  数据源 data/essay_quotes.json：{len(doc['items'])} 条（首页精选 {sum(1 for i in doc['items'] if i.get('on_index'))} 条）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
