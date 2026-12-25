#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fill_meta_h1.py —— 批量补齐 description（≥80 字）与 <h1>

适用范围：仓库根目录 *.html + stories/story-*.html（跳过 share-* 跳转桩、404、noindex 页与全部旧声学隔离页）
规则：
  · 场次故事页：只从可核演出/歌单/公开观众材料字段生成安全 description；旧读数词一律不进入 meta。
  · 其他页：description 缺失或 < 80 字 → 用 h1/首段/正文前几句拼一条 80–155 字；无 h1 则补。
  · 旧声学 quarantine 页：完全跳过（不写 meta/h1/robots）。
幂等：已有合格的不动。写回前打印改动统计。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_NAMES = {"404.html", "live_template.html", "index.html.bak"}
import sys as _sys
_here = str(Path(__file__).resolve().parent)
if _here not in _sys.path:
    _sys.path.insert(0, _here)
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402
import story_meta  # noqa: E402


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def _set_description(h: str, new_desc: str) -> str:
    new_desc = new_desc.replace('"', "&quot;")
    m = re.search(r'(<meta\s+name="description"\s+content=")[^"]*(")', h, re.I)
    if m:
        return h[:m.start()] + m.group(1) + new_desc + m.group(2) + h[m.end():]
    return h.replace("<head>", f'<head>\n<meta name="description" content="{new_desc}">', 1)


def main() -> int:
    pages = []
    for p in list(ROOT.glob("*.html")) + list(ROOT.glob("stories/*.html")):
        if p.name in SKIP_NAMES or p.name.startswith("share-"):
            continue
        if legacy.is_quarantined_path(p, ROOT):
            continue
        pages.append(p)
    desc_fixed = h1_fixed = 0
    for p in pages:
        h = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r'name="robots"[^>]*noindex', h, re.I) or 'http-equiv="refresh"' in h[:1200]:
            continue
        orig = h
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        title = clean(t.group(1)) if t else p.stem
        h1m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S | re.I)
        h1_text = clean(h1m.group(1)) if h1m else ""

        # ---- h1 ----
        if not h1_text:
            head_text = title.split("｜")[0].strip() or p.stem
            block = f'<h1 style="font-size:1.6em;line-height:1.35;margin:18px 0 10px">{head_text}</h1>'
            for pat in (r'(<div class="wrap"[^>]*>)', r"(<main[^>]*>)", r"(<article[^>]*>)"):
                m = re.search(pat, h, re.I)
                if m:
                    h = h[: m.end()] + "\n" + block + h[m.end():]
                    break
            else:
                m = re.search(r"<body[^>]*>", h, re.I)
                if m:
                    h = h[: m.end()] + "\n" + block + h[m.end():]
            if h != orig:
                h1_fixed += 1
            h1_text = head_text

        # ---- description ----
        dm = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', h, re.I)
        desc = clean(dm.group(1)) if dm else ""
        is_story = p.parent.name == "stories" and p.name.startswith("story-")
        if is_story:
            # 已有合格安全描述（如沉响专题两页）保持不动；仅补缺失描述或替换旧读数描述。
            if (not desc) or story_meta.has_old_reading(desc):
                new_desc = story_meta.description_for_story_html(h)
                h = _set_description(h, new_desc)
                desc_fixed += 1
        elif p.parent.name == "stories":
            # 目录页有自己的受控生成器（build_stories_index.py），不在此用正文抽取覆写。
            pass
        elif not desc:
            body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
            body = re.split(r"<footer", body, flags=re.I)[0]
            body = re.sub(r"<h1[^>]*>.*?</h1>", " ", body, flags=re.S | re.I)
            body = clean(body)
            body = re.sub(r"^.*?</head>", "", body, flags=re.S)
            snippet = re.sub(r"^[：:，,。.\s]+", "", body)[:110]
            cand = f"{h1_text}：{snippet}" if snippet else h1_text
            if len(cand) < 80:
                cand += "。记录可核查的曲目、时间、来源与口径，便于检索与引用。"
            new_desc = cand[:155]
            h = _set_description(h, new_desc)
            desc_fixed += 1
        if h != orig:
            p.write_text(h, encoding="utf-8")
    print(f"扫描 {len(pages)} 页：补/修 description {desc_fixed} 页，补 h1 {h1_fixed} 页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
