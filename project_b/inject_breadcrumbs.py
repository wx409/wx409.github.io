#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为核心档案页注入 BreadcrumbList JSON-LD（幂等，不重复注入）。

- 已有 BreadcrumbList 的页面（about/jazz）原样保留；
- 只处理明确列出的核心页面；页面不存在则跳过；
- 由 deploy_all.py 在页面生成之后、audit_jsonld.py 之前调用；
- 不修改正文，只在 </head> 前插入结构化数据。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://wx409.github.io"

# rel: [(名称, 绝对 URL), ...]
TRAILS = {
    "works.html": [("首页", f"{SITE}/"), ("音乐作品", f"{SITE}/works.html")],
    "songs.html": [("首页", f"{SITE}/"), ("音乐作品", f"{SITE}/works.html"), ("歌曲库", f"{SITE}/songs.html")],
    "discography.html": [("首页", f"{SITE}/"), ("音乐作品", f"{SITE}/works.html"), ("作品百科", f"{SITE}/discography.html")],
    "live.html": [("首页", f"{SITE}/"), ("现场演出", f"{SITE}/live.html")],
    "live-reviews.html": [("首页", f"{SITE}/"), ("现场演出", f"{SITE}/live.html"), ("现场实录", f"{SITE}/live-reviews.html")],
    "live/setlists.html": [("首页", f"{SITE}/"), ("现场演出", f"{SITE}/live.html"), ("全部歌单", f"{SITE}/live/setlists.html")],
    "history.html": [("首页", f"{SITE}/"), ("人物档案", f"{SITE}/history.html"), ("生涯时间线", f"{SITE}/history.html")],
    "timeline.html": [("首页", f"{SITE}/"), ("人物档案", f"{SITE}/history.html"), ("时间线", f"{SITE}/timeline.html")],
    "vocal.html": [("首页", f"{SITE}/"), ("声学研究", f"{SITE}/vocal.html")],
    "voice.html": [("首页", f"{SITE}/"), ("声学研究", f"{SITE}/vocal.html"), ("音域实测", f"{SITE}/voice.html")],
    "stage.html": [("首页", f"{SITE}/"), ("声学研究", f"{SITE}/vocal.html"), ("现场实测", f"{SITE}/stage.html")],
    "skill.html": [("首页", f"{SITE}/"), ("声学研究", f"{SITE}/vocal.html"), ("唱功实测", f"{SITE}/skill.html")],
    "academic.html": [("首页", f"{SITE}/"), ("声学证据", f"{SITE}/acoustic-v1.html"), ("学术研究", f"{SITE}/academic.html")],
    "research.html": [("首页", f"{SITE}/"), ("声学证据", f"{SITE}/acoustic-v1.html"), ("研究证据", f"{SITE}/research.html")],
    "community.html": [("首页", f"{SITE}/"), ("参与与勘误", f"{SITE}/community.html")],
    "qa.html": [("首页", f"{SITE}/"), ("问答库", f"{SITE}/qa.html")],
    "policy.html": [("首页", f"{SITE}/"), ("关于本站", f"{SITE}/about.html"), ("引用与数据政策", f"{SITE}/policy.html")],
    "songs-shows.html": [("首页", f"{SITE}/"), ("数据与知识库", f"{SITE}/songs-shows.html"), ("歌曲×场次索引", f"{SITE}/songs-shows.html")],
    "story.html": [("首页", f"{SITE}/"), ("数据与知识库", f"{SITE}/story.html"), ("数据故事", f"{SITE}/story.html")],
    "data-timeline.html": [("首页", f"{SITE}/"), ("数据与知识库", f"{SITE}/data-timeline.html"), ("数据时间线", f"{SITE}/data-timeline.html")],
}


def build_ld(trail: list[tuple[str, str]]) -> str:
    items = []
    for i, (name, url) in enumerate(trail, 1):
        items.append({"@type": "ListItem", "position": i, "name": name, "item": url})
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    return '<script type="application/ld+json">\n' + json.dumps(data, ensure_ascii=False, indent=2) + "\n</script>\n"


def main() -> int:
    done, skipped, missing = [], [], []
    for rel, trail in TRAILS.items():
        p = ROOT / rel
        if not p.exists():
            missing.append(rel)
            continue
        s = p.read_text(encoding="utf-8")
        if '"BreadcrumbList"' in s or "'BreadcrumbList'" in s:
            skipped.append(rel)
            continue
        if "</head>" not in s:
            missing.append(rel + " (no </head>)")
            continue
        s = s.replace("</head>", build_ld(trail) + "</head>", 1)
        p.write_text(s, encoding="utf-8")
        done.append(rel)
    print(f"[breadcrumb] 新增 {len(done)} 页，已有跳过 {len(skipped)} 页，缺失/无法处理 {len(missing)} 页")
    if done:
        print("  done:", ", ".join(done))
    if missing:
        print("  missing:", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
