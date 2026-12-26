# -*- coding: utf-8 -*-
"""Public music topics for VNext: validate the single public data file and render static pages.

Only the approved public projection (data/vnext/music_topics.json) is read here.
No private case data, platform IDs, credit lists, private paths or unreviewed review text enter the output.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

SITE = "https://wx409.github.io/"
TOPICS_BASE = SITE + "vnext/topics/"
PUBLIC_TOPICS_REL = "data/vnext/music_topics.json"

TOP_KEYS = {"schema", "status", "checked_at", "topics", "sources"}
TOPIC_KEYS = {"id", "title", "question", "summary", "lead", "sections", "source_ids", "related", "limitations"}
SECTION_KEYS = {"heading", "paragraphs"}
PARA_KEYS = {"kind", "kind_label", "text", "source_ids"}
SOURCE_KEYS = {"id", "name", "date", "type", "type_label", "access_label", "url", "supports"}
KIND_LABELS = {
    "documented_fact": "节目记录中的事实",
    "reported_fact": "公开报道 / 材料中的事实",
    "editorial_reading": "编辑解读",
}
TYPE_LABELS = {
    "official_program": "官方节目页 / 节目记录",
    "media_report": "媒体同期报道",
    "retrospective_report": "媒体回顾报道",
    "artist_interview": "本人专访 / 访谈",
    "release_promotion": "发行方介绍（非独立评论）",
    "release_catalog": "数字发行平台著录（非独立评论）",
    "producer_shownotes": "节目方节目单 / 简介（非逐字稿）",
    "program_promotion": "节目方宣传介绍（非独立评价）",
    "context_report": "背景 / 诗歌解读（非音乐评论）",
    "program_preview": "节目方播前宣传稿",
}
ACCESS_LABELS = {
    "已读取正文", "可读检索正文片段", "检索正文片段（直接访问受限）",
    "节目单 / 简介可读片段（单集原页待核；非逐字稿）",
    "已核对视频字幕片段（非全程逐字稿）",
}
RESTRICTED_TERMS = (
    "\u970d\u5706\u5143", "\u8c37\u5cf0", "\u5468\u6df1",
    "\u6050\u6015\u5c31\u662f\u5b64\u672c", "\u6700\u9ad8\u7a33\u5b9a\u97f3", "\u6700\u4f4e\u7a33\u5b9a\u97f3",
    "\u5168\u7403\u552f\u4e00", "\u4e16\u754c\u7b2c\u4e00", "\u5168\u7403\u7b2c\u4e00", "\u552f\u4e00\u7537\u4f4e\u97f3",
    "61.5Hz", "706.0Hz", "61.5 Hz", "706.0 Hz", "72 \u9996\u5168\u91cf\u5b9e\u6d4b",
    "\u65e7\u53e3\u5f84", "\u5df2\u4f5c\u5e9f", "\u77ac\u65f6\u6700\u4f4e",
    "\u70b9\u8bc4\u539f\u6587", "\u70b9\u8bc4\u8f6c\u5199", "\u5236\u4f5c\u73ed\u5e95", "\u73ed\u5e95",
    "\u672c\u5730QQ", "QQ MID", "qq" + "_mid", "kugou" + "_hash",
    "case" + "_records", "geo" + "_questions", "credit" + "_status", "release" + "_catalog_date",
    "verify" + "_topic_draft", "topics" + "_candidate",
    "E:" + chr(92), "D:" + chr(92), "C:" + chr(92), "file" + "://", "127." + "0.0.1", "local" + "host",
    "<script", "<iframe", "<audio", "<video", "<img", "{{", "}}",
)
PROGRAM_DATES = {
    "CCTV-2021": "2021-01-30",
    "CCTV-2021-FULL": "2021-10-15",
    "CCTV-2022-FULL": "2022-04-03",
    "CCTV-2023": "2023-06-04",
}
BROADCAST_DATES = ("2021-01-30", "2022-04-03", "2023-06-04")
PROGRAM_CASE_IDS = ("CCTV-2021", "CCTV-2022-FULL", "CCTV-2023")

# Versioned approved-publication contract: adding a topic/source requires updating this
# explicit whitelist (topic order, per-topic paragraph + exact source-id contract, approved
# source-id set) rather than loosening validation to arbitrary fields/counts.
APPROVED_TOPIC_ORDER = ("low-voice-and-choice", "poetry-and-voice", "voice-as-instrument")
APPROVED_TOPIC_CONTRACTS = {
    "low-voice-and-choice": {
        "paragraphs": 9,
        "source_ids": ("QGS-0419", "SINA-20130423", "BW-20160221", "YCWB-20160220", "CNR-2016",
                       "PAPER-20181116", "X-2022", "DANDIAO-2025"),
        "related": ("poetry-and-voice",),
    },
    "poetry-and-voice": {
        "paragraphs": 7,
        "source_ids": ("CCTV-2021", "CCTV-2021-FULL", "PLA-2023", "CCTV-2022-FULL", "CCTV-2022-INTRO",
                       "CCTV-2023", "CCTV-2023-FULL", "RMZXW-20230604", "PAPER-20181116"),
        "related": ("low-voice-and-choice",),
    },
    "voice-as-instrument": {
        "paragraphs": 9,
        "source_ids": ("X-MAKING-2023", "X-LINE-2023", "CFLAC-20130605", "LONGYUAN-LOWC2",
                       "AVFLINE-20170109", "BJN-20171204", "BJD-20261011", "BJD-20261018",
                       "CFLAC-QGS-0515", "SYRB-20130522", "AUDIOMACK-LOWC-2014"),
        "related": ("low-voice-and-choice", "poetry-and-voice"),
    },
}
APPROVED_SOURCE_IDS = (
    "QGS-0419", "SINA-20130423", "BW-20160221", "YCWB-20160220", "CNR-2016", "PAPER-20181116",
    "X-2022", "DANDIAO-2025", "CCTV-2021", "CCTV-2021-FULL", "PLA-2023", "CCTV-2022-FULL",
    "CCTV-2022-INTRO", "CCTV-2023", "CCTV-2023-FULL", "RMZXW-20230604",
    "X-MAKING-2023", "X-LINE-2023", "CFLAC-20130605", "LONGYUAN-LOWC2", "AVFLINE-20170109",
    "BJN-20171204", "BJD-20261011", "BJD-20261018",
    "CFLAC-QGS-0515", "SYRB-20130522", "AUDIOMACK-LOWC-2014",
)
# Old two approved articles keep their original verification date; the newly approved third
# article carries the 2026-12-25 projection date. This keeps old two rendered pages byte-stable.
TOPIC_CHECKED_AT = {
    "low-voice-and-choice": "2026-12-24",
    "poetry-and-voice": "2026-12-24",
    "voice-as-instrument": "2026-12-25",
}


def approved_stats() -> dict:
    return {
        "topics": len(APPROVED_TOPIC_ORDER),
        "paragraphs": sum(c["paragraphs"] for c in APPROVED_TOPIC_CONTRACTS.values()),
        "sources": len(APPROVED_SOURCE_IDS),
        "program_cases": len(PROGRAM_CASE_IDS),
    }


def total_paras_for_topic(topic: dict) -> int:
    return sum(len(sec.get("paragraphs") or []) for sec in (topic.get("sections") or []) if isinstance(sec, dict))


class TopicDataError(ValueError):
    pass


def _fail(problems: list[str]) -> None:
    if problems:
        raise TopicDataError("；".join(problems[:12]))


def _strings(obj, path="", acc=None):
    if acc is None:
        acc = []
    if isinstance(obj, str):
        acc.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                acc.append(k)
            _strings(v, path, acc)
    elif isinstance(obj, list):
        for v in obj:
            _strings(v, path, acc)
    return acc


def _check_text(text: str, label: str, problems: list[str]) -> None:
    if not isinstance(text, str) or not text.strip():
        problems.append(f"{label} 为空")
        return
    for term in RESTRICTED_TERMS:
        if term in text:
            problems.append(f"{label} 出现禁止/私有词 {term!r}")
    if re.search(r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|file://|127\.0\.0\.1|<(?:img|audio|video|iframe|script|picture)\b)", text, re.I):
        problems.append(f"{label} 含私有路径或嵌入标签")
    if "{{" in text or "}}" in text:
        problems.append(f"{label} 含模板占位符")


def validate_public_topics(d: dict) -> dict:
    """Validate the single public projection. Raises TopicDataError on any structural/editorial violation."""
    problems: list[str] = []
    if not isinstance(d, dict):
        raise TopicDataError("公开专题数据必须是 JSON object")
    if set(d.keys()) != TOP_KEYS:
        problems.append(f"顶层字段必须严格为 {sorted(TOP_KEYS)}，实际 {sorted(d.keys())}")
    if d.get("schema") != "museum-music-topics-public/1":
        problems.append("schema 必须为 museum-music-topics-public/1")
    if d.get("status") != "published":
        problems.append("status 必须为 published")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("checked_at", ""))):
        problems.append("checked_at 必须为 YYYY-MM-DD")
    topics = d.get("topics")
    sources = d.get("sources")
    if not isinstance(topics, list) or not isinstance(sources, list):
        raise TopicDataError("topics/sources 必须为数组")
    if len(topics) != len(APPROVED_TOPIC_ORDER):
        problems.append(f"已批准专题必须为 {len(APPROVED_TOPIC_ORDER)} 篇，实际 {len(topics)}")
    if len(sources) != len(APPROVED_SOURCE_IDS):
        problems.append(f"已批准公开来源必须为 {len(APPROVED_SOURCE_IDS)} 个，实际 {len(sources)}")
    src_map = {}
    for i, s in enumerate(sources):
        if not isinstance(s, dict) or set(s.keys()) != SOURCE_KEYS:
            problems.append(f"sources[{i}] 字段不在公开白名单（禁止私有/未核字段）")
            continue
        for k in ("id", "name", "date", "type", "type_label", "access_label", "url", "supports"):
            _check_text(s[k], f"source {s.get('id', i)}.{k}", problems)
        sid = s["id"]
        if sid in src_map:
            problems.append(f"来源 ID 重复: {sid}")
        src_map[sid] = s
        if not re.fullmatch(r"\d{4}(?:-\d{2}-\d{2})?", str(s["date"])):
            problems.append(f"来源 {sid} 日期格式非法: {s['date']}")
        if s["type"] not in TYPE_LABELS:
            problems.append(f"来源 {sid} 类型非法: {s['type']}")
        elif s["type_label"] != TYPE_LABELS[s["type"]]:
            problems.append(f"来源 {sid} 类型标签与类型不一致")
        if s["access_label"] not in ACCESS_LABELS:
            problems.append(f"来源 {sid} access_label 非人类可读白名单: {s['access_label']}")
        if s["access_label"] == "已核对视频字幕片段（非全程逐字稿）" and s["type"] != "artist_interview":
            problems.append(f"来源 {sid} 字幕片段 access_label 仅允许用于 artist_interview 本人访谈")
        if not s["url"].startswith("https://"):
            problems.append(f"来源 {sid} 必须为 https 公开 URL")
        if s["type"] == "producer_shownotes" and "逐字稿" not in s["type_label"]:
            problems.append(f"来源 {sid} 节目单类型必须明确非逐字稿")
    tids = []
    total_paras = 0
    all_refs = set()
    topic_by_id = {}
    for ti, t in enumerate(topics):
        if not isinstance(t, dict) or set(t.keys()) != TOPIC_KEYS:
            problems.append(f"topics[{ti}] 字段不在公开白名单")
            continue
        tid = t.get("id", "")
        tids.append(tid)
        if not re.fullmatch(r"[a-z0-9-]+", str(tid)):
            problems.append(f"专题 id 非法: {tid}")
        if tid in topic_by_id:
            problems.append(f"专题 id 重复: {tid}")
        topic_by_id[tid] = t
        contract = APPROVED_TOPIC_CONTRACTS.get(tid)
        if contract is None:
            problems.append(f"专题 {tid} 不在已批准白名单/契约中")
        for k in ("title", "question", "summary", "lead"):
            _check_text(t[k], f"topic {tid}.{k}", problems)
        if not isinstance(t["limitations"], list) or not t["limitations"]:
            problems.append(f"topic {tid} 缺少证据边界 limitations")
        else:
            for li, lim in enumerate(t["limitations"]):
                _check_text(lim, f"topic {tid}.limitations[{li}]", problems)
        if not isinstance(t["source_ids"], list) or not t["source_ids"] or len(t["source_ids"]) != len(set(t["source_ids"])):
            problems.append(f"topic {tid} source_ids 非法/重复")
            t_source_ids = set()
        else:
            t_source_ids = set(t["source_ids"])
            missing = t_source_ids - set(src_map)
            if missing:
                problems.append(f"topic {tid} 引用了不存在的来源: {sorted(missing)}")
            if contract is not None and tuple(t["source_ids"]) != tuple(contract["source_ids"]):
                problems.append(f"topic {tid} source_ids 不符合已批准来源契约（逐篇来源/顺序须一致）")
        if not isinstance(t["sections"], list) or not t["sections"]:
            problems.append(f"topic {tid} sections 为空")
            continue
        refs_in_topic = set()
        dandiao_checked = False
        for si, sec in enumerate(t["sections"]):
            if not isinstance(sec, dict) or set(sec.keys()) != SECTION_KEYS:
                problems.append(f"topic {tid}.sections[{si}] 字段非法")
                continue
            _check_text(sec["heading"], f"topic {tid}.section[{si}].heading", problems)
            if not isinstance(sec["paragraphs"], list) or not sec["paragraphs"]:
                problems.append(f"topic {tid}.section[{si}] 无段落")
                continue
            for pi, p in enumerate(sec["paragraphs"]):
                total_paras += 1
                label = f"topic {tid}.s[{si}].p[{pi}]"
                if not isinstance(p, dict) or set(p.keys()) != PARA_KEYS:
                    problems.append(f"{label} 字段非法")
                    continue
                _check_text(p["text"], label + ".text", problems)
                if p["kind"] not in KIND_LABELS:
                    problems.append(f"{label} kind 非法: {p['kind']}")
                elif p["kind_label"] != KIND_LABELS[p["kind"]]:
                    problems.append(f"{label} kind_label 与 kind 不一致")
                refs = p["source_ids"]
                if not isinstance(refs, list) or not refs or len(refs) != len(set(refs)):
                    problems.append(f"{label} 缺少/重复 source_ids")
                    continue
                for r in refs:
                    if r not in src_map:
                        problems.append(f"{label} 未知来源 {r}")
                    if r not in t_source_ids:
                        problems.append(f"{label} 来源 {r} 不在该专题 source_ids")
                    if r in src_map and src_map[r]["type"] == "producer_shownotes":
                        dandiao_checked = True
                        if p["kind"] != "editorial_reading":
                            if not ("节目单" in p["text"] or "节目说明" in p["text"]) or "逐字" not in p["text"]:
                                problems.append(f"{label} 节目单来源被误当逐字稿/直接引语")
                refs_in_topic.update(refs)
                all_refs.update(refs)
        if contract is not None and total_paras_for_topic(t) != contract["paragraphs"]:
            problems.append(f"topic {tid} 正文段数 {total_paras_for_topic(t)} != 已批准契约 {contract['paragraphs']}")
        if t_source_ids and refs_in_topic != t_source_ids:
            problems.append(f"topic {tid} source_ids 与正文引用集合不一致: 多出 {sorted(t_source_ids - refs_in_topic)}，未列 {sorted(refs_in_topic - t_source_ids)}")
        if tid == "low-voice-and-choice" and not dandiao_checked:
            problems.append("topic low-voice-and-choice 缺少节目单来源引用/边界检查")
        if not isinstance(t["related"], list) or not t["related"]:
            problems.append(f"topic {tid} 缺少 related")
    if len(tids) != len(set(tids)):
        problems.append("专题 id 重复")
    if tuple(tids) != tuple(APPROVED_TOPIC_ORDER):
        problems.append(f"已批准专题 id 顺序/集合不匹配: {sorted(set(tids))}")
    for tid, t in topic_by_id.items():
        for rel in (t.get("related") or []):
            if rel not in topic_by_id or rel == tid:
                problems.append(f"topic {tid} related 非法: {rel}")
    if set(src_map) != set(APPROVED_SOURCE_IDS):
        problems.append(f"公开来源集合不符合已批准来源契约: 多出 {sorted(set(src_map) - set(APPROVED_SOURCE_IDS))}，缺少 {sorted(set(APPROVED_SOURCE_IDS) - set(src_map))}")
    expected = approved_stats()
    if total_paras != expected["paragraphs"]:
        problems.append(f"已批准专题正文必须为 {expected['paragraphs']} 段，实际 {total_paras}")
    if all_refs != set(src_map):
        problems.append(f"存在未被正文引用的来源: {sorted(set(src_map) - all_refs)}")
    # Program dates and shownotes/date boundaries are explicit content invariants.
    for sid, expected in PROGRAM_DATES.items():
        if sid not in src_map:
            problems.append(f"缺少节目个案来源 {sid}")
        elif src_map[sid]["date"] != expected:
            problems.append(f"节目来源 {sid} 日期错误: {src_map[sid]['date']} != {expected}")
    if "CCTV-2021-FULL" in src_map and "页面更新时间不是播出日期" not in src_map["CCTV-2021-FULL"]["supports"]:
        problems.append("CCTV-2021-FULL 必须明确页面更新时间不是播出日期")
    poetry = topic_by_id.get("poetry-and-voice")
    low = topic_by_id.get("low-voice-and-choice")
    if poetry:
        poetry_text = json.dumps(poetry, ensure_ascii=False)
        for iso in BROADCAST_DATES:
            y, m, dd = iso.split("-")
            phrase = f"{y}年{int(m)}月{int(dd)}日"
            if phrase not in poetry_text and iso not in poetry_text:
                problems.append(f"第二篇缺少节目播出日期: {phrase}")
        if "2021年10月15日播出" in poetry_text or "10月15日播出" in poetry_text or "2021年10月15日节目播出" in poetry_text:
            problems.append("第二篇把 2021-10-15 上传日期误当播出日期")
        if not any("三个节目" in x or "三次" in x for x in (poetry.get("limitations") or []) + [poetry.get("summary", "")]):
            problems.append("第二篇缺少三例/三节目边界说明")
    if low:
        low_text = json.dumps(low, ensure_ascii=False)
        if "节目单不是逐字稿" not in low_text and "节目单" not in low_text:
            problems.append("第一篇缺少节目单非逐字稿边界")
    if len(src_map) == len(APPROVED_SOURCE_IDS) and all(s.get("type") == "official_program" for s in sources if s.get("id") in PROGRAM_CASE_IDS):
        if len([s for s in sources if s.get("type") == "official_program" and s.get("id") in PROGRAM_CASE_IDS]) != 3:
            problems.append("节目案例必须为 3 个已批准节目来源")
    public_text = "\n".join(_strings(d))
    for term in RESTRICTED_TERMS:
        if term in public_text:
            # Already reported per-field; keep one aggregate check as a fail-safe.
            if f"出现禁止/私有词 {term!r}" not in "\n".join(problems):
                problems.append(f"公开数据出现禁止/私有词 {term!r}")
    _fail(problems)
    return {
        "topics": len(topics),
        "paragraphs": total_paras,
        "sources": len(sources),
        "program_cases": len([s for s in sources if s.get("type") == "official_program" and s.get("id") in PROGRAM_CASE_IDS]),
    }


def load_public_topics(path: Path) -> tuple[dict, dict]:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:
        raise TopicDataError(f"公开专题 JSON 解析失败: {e}")
    return d, validate_public_topics(d)


def topic_url(tid: str) -> str:
    return TOPICS_BASE + tid + ".html"


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _src_map(public: dict) -> dict:
    return {s["id"]: s for s in public["sources"]}


def _header_footer(prefix: str = "../", active: bool = True) -> tuple[str, str]:
    p = prefix
    header = f'''<a class="skip" href="#main">跳到主内容</a>
<header class="site-head solid">
  <div class="wrap">
    <a class="brand" href="{p}index.html" aria-label="王晰人物资料馆 首页"><b>低处的微光</b><small>王晰人物资料馆</small></a>
    <nav class="nav" aria-label="主导航">
      <a href="{p}index.html">初识王晰</a>
      <a href="{p}works.html">作品与声音</a>
      <a href="{p}career.html">舞台与岁月</a>
      <a href="{p}people.html">众人眼中的王晰</a>
      <a href="{p}research.html">研究室</a>
      <a href="index.html" aria-current="{'page' if active else 'true'}">音乐专题</a>
    </nav>
    <div class="head-tools">
      <a class="search-link" href="{p}search.html">⌕ 检索</a>
      <button class="menu-btn" type="button" aria-expanded="false" aria-controls="mobileMenu"><span class="bars"><i></i><i></i><i></i></span>菜单</button>
    </div>
  </div>
</header>
<div class="mobile-menu" id="mobileMenu" hidden>
  <div class="mm-top">
    <a class="brand" href="{p}index.html"><b>低处的微光</b><small>王晰人物资料馆</small></a>
    <button class="mm-close" type="button">关闭</button>
  </div>
  <nav aria-label="移动端导航">
    <a href="{p}index.html"><small>01</small>初识王晰</a>
    <a href="{p}works.html"><small>02</small>作品与声音</a>
    <a href="{p}career.html"><small>03</small>舞台与岁月</a>
    <a href="{p}people.html"><small>04</small>众人眼中的王晰</a>
    <a href="{p}research.html"><small>05</small>研究室</a>
    <a href="index.html"><small>06</small>音乐专题</a>
    <a href="{p}search.html"><small>⌕</small>档案检索</a>
    <a href="{p}old-url-map.html"><small>↗</small>旧 URL 映射</a>
  </nav>
  <div class="mm-foot">非官方歌迷维护 · 新版资料馆<br><a href="https://wx409.github.io/archive-index.html" target="_blank" rel="noopener">原站完整档案索引 ↗</a></div>
</div>'''
    footer = f'''<footer class="site-foot">
  <div class="wrap">
    <div class="foot-grid">
      <div class="foot-brand">
        <a class="brand" href="{p}index.html"><b>低处的微光</b><small>王晰人物资料馆</small></a>
        <p>一座继续生长的王晰人物资料馆。宣传是现阶段的用途，人物小传是它最终的成果。</p>
      </div>
      <div class="foot-col">
        <h3>开始读</h3>
        <a href="{p}index.html">初识王晰</a>
        <a href="{p}works.html">作品与声音</a>
        <a href="{p}career.html">舞台与岁月</a>
        <a href="{p}people.html">众人眼中的王晰</a>
        <a href="{p}research.html">研究室</a>
        <a href="index.html">音乐专题</a>
      </div>
      <div class="foot-col">
        <h3>档案与索引</h3>
        <a href="{p}search.html">档案检索</a>
        <a href="{p}work-g007.html">G007 作品样板</a>
        <a href="{p}old-url-map.html">旧 URL 导航映射</a>
        <a href="{p}archive-index.html">旧索引 · 可达入口</a>
        <a href="https://wx409.github.io/archive-index.html" target="_blank" rel="noopener">原站完整档案索引 ↗</a>
      </div>
      <div class="foot-col">
        <h3>边界与来源</h3>
        <a href="{p}research.html#rules">证据与口径</a>
        <a href="{p}research.html#participate">参与与纠错</a>
        <a href="https://wx409.github.io/submit.html" target="_blank" rel="noopener">原站投稿页 ↗</a>
        <a href="https://wx409.github.io/acoustic-v1.html" target="_blank" rel="noopener">声学 v1.0 严格限用版 ↗</a>
      </div>
    </div>
    <div class="foot-bottom">
      <span>非官方歌迷维护 · 零广告零后端 · 新版资料馆</span>
      <span>音乐专题 · 每段正文附公开来源旁链，事实、归属与编辑解读分开标注；页面不使用未获公开许可的图片，不内嵌音视频。</span>
    </div>
  </div>
</footer>'''
    return header, footer


def _jsonld_script(ld: dict) -> str:
    return '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>\n"


def _website_person() -> list[dict]:
    return [
        {"@type": "WebSite", "@id": SITE + "#website", "url": SITE, "name": "低处的微光｜王晰人物资料馆", "inLanguage": "zh-CN"},
        {"@type": "Person", "@id": SITE + "#person", "url": SITE, "name": "王晰", "jobTitle": "华语流行男低音歌手"},
    ]


def _breadcrumb(url: str, items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "BreadcrumbList", "@id": url + "#breadcrumb",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": href}
            for i, (name, href) in enumerate(items)
        ],
    }


def _page(head_title: str, desc: str, canonical: str, body: str, ld: dict, *, article: bool = False) -> bytes:
    header, footer = _header_footer("../", active=not article)
    doc = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(head_title)}</title>
<meta name="description" content="{_esc(desc)}">
<meta name="robots" content="index,follow">
<meta name="theme-color" content="#0b1017">
<link rel="canonical" href="{_esc(canonical)}">
<link rel="stylesheet" href="../assets/vnext.css">
<link rel="alternate" type="application/atom+xml" title="王晰数字档案 Atom Feed" href="https://wx409.github.io/feed.xml">
{_jsonld_script(ld)}</head>
<body class="topics-page">
{header}
{body}
{footer}
<script src="../assets/vnext.js" defer></script>
</body>
</html>
'''
    return doc.encode("utf-8")


def _evidence_links(p: dict, src_map: dict) -> str:
    out = []
    for sid in p["source_ids"]:
        s = src_map[sid]
        title = f"{s['name']}（{s['type_label']}；{s['access_label']}）"
        out.append(
            f'<span class="src-chip-wrap"><a class="src-chip" href="{_esc(s["url"])}" target="_blank" rel="noopener" title="{_esc(title)}">[{_esc(sid)}] {_esc(s["name"])}</a>'
            f'<span class="src-kind">{_esc(s["type_label"])}</span></span>'
        )
    return "".join(out)


def _render_topic_page(public: dict, topic: dict, idx: int) -> bytes:
    src_map = _src_map(public)
    url = topic_url(topic["id"])
    tid = topic["id"]
    n_paras = sum(len(sec["paragraphs"]) for sec in topic["sections"])
    n_sources = len(topic["source_ids"])
    checked_at = TOPIC_CHECKED_AT.get(tid, public["checked_at"])
    boundary_id = "boundary"
    body_parts = []
    pidx = 0
    for si, sec in enumerate(topic["sections"], 1):
        body_parts.append(f'<section class="topic-part" aria-labelledby="part-{si}">')
        body_parts.append(f'<h2 class="topic-h2" id="part-{si}"><span class="part-no">{si:02d}</span>{_esc(sec["heading"])}</h2>')
        for p in sec["paragraphs"]:
            pidx += 1
            body_parts.append(
                f'<div class="topic-block topic-kind-{_esc(p["kind"])}" id="p-{pidx}" data-kind="{_esc(p["kind"])}">'
                f'<div class="para-main"><p>{_esc(p["text"])}</p></div>'
                f'<aside class="para-evidence" aria-label="本段证据标注">'
                f'<span class="kind-badge kind-{_esc(p["kind"])}">{_esc(p["kind_label"])}</span>'
                f'<div class="evidence-links"><span class="evidence-label">本段来源</span>{_evidence_links(p, src_map)}</div>'
                f'</aside></div>'
            )
        body_parts.append('</section>')
    limitations = "".join(f'<li>{_esc(x)}</li>' for x in topic["limitations"])
    sources_html = []
    for sid in topic["source_ids"]:
        s = src_map[sid]
        sources_html.append(
            f'<li class="source-item source-{_esc(s["type"])}" id="src-{_esc(sid)}">'
            f'<div class="source-head"><span class="source-id">[{_esc(sid)}]</span>'
            f'<a class="source-name" href="{_esc(s["url"])}" target="_blank" rel="noopener">{_esc(s["name"])}</a></div>'
            f'<div class="source-tags"><span class="tag tag-type">{_esc(s["type_label"])}</span>'
            f'<span class="tag tag-access">{_esc(s["access_label"])}</span>'
            f'<time class="source-date">{_esc(s["date"])}</time></div>'
            f'<p class="source-supports">{_esc(s["supports"])}</p></li>'
        )
    related = [t for t in public["topics"] if t["id"] in (topic.get("related") or [])]
    related_html = "".join(
        f'<a class="related-topic" href="{_esc(t["id"])}.html"><small>相关专题</small><b>{_esc(t["title"])}</b><span>{_esc(t["question"])} →</span></a>'
        for t in related
    )
    body = f'''<main id="main" class="topics-page topic-article">
  <div class="wrap topic-wrap">
    <nav class="topic-breadcrumb" aria-label="面包屑">
      <a href="../../index.html">首页</a><span aria-hidden="true">/</span>
      <a href="../index.html">新版资料馆</a><span aria-hidden="true">/</span>
      <a href="index.html">音乐专题</a><span aria-hidden="true">/</span>
      <span aria-current="page">{_esc(topic["title"])}</span>
    </nav>
    <header class="topic-hero">
      <p class="eyebrow">音乐专题 · {idx:02d} · Music Topics</p>
      <h1 class="topic-title">{_esc(topic["title"])}</h1>
      <p class="topic-question">{_esc(topic["question"])}</p>
      <p class="lead topic-lead">{_esc(topic["lead"])}</p>
      <p class="topic-summary">{_esc(topic["summary"])}</p>
      <p class="topic-meta">资料馆编辑专题 · 编辑核验 <time>{_esc(checked_at)}</time> · 正文 {n_paras} 段 · 公开来源 {n_sources} 个</p>
    </header>
    <article class="topic-body" aria-label="专题正文">
      {''.join(body_parts)}
    </article>
    <section class="topic-boundary" id="{boundary_id}" aria-labelledby="boundary-title">
      <p class="eyebrow">证据边界</p>
      <h2 class="topic-h2" id="boundary-title">读到这里，哪些还不能越过</h2>
      <ul>{limitations}</ul>
    </section>
    <section class="topic-sources" id="sources" aria-labelledby="sources-title">
      <p class="eyebrow">公开来源</p>
      <h2 class="topic-h2" id="sources-title">来源、类型与读取边界</h2>
      <p class="small">下列来源按其在文章中的记录角色分列；官方节目页、媒体报道、本人访谈、发行方介绍与节目单/简介不是同一种证据。每段旁链均可回到对应条目。</p>
      <ol class="source-list">{''.join(sources_html)}</ol>
    </section>
    <section class="topic-related" aria-labelledby="related-title">
      <p class="eyebrow">相关主题与继续查阅</p>
      <h2 class="topic-h2" id="related-title">沿作品与舞台继续核对</h2>
      <div class="related-grid">{related_html}</div>
      <div class="topic-next-links">
        <a class="btn btn-line" href="../works.html">作品与声音 <span class="arr">→</span></a>
        <a class="btn btn-line" href="../works.html#listen">听赏线索 <span class="arr">→</span></a>
        <a class="btn btn-line" href="../career.html#tours">一至六巡展陈 <span class="arr">→</span></a>
        <a class="btn btn-line" href="../search.html">档案检索 <span class="arr">→</span></a>
      </div>
    </section>
    <nav class="topics-pager" aria-label="专题翻页">
      <a href="index.html">← 全部音乐专题</a>
      <a href="../index.html">返回新版资料馆 →</a>
    </nav>
  </div>
</main>'''
    desc = topic["question"]
    ld = {"@context": "https://schema.org", "@graph": [
        {
            "@type": "Article", "@id": url + "#article", "url": url, "headline": topic["title"],
            "name": topic["title"], "description": topic["summary"] or desc, "inLanguage": "zh-CN",
            "datePublished": checked_at, "dateModified": checked_at,
            "author": {"@type": "Organization", "name": "低处的微光｜王晰人物资料馆编辑部"},
            "publisher": {"@type": "Organization", "name": "低处的微光｜王晰人物资料馆"},
            "isPartOf": {"@id": SITE + "#website"}, "about": {"@id": SITE + "#person"},
            "mainEntityOfPage": {"@id": url},
            "citation": [src_map[s]["url"] for s in topic["source_ids"]],
        },
        _breadcrumb(url, [
            ("首页", SITE), ("新版资料馆", SITE + "vnext/index.html"),
            ("音乐专题", TOPICS_BASE + "index.html"), (topic["title"], url),
        ]),
        *_website_person(),
    ]}
    return _page(f'{topic["title"]}｜音乐专题｜低处的微光｜王晰人物资料馆', desc, url, body, ld, article=True)


def _render_topics_index(public: dict) -> bytes:
    url = TOPICS_BASE + "index.html"
    topics = public["topics"]
    src_map = _src_map(public)
    total_paras = sum(len(sec["paragraphs"]) for t in topics for sec in t["sections"])
    cards = []
    for i, t in enumerate(topics, 1):
        n_paras = sum(len(sec["paragraphs"]) for sec in t["sections"])
        n_src = len(t["source_ids"])
        cards.append(
            f'<article class="topic-card">'
            f'<div class="tc-top"><span class="tc-num">{i:02d}</span><span class="tc-kicker">音乐专题</span></div>'
            f'<p class="tc-question">{_esc(t["question"])}</p>'
            f'<h2 class="tc-title"><a href="{_esc(t["id"])}.html">{_esc(t["title"])}</a></h2>'
            f'<p class="tc-lead">{_esc(t["lead"])}</p>'
            f'<p class="tc-summary">{_esc(t["summary"])}</p>'
            f'<div class="tc-foot"><span>{len(t["sections"])} 节 · {n_paras} 段正文 · {n_src} 个公开来源</span>'
            f'<a class="tc-link" href="{_esc(t["id"])}.html" aria-label="阅读专题：{_esc(t["title"])}">阅读专题 <span aria-hidden="true">→</span></a></div>'
            f'</article>'
        )
    body = f'''<main id="main" class="topics-page topics-index">
  <div class="wrap topic-wrap">
    <nav class="topic-breadcrumb" aria-label="面包屑">
      <a href="../../index.html">首页</a><span aria-hidden="true">/</span>
      <a href="../index.html">新版资料馆</a><span aria-hidden="true">/</span>
      <span aria-current="page">音乐专题</span>
    </nav>
    <header class="topics-hero">
      <p class="eyebrow">音乐专题 · Music Topics</p>
      <h1 class="topics-title">从一首歌出发，<br>把问题留在作品里。</h1>
      <p class="topics-lead">这里收录资料馆的音乐专题。每篇以可查的舞台、节目、采访与发行资料为线索，把事实、报道归属与编辑解读分开标注；来源与边界随文公开，不替读者预设结论。</p>
      <p class="topics-stats">收录 {len(topics)} 篇专题 · {total_paras} 段正文 · {len(public["sources"])} 个公开来源</p>
    </header>
    <section class="topics-list" aria-label="专题目录">
      <div class="topic-grid">{''.join(cards)}</div>
    </section>
    <section class="topic-method" id="method" aria-labelledby="method-title">
      <p class="eyebrow">阅读方法</p>
      <h2 class="topic-h3" id="method-title">事实、归属与解读分开</h2>
      <div class="topic-method-grid">
        <div><h3>事实与记录</h3><p>节目页、报道与节目单提供日期、曲目、合作与主题线索；节目单不是逐字稿，未核原话保留边界，不用宣传措辞推导音高或技术结论。</p></div>
        <div><h3>谁在说话</h3><p>官方节目页、媒体同期报道、本人专访、发行方介绍与编辑解读分别标注。报道与宣传是材料，不是独立复听或行业排名。</p></div>
        <div><h3>可以继续查</h3><p>每段正文附来源旁链，文末列出来源类型与读取边界；沿作品、舞台、年表与档案检索继续核对，不用单一标签替代具体作品。</p></div>
      </div>
    </section>
    <section class="topic-next-links" aria-label="继续查阅">
      <a class="btn btn-line" href="../works.html">作品与声音 <span class="arr">→</span></a>
      <a class="btn btn-line" href="../career.html#tours">一至六巡展陈 <span class="arr">→</span></a>
      <a class="btn btn-line" href="../search.html">档案检索 <span class="arr">→</span></a>
      <a class="btn btn-line" href="../research.html#rules">证据与口径 <span class="arr">→</span></a>
    </section>
  </div>
</main>'''
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#webpage", "url": url, "name": "音乐专题｜低处的微光｜王晰人物资料馆", "description": "资料馆首批音乐专题：从舞台、节目、采访与发行资料出发，区分事实、归属与编辑解读。", "inLanguage": "zh-CN", "isPartOf": {"@id": SITE + "#website"}, "about": {"@id": SITE + "#person"}},
        _breadcrumb(url, [("首页", SITE), ("新版资料馆", SITE + "vnext/index.html"), ("音乐专题", url)]),
        {"@type": "ItemList", "@id": url + "#topics", "name": "音乐专题目录", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": t["title"], "url": topic_url(t["id"])}
            for i, t in enumerate(topics, 1)
        ]},
        *_website_person(),
    ]}
    return _page("音乐专题｜低处的微光｜王晰人物资料馆", "资料馆音乐专题：从舞台、节目、采访与发行资料出发，区分事实、归属与编辑解读。", url, body, ld)


def render_outputs(public: dict) -> dict[str, bytes]:
    """Return {relative_path: utf-8 bytes} for the topic landing page and each article."""
    validate_public_topics(public)
    out = {"vnext/topics/index.html": _render_topics_index(public)}
    for i, t in enumerate(public["topics"], 1):
        out[f'vnext/topics/{t["id"]}.html'] = _render_topic_page(public, t, i)
    return out


def validate_rendered_outputs(outputs: dict, public: dict) -> dict:
    """In-memory validation of generated topic HTML: canonical, Article/Breadcrumb, static body, links."""
    stats = validate_public_topics(public)
    problems: list[str] = []
    expected = ["vnext/topics/index.html"] + [f'vnext/topics/{t["id"]}.html' for t in public["topics"]]
    for rel in expected:
        if rel not in outputs:
            problems.append(f"缺少生成专题页面 {rel}")
    total_blocks = 0
    for rel in expected:
        if rel not in outputs:
            continue
        try:
            text = outputs[rel].decode("utf-8")
        except Exception as e:
            problems.append(f"{rel} 非 UTF-8: {e}")
            continue
        for term in RESTRICTED_TERMS:
            if term in ("<script", "{{", "}}"):
                continue
            if term in text:
                problems.append(f"{rel} 出现禁止/私有词 {term!r}")
        if re.search(r"<(?:img|picture|audio|video|iframe)\b", text, re.I):
            problems.append(f"{rel} 含禁止嵌入")
        if re.search(r"\{\{[A-Z0-9_]+\}\}", text):
            problems.append(f"{rel} 含未替换模板占位")
        canon = re.findall(r'<link\s+rel="canonical"\s+href="([^"]+)"', text)
        if len(canon) != 1:
            problems.append(f"{rel} canonical 必须恰好 1 条，实际 {len(canon)}")
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
        if len(blocks) != 1:
            problems.append(f"{rel} JSON-LD 块数量异常: {len(blocks)}")
            ld = {}
        else:
            try:
                ld = json.loads(blocks[0])
            except Exception as e:
                problems.append(f"{rel} JSON-LD 无法解析: {e}")
                ld = {}
        graph = ld.get("@graph") if isinstance(ld, dict) else []
        types = {n.get("@type") for n in (graph or []) if isinstance(n, dict)}
        if rel.endswith("/index.html"):
            if canon != [TOPICS_BASE + "index.html"]:
                problems.append(f"{rel} canonical 非唯一自指")
            for need in ("CollectionPage", "BreadcrumbList", "ItemList"):
                if need not in types:
                    problems.append(f"{rel} JSON-LD 缺少 {need}")
            for t in public["topics"]:
                if f'href="{_esc(t["id"])}.html"' not in text:
                    problems.append(f"{rel} 缺少专题入口 {t['id']}")
        else:
            tid = rel.rsplit("/", 1)[-1][:-5]
            topic = next((t for t in public["topics"] if t["id"] == tid), None)
            if topic is None:
                problems.append(f"{rel} 不存在对应专题")
                continue
            url = topic_url(tid)
            if canon != [url]:
                problems.append(f"{rel} canonical 非唯一自指")
            for need in ("Article", "BreadcrumbList"):
                if need not in types:
                    problems.append(f"{rel} JSON-LD 缺少 {need}")
            expected_blocks = sum(len(s["paragraphs"]) for s in topic["sections"])
            got_blocks = len(re.findall(r'class="topic-block ', text))
            total_blocks += got_blocks
            if got_blocks != expected_blocks:
                problems.append(f"{rel} 正文字段数 {got_blocks} != {expected_blocks}")
            # Every paragraph text and every cited source URL must be in static HTML (not JS-generated).
            for si, sec in enumerate(topic["sections"]):
                if _esc(sec["heading"]) not in text:
                    problems.append(f"{rel} 缺少小节标题 {si + 1}")
                for p in sec["paragraphs"]:
                    if _esc(p["text"]) not in text:
                        problems.append(f"{rel} 缺少静态正文段落: {p['text'][:18]}")
            src_map = _src_map(public)
            for sid in topic["source_ids"]:
                s = src_map[sid]
                if _esc(s["url"]) not in text:
                    problems.append(f"{rel} 缺少来源实链 {sid}")
                if f'id="src-{_esc(sid)}"' not in text:
                    problems.append(f"{rel} 缺少来源条目 {sid}")
            for rel_t in topic.get("related") or []:
                if f'href="{_esc(rel_t)}.html"' not in text:
                    problems.append(f"{rel} 缺少相关主题链接 {rel_t}")
    if total_blocks != stats["paragraphs"]:
        problems.append(f"专题正文总段数 {total_blocks} != {stats['paragraphs']}")
    if problems:
        raise TopicDataError("；".join(problems[:12]))
    return stats


def homepage_section(public: dict, prefix: str = "topics/") -> str:
    """Visible entry section for the VNext homepage; every title/summary comes from public data."""
    topics = public["topics"]
    cards = []
    for i, t in enumerate(topics, 1):
        n_paras = sum(len(sec["paragraphs"]) for sec in t["sections"])
        cards.append(
            f'<a class="topic-entry-card" href="{_esc(prefix)}{_esc(t["id"])}.html">'
            f'<span class="tec-top"><span>{i:02d} · 音乐专题</span><span>{n_paras} 段正文</span></span>'
            f'<h3>{_esc(t["title"])}</h3><p>{_esc(t["summary"])}</p>'
            f'<span class="tec-more">阅读专题 <span aria-hidden="true">→</span></span></a>'
        )
    return f'''<section class="section topics-home" id="music-topics">
  <div class="wrap">
    <div class="sec-head" style="max-width:780px">
      <p class="eyebrow">特别展陈 · 音乐专题</p>
      <h2 class="display" style="margin-bottom:14px">从舞台出发，<br>读具体的作品与选择。</h2>
      <p class="lead">资料馆音乐专题：把报道、节目记录、本人访谈与编辑解读分开放置，每段附公开来源与证据边界。</p>
    </div>
    <div class="topics-entry-grid">{''.join(cards)}</div>
    <div style="margin-top:26px"><a class="btn btn-line" href="{_esc(prefix)}index.html">进入音乐专题 <span class="arr">→</span></a></div>
  </div>
</section>'''


def root_cards(public: dict) -> str:
    """Root entry cards for the dark entry grid; links use root-relative public paths."""
    cards = []
    for i, t in enumerate(public["topics"], 1):
        cards.append(
            f'<a class="root-entry-card" href="vnext/topics/{_esc(t["id"])}.html"><small>{6 + i:02d} · 音乐专题</small>'
            f'<b>{_esc(t["title"])}</b><span>{_esc(t["question"])}</span></a>'
        )
    return "".join(cards)


def search_static_section(public: dict) -> str:
    """Readable (no-JS-required) topic links on the search page."""
    items = "".join(
        f'<li><a href="topics/{_esc(t["id"])}.html">{_esc(t["title"])}</a><span>{_esc(t["question"])}</span></li>'
        for t in public["topics"]
    )
    return f'''<section class="section topics-search-static" aria-labelledby="topics-search-title">
  <div class="wrap search-shell">
    <p class="eyebrow">专题检索入口</p>
    <h2 class="topic-h3" id="topics-search-title">音乐专题</h2>
    <p class="small">以下专题正文与来源直接链接自公开页面；检索框也支持关键词查找专题正文、标题与问题（需启用 JavaScript 的档案检索）。</p>
    <ul class="topics-search-list">{items}</ul>
  </div>
</section>'''


def llms_lines(public: dict) -> list[str]:
    validate_public_topics(public)
    topics = public["topics"]
    stats = {
        "paragraphs": sum(len(sec["paragraphs"]) for t in topics for sec in t["sections"]),
        "sources": len(public["sources"]),
    }
    lines = [
        f"- 音乐专题入口：{TOPICS_BASE}index.html",
    ]
    for t in topics:
        lines.append(f"- 音乐专题《{t['title']}》：{topic_url(t['id'])} — {t['question']}")
    lines.append(f"- 专题公开数据：{PUBLIC_TOPICS_REL}（{len(topics)} 篇 / {stats['paragraphs']} 段正文 / {stats['sources']} 个公开来源；正文、来源与证据边界为已审公开投影）")
    return lines
