#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data/fact_cards.json 渲染成可引用事实卡，注入指定代表页（幂等）。

页面：history.html / live/setlists.html / vocal.html
位置：底部全站索引之前；不改变现有正文与导航。
样式：单独注入 <style id="fact-card-style">；表格带 caption/th scope，窄屏可横向滚动。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "fact_cards.json"
START = "<!-- FACT-CARD:START -->"
END = "<!-- FACT-CARD:END -->"
STYLE_START = '<style id="fact-card-style">'
STYLE_END = "</style>"

CSS = """<style id="fact-card-style">
.fact-card{max-width:1100px;margin:28px auto;padding:16px 20px;border:1px solid #e5d9c8;border-radius:12px;background:#fbf8f2;color:#2f2a24;line-height:1.75;box-sizing:border-box}
.fact-card-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:8px 16px;margin-bottom:10px}
.fact-card-eyebrow{font-size:12px;color:#a8323d;font-weight:700;letter-spacing:.04em}
.fact-card h2{font-size:19px;margin:3px 0 0;color:#2f2a24}
.fact-card-updated{font-size:12px;color:#5a5146}
.fact-card-scroll{overflow-x:auto;border:1px solid #e7ddcf;border-radius:8px;background:#fff}
.fact-card table{border-collapse:collapse;width:100%;min-width:880px;font-size:13.5px}
.fact-card caption{text-align:left;padding:9px 12px;color:#6b5b49;font-size:12.5px;background:#f7f1e7}
.fact-card th,.fact-card td{padding:9px 10px;border-bottom:1px solid #eee4d6;text-align:left;vertical-align:top}
.fact-card th{white-space:nowrap;color:#5a4b3b;background:#faf5ec;font-weight:700}
.fact-card tr:last-child td{border-bottom:0}
.fact-card .fc-name{font-weight:700;color:#2f2a24;min-width:100px}
.fact-card .fc-value{font-weight:700;color:#a8323d;min-width:130px}
.fact-card .fc-small{font-size:12.5px;color:#5b5146}
.fact-card-note{font-size:12px;color:#776b5e;margin:8px 0 0}
@media(max-width:700px){.fact-card{padding:13px 12px;margin:20px auto}.fact-card h2{font-size:17px}}
</style>"""


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""), quote=True)


def render(card: dict) -> str:
    cid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(card.get("key") or "card"))
    title_id = f"fact-card-title-{cid}"
    rows = []
    for f in card.get("facts") or []:
        rows.append(
            "<tr>"
            f'<td class="fc-name">{esc(f.get("name"))}</td>'
            f'<td class="fc-value">{esc(f.get("value"))}</td>'
            f'<td class="fc-small">{esc(f.get("caliber"))}</td>'
            f'<td class="fc-small">{esc(f.get("date_range"))}</td>'
            f'<td class="fc-small">{esc(f.get("source"))}</td>'
            f'<td class="fc-small">{esc(f.get("evidence_level"))}</td>'
            f'<td class="fc-small">{esc(f.get("limitation"))}</td>'
            "</tr>"
        )
    return (
        f'{START}\n<section class="fact-card" data-fact-card="{esc(cid)}" aria-labelledby="{title_id}">\n'
        '  <div class="fact-card-head"><div>'
        f'<div class="fact-card-eyebrow">{esc(card.get("eyebrow"))}</div>'
        f'<h2 id="{title_id}">{esc(card.get("title"))}</h2></div>'
        f'<div class="fact-card-updated">更新日期：{esc(card.get("updated_at"))}</div></div>\n'
        '  <div class="fact-card-scroll" role="region" aria-label="事实卡数据表" tabindex="0">\n'
        '  <table><caption>王晰数字档案 · 可引用事实卡（数字来自站内数据源）</caption>\n'
        '  <thead><tr><th scope="col">事实名称</th><th scope="col">数据值</th><th scope="col">统计口径</th>'
        '<th scope="col">数据时间范围</th><th scope="col">来源</th><th scope="col">证据等级</th><th scope="col">研究局限</th></tr></thead>\n'
        '  <tbody>\n    ' + "\n    ".join(rows) + '\n  </tbody></table></div>\n'
        '  <p class="fact-card-note">引用请带口径与日期；完整边界见 <a href="/policy.html">引用与数据政策</a>。</p>\n'
        f'</section>\n{END}'
    )


def main() -> int:
    if not DATA.exists():
        print("[fact-cards] 缺少 data/fact_cards.json，请先运行 build_fact_cards.py")
        return 1
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    cards = payload.get("cards") or []
    done, skipped, missing = [], [], []
    for card in cards:
        rel = card.get("page")
        p = ROOT / rel if rel else None
        if not p or not p.exists():
            missing.append(rel or "?")
            continue
        s = p.read_text(encoding="utf-8")
        block = render(card)
        # 替换已有块（含旧版本），否则插到全站索引之前
        pat = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
        if pat.search(s):
            s2 = pat.sub(lambda _: block, s, count=1)
        elif "<!-- FOOTER_NAV_START -->" in s:
            s2 = s.replace("<!-- FOOTER_NAV_START -->", block + "\n<!-- FOOTER_NAV_START -->", 1)
        elif "</body>" in s:
            s2 = s.replace("</body>", block + "\n</body>", 1)
        else:
            missing.append(rel + " (无插入锚点)")
            continue
        # 样式：更新/插入到 head
        style_pat = re.compile(re.escape(STYLE_START) + r".*?" + re.escape(STYLE_END), re.S)
        if style_pat.search(s2):
            s2 = style_pat.sub(lambda _: CSS, s2, count=1)
        elif "</head>" in s2:
            s2 = s2.replace("</head>", CSS + "\n</head>", 1)
        else:
            missing.append(rel + " (无 </head>)")
            continue
        if s2 != s:
            p.write_text(s2, encoding="utf-8")
            done.append(rel)
        else:
            skipped.append(rel)
    print(f"[fact-cards] 写入/更新 {len(done)} 页，无变化 {len(skipped)} 页，缺失 {len(missing)} 页")
    if missing:
        print("  missing:", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
