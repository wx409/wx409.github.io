# -*- coding: utf-8 -*-
"""Safe meta descriptions for show story pages.

Only verifiable performance metadata / setlist count / public audience materials
(audience text feedback, public videos, official & media records) may be used.
Retired acoustic measurement readings (旧读数/稳定音/Hz 等) must never enter meta
description as current facts.
"""
from __future__ import annotations

import html as _html
import re

# Terms tied to retired acoustic metrics that must not be treated as current meta facts.
OLD_READING_RE = re.compile(r"读数|稳定音|最高音|最低音|声学|音高|测量|Hz|HNR|B1|F5|八度")
_SAFE_TERMS = ("演出", "歌单", "观众", "公开")


def has_old_reading(text: str) -> bool:
    return bool(OLD_READING_RE.search(text or ""))


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", str(text or "")))).strip()


def safe_description(title: str, venue: str = "", date: str = "", song_count=None,
                     audience_text=None, public_video=None, official=None) -> str:
    title = clean(title)
    venue = clean(venue)
    date = clean(date)
    if title and date and date not in title:
        title = f"{title} {date}"
    head = f"{title}｜{venue}" if venue else title
    parts = [f"{head}："]
    if song_count is not None:
        parts.append(f"本场登记歌单 {int(song_count)} 首")
    else:
        parts.append("本场演出登记歌单")
    extra = []
    if audience_text is not None:
        extra.append(f"可核观众文本反馈 {int(audience_text)} 条")
    if public_video:
        extra.append(f"公开视频 {int(public_video)} 条")
    if official:
        extra.append(f"官方/媒体记录 {int(official)} 条")
    text = parts[0] + parts[-1]
    if extra:
        text += "，" + "、".join(extra)
    text += "。附演出时间、歌单与公开材料出处，供按日期和城市回查。"
    return text[:155]


def parse_story_html(page: str) -> dict:
    """Parse an already-rendered story page for safe public fields only."""
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S | re.I)
    title = clean(h1.group(1)) if h1 else ""
    meta = re.search(r'<p class="meta">([^<]*)</p>', page, re.I)
    date = venue = ""
    if meta:
        bits = [clean(x) for x in meta.group(1).split("｜")]
        if bits:
            date = bits[0]
        if len(bits) > 1 and not bits[1].startswith("数据截至"):
            venue = bits[1]
    plain = clean(page)
    m = re.search(r"登记曲目\s*(\d+)\s*首", plain)
    song_count = int(m.group(1)) if m else None
    m = re.search(r"观众(?:文本)?反馈共\s*(\d+)\s*条", plain)
    audience = int(m.group(1)) if m else None
    m = re.search(r"另有公开视频\s*(\d+)\s*条", plain)
    public_video = int(m.group(1)) if m else 0
    m = re.search(r"官方(?:/|／)媒体记录\s*(\d+)\s*条", plain)
    official = int(m.group(1)) if m else 0
    return {"title": title, "venue": venue, "date": date, "song_count": song_count,
            "audience_text": audience, "public_video": public_video, "official": official}


def description_for_story_html(page: str) -> str:
    f = parse_story_html(page)
    return safe_description(f["title"], f["venue"], f["date"], f["song_count"],
                            f["audience_text"], f["public_video"], f["official"])


def validate_description(desc: str) -> list[str]:
    errs = []
    if not desc or len(desc) < 30:
        errs.append("description 过短/缺失")
    if has_old_reading(desc):
        errs.append("description 出现旧声学读数词")
    if not any(k in desc for k in _SAFE_TERMS):
        errs.append("description 缺少可核演出/歌单/公开材料语义")
    return errs


def sanitize_story_body(page: str) -> str:
    """Remove withdrawn acoustic measurements from rendered story body.

    Keeps verifiable performance metadata, setlist count, public audience materials,
    navigation/footer/analytics/structured data intact; marks retired acoustic readings
    as historical-only (never current capability evidence).
    """
    t = page
    # 第一幕：旧“能对上读数的素材”句改为中性事实说明（保留登记曲目/城市原句）。
    t = re.sub(r"现场层里能对上读数的素材.*?。", "本页记录本场登记歌单、演出事实与公开观众材料。", t, count=1, flags=re.S)
    # 移除旧可用素材规模图（含旧读数素材口径）。
    def _drop_old_fig(m):
        s = m.group(0)
        return "" if ("可用素材" in s or "能测的只有拿到音轨" in s) else s
    t = re.sub(r"<figure>.*?</figure>", _drop_old_fig, t, flags=re.S)
    # 第二幕整段替换为严格限用声明（移除旧最低/最高稳定音、Hz、HNR、跨度等旧读数与自动切分旧表）。
    note = (
        '<h2>二 · 中场</h2>\n'
        '<p>旧版现场声学测量结果已停止现行引用，不作为本场能力结论；'
        '现行声学口径仅见 <a href="/acoustic-v1.html">《王晰声学数据可用版 v1.0（严格限用版）》</a>。</p>\n'
    )
    t2, n = re.subn(r"<h2>\s*二\s*·\s*中场\s*</h2>.*?(?=<h2>\s*三\s*·\s*结尾\s*</h2>)", note, t, count=1, flags=re.S)
    if n:
        t = t2
    else:
        t = re.sub(r"<p>这一场测到的最低稳定音是.*?</p>\s*", "", t, flags=re.S)
        t = re.sub(r"<p>本场未采集：没有可用的低音读数。</p>\s*", "", t, flags=re.S)
    # 旧声学证据行改为歌单/公开材料来源（不改正文其它事实）。
    t = re.sub(
        r'<p class="meta">证据：setlists\.json#([^；<]*)；archive_stage_tour\.json#rows\[date=[^\]]*\]</p>',
        r'<p class="meta">证据：setlists.json#\1；演出事实与公开观众材料出处见第三幕。</p>', t)
    return t
