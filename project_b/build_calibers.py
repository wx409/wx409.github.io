#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""口径登记表生成器：把全站所有「歌曲数 / 场次数 / 规模数」登记成一份机读+人读的清单。

为什么需要它（第一性原理）：
  第一性原理总检（2026-09-08）发现"歌曲数六种口径并存"（748/586/435/383/325/302/289…），
  但**它们多数不是错误，而是不同范围的定义**——真正的病是"没人知道哪个数是什么"。
  因此正确做法不是强行合并成一个数，而是给每个数**登记名称、范围、来源、口径**，
  并规定"任何地方引用数字必须同时给出 id"。

输出：
  - data/calibers.json   机读（供网站/AI 引用，Schema.org Dataset 可挂）
  - data/calibers.md     人读（供论文/传记/宣传引用）
  - 站点底部索引与 llms.txt 会链接它

用法：
  python project_b/build_calibers.py
  python project_b/build_calibers.py --check   # 只校验登记表与数据是否一致（退出码 1 = 漂移）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path
from stat_ref import p_all as _stats_pa, p_solo as _stats_ps, boundary as _stats_boundary
from setlist_source_review_guard import SetlistSourceReviewError


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_SETLIST = r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"


def _load(rel: str):
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_abs(path: str):
    """读仓库外的绝对路径（微博语料在 E:\\wx\\...，不进 git）。不可用则返回 None。"""
    try:
        p = Path(path)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _count(obj, *keys):
    """从 dict 里按候选键取一个计数"""
    if isinstance(obj, dict):
        for k in keys:
            if k in obj:
                v = obj[k]
                if isinstance(v, (int, float)):
                    return int(v)
                if hasattr(v, "__len__"):
                    return len(v)
    if isinstance(obj, list):
        return len(obj)
    return None


def collect() -> list[dict]:
    """登记每一条口径：id / 名称 / 数值 / 范围 / 来源文件 / 说明"""
    out: list[dict] = []

    def add(cid, label, value, scope, source, note):
        out.append({"id": cid, "label": label, "value": value, "scope": scope,
                    "source": source, "note": note})

    dash = _load("dashboard/dashboard_data.json") or {}
    add("tracked_songs", "追踪曲目池", _count(dash, "total_songs"),
        "主动追踪并采集指数的曲目清单（池内）", "dashboard/dashboard_data.json",
        "站内绝大多数'热度'结论的样本范围；池逐年缩小，跨年比较须注意")
    ap = _load("data/approach_all.json") or {}
    add("f0_files", "逐帧 F0 文件数", _count(ap, "n_files"),
        "音域分析目录下全部 *_f0.csv（含专辑/场次/他人主导/沉响分段/staging）",
        "data/approach_all.json",
        "每个文件=一首歌的一个版本；「到达方式」统计的样本量就是它")
    add("approach_window", "极值音到达方式取窗", "±0.5 半音 / ≥0.15s",
        "音符块切分与极值音判定口径", "project_b/analyze_approach_all.py",
        "窗口变化会改变时长与摆幅读数，引用必须连窗口一起写")
    add("tracked_links", "追踪链接数", _count(dash, "tracked_links"),
        "同一首歌的多个平台链接（一首歌可有多条链接）", "dashboard/dashboard_data.json",
        "与曲目数不同：链接是采集单位，曲目是分析单位")

    ei = _load("entity_index.json") or {}
    add("entity_songs", "关系图谱曲目", _count(ei, "song_count"),
        "至少有一条关系（现场/小酒馆/专辑）的曲目", "entity_index.json",
        "歌曲↔城市↔场馆↔逐字稿的聚合图谱节点数")

    sm = _load("data/songs_meta.json") or {}
    add("songs_meta", "歌曲元数据条目", _count(sm, "song_count"),
        "含元信息（时长/专辑/发行等）的曲目", "data/songs_meta.json", "")

    sa = _load("data/song_archive.json") or {}
    add("song_archive", "歌曲档案条目", _count(sa, "count"),
        "档案库收录的全部曲目条目（含未追踪/无指数）", "data/song_archive.json",
        "站内最大口径，用于'作品总量'类表述")

    cf = _load("data/credits_full.json") or {}
    add("credits_songs", "署名/演职信息曲目", _count(cf, "songs"),
        "有公开演职/署名记录的曲目", "data/credits_full.json", "")

    # ---- 声学：现场音准（TET）口径（2026-09-21 登记）----
    # 为什么必须登记：现场 TET 偏差与录音室不可比，页面/备忘出现 17.1–22.2 的区间波动，
    # 若不写明"这是方法学伪影"，极易被读成"现场唱不准"。
    _st = _load("data/archive_stage_tour.json") or {}
    _rows = _st.get("rows") or []
    _tet = [r.get("intonation_cents") for r in _rows if isinstance(r.get("intonation_cents"), (int, float))]
    add("stage_tet_intonation", "现场音准偏差中位（TET，伪影）",
        (round(statistics.median(_tet), 1) if _tet else None),
        "王晰主导巡演/签唱会现场素材（demucs 人声分离后 YIN 逐帧测音准偏差）",
        "data/archive_stage_tour.json",
        "⚠️ **方法学伪影**：现场 TET 偏差实测落在 17–22 音分，而录音室为 7–9；"
        "该差异来自「录音环境 + 人声分离」而非演唱，**不得用现场素材做音准结论**（纪律 24）。"
        "区间会随素材批次在 17.1–22.2 间波动，引用时须注明批次与口径。")

    # 东演合作场次（2026-10-11 立规）：**分列口径** —— 严禁并入「巡演 59 / 全站 64」
    _am = _load("data/activity_master.json") or []
    _am_items = _am if isinstance(_am, list) else (_am.get("items") or _am.get("rows") or [])
    _cy = [x for x in _am_items if isinstance(x, dict) and "草原之夜" in str(x.get("title", ""))]
    _cx_files = []
    _sdir = ROOT / "data" / "show_setlists"
    if _sdir.exists():
        for f in sorted(_sdir.glob("*.json")):
            try:
                if "沉响" in f.read_text(encoding="utf-8")[:600]:
                    _cx_files.append(f)
            except Exception:
                continue
    add("dongyan_show_count", "东演合作场次（分列）",
        (len(_cy) + len(_cx_files)) if (_cy or _cx_files) else None,
        "中国东方演艺集团合作项目：歌舞剧《草原之夜——来自可克达拉的歌谣》"
        f"（{len(_cy)} 场）＋ 双人演唱会《沉响与长歌》（{len(_cx_files)} 场）",
        "data/activity_master.json（草原之夜行数）＋ data/show_setlists/*（沉响场次文件数）",
        "★ **不得与「巡演 59／全站 66」混加**：66 = 个人巡演 59 + 签唱会 5 + 其他 2 属个人歌单口径；"
        f"东演场次为**院团合作场次**，引用须写「东演合作 {len(_cy) + len(_cx_files)} 场"
        f"（草原之夜 {len(_cy)} + 沉响与长歌 {len(_cx_files)}）」。"
        "东演场次**不进** data/songs_shows_index.json（该表是巡演曲目×场次派生源，混入会污染巡演统计与 map/22 城）；"
        "两场演出与歌单差异只在 stage=dongyan 的 dongyan.html「东演合作专区」呈现。")
    # 专题卡数字口径（2026-10-11）：主数字只取 review_status 过门槛的读数
    _cards = []
    _cdir = ROOT / "data" / "share" / "cards"
    if _cdir.exists():
        for f in sorted(_cdir.glob("card_*.json")):
            try:
                _cards.append(json.loads(f.read_text(encoding="utf-8")))
            except Exception:
                continue
    add("topic_card_numbers", f"专题卡数字口径（{len(_cards)} 张卡）",
        f"{len(_cards)} 张卡 / 主数字 {sum(len(c.get('main_numbers') or []) for c in _cards)} 项 / "
        f"caliber-lock {sum(len(c.get('caliber_lock') or []) for c in _cards)} 项",
        "data/share/cards/card_*.json（" + "·".join(c.get("title", "") for c in
                                                 sorted(_cards, key=lambda x: x.get("no", 0))) + "）",
        "data/share/cards/",
        "**系统化门槛**：卡片生成器按读数自带 `review_status`（或等价 verify/status/trust）自动分流——"
        "只有「人耳确认／谐波列通过／双引擎一致／measured」进**主数字**，其余只能出现在 **caliber-lock 块**"
        "（句式：触达音/待核——展示但不作能力依据（三不许））。主数字脚注固定写"
        "「口径：稳定音（过复核门槛）；样本 n=X/Y 首；数据源：data/×××.json」。"
        "**禁止手工判断**。注：`archive_dynamic_range.json` 自带前置门槛（scope 已排除未复核音级）。")
    # 传播侧实测口径（2026-10-13）
    _sp = _load("data/share/woyaoni_spread.json") or {}
    if _sp:
        add("woyaoni_xhs_spread", "《我要你》北京站小红书端传播实测",
            f"{_sp.get('notes')} 条笔记 / {_sp.get('likes_total')} 赞 / {_sp.get('comments_grabbed')} 条评论",
            f"样本＝第三方 AI 摘要所列链接集合（去重后 {_sp.get('notes')} 条），**非全平台普查**；"
            f"发布集中度 {_sp.get('pct_same_day_or_next')}%（演出当日／次晚）、"
            f"{_sp.get('pct_hour_21_23')}%（21–23 时）",
            "data/share/woyaoni_spread.json（由 project_b/build_woyaoni_spread.py 从语料派生）",
            "反例必须同列：同窗口 B站《哭砂》16554 播放 > 本曲最好 290 播放 → 高互动 ≠ 最大声量。"
            "**站点禁用三类平台侧夸张断言**（爆红级／全平台级／榜单推荐位级，细则见 "
            "`data/share/battlemap.json#forbidden_claim_types`）；平台机制表述一律「经验性认知（非官方）」。"
            "「原版是温水·王晰版是红酒」「#0人能走出」评论 0 命中 → 待核，不得引用。")
        _m = _sp.get("comment_categories") or {}
        _mn = (_sp.get("comment_categories_main") or {})
        add("woyaoni_comment_rule", "《我要你》评论触发点分类口径",
            f"多命中：编曲 {_m.get('编曲/音乐处理')} / 低音 {_m.get('低音音色/音色本体')}；"
            f"主类：编曲 {_mn.get('编曲/音乐处理')} / 低音 {_mn.get('低音音色/音色本体')}",
            "关键词规则分类（可复核）",
            "data/share/woyaoni_spread.json#comment_categories / #comment_categories_main",
            "**两种口径都登记，引用时必须带口径名**：多命中=一条可命中多类（各类之和>总数，用于「被提到过」）；"
            "主类=按特异性优先指派唯一类（各类之和=评论总数，用于「哪类最多」）。"
            "卡片上每个数字就近标注其口径。")
    # 第 5 卡口径 + 勘误（2026-10-11）
    _cs = _load("data/share/context_shares.json") or {}
    _ctxs = _cs.get("contexts") or []
    add("context_register_share", "低音区（<C3）声区占比·跨语境",
        " → ".join(f"{x['share_pct']}%" for x in _ctxs) if _ctxs else None,
        "三个语境：" + "、".join(f"{x['key']} {x['label']}(n={x['n']})" for x in _ctxs),
        "data/share/context_shares.json（原口径，源：《现场能力三表对照_20260917》）",
        "★ **单调递减是本判断的根**（录音室 > 自录无修现场 > 他人主导舞台）。"
        "**口径勘误登记**：`data/archive_context_compare.json` 现算得 19.1%/10.3%/22.3% 且不单调——"
        "该文件只含两组（A_self n=107 / B_other n=33）且**不含声区占比字段**，本轮取的是其中零散 "
        "register_share，**分组定义与本口径不同 → 属不同口径、非冲突**；"
        "卡面沿用原口径并注明分组与样本量，另一分组值列 caliber-lock 备查。"
        "**严禁在卡面静默换数**。")
    _cl = _load("data/archive_stage_tour.json") or {}
    add("show_block_attribution", "场次音频切分与歌手归属", "四判据 + 一 QC；极值音归属未定",
        "含 talk/主持/观众的双人或多声部场次素材（逐块：谁在唱 + 块级分布型指标）",
        "docs/场次声学切分与归属方法论_20261010.md；data/show_blocks/*.json",
        "**四判据**：① 严格门（时长≥0.20s、HNR≥8dB、强度≥音符中位−12dB）"
        "② 原始混音谐波列（≤C2 须 1f0/3f0 成立）③ **距块内音区中心 ≤13.5 半音——仅作「存疑标记」，"
        "须人耳复核，禁止自动排除**（实测确有被标记却属真人的情形）"
        "④ **分离质量 QC**（逐秒人声轨/混音 5 频带谱形距离，直通占比 >35% 判「分离大量直通」并排除）。"
        "**极值音的歌手归属**：在「同刻多源 ＋ 更强分离 ＋ 音色/共振峰特征」三者齐备前**不可判定**，"
        "一律标 `归属未定`——不得写「某人唱到 X Hz」。另三条配套："
        "单曲直拍 ≠ 演唱起点（直拍含 talk 前导）；含 talk/观众/伴奏的场次必须先做音乐-非演唱分区再测量；"
        "换门会改变最低音读数（须报严格门与松门两套）。")
    add("stage_claimable", "历史现场层筛选素材", _cl.get("summary", {}).get("n_claimable"),
        "历史旧管线筛选记录数（非现行，不作能力依据；现行见 data/acoustic_usable_v1.json）",
        "data/archive_stage_tour.json → summary.n_claimable",
        "legacy_derived_not_current：旧管线复核标签与计数仅供历史资料盘点，不代表现行声学证据、音域极值或演唱能力；现行仅见 data/acoustic_usable_v1.json（acoustic-v1.html），保留当次历史快照计数。")
    add("vibrato_tier", "颤音速率的分层归属", "组内可纵比、跨组谨慎",
        "修音敏感度分层中的单列一档（区别于高敏感层的稳定性/音准）",
        "音频备忘 §21 / acoustic-report「六条纪律」/ 宣传词条库 #8",
        "修音改的是音高慢变轨迹，颤音速率是 ~5Hz 快速调制，**基本不动速率**；"
        "但**幅度可能受轻微影响**，故速率优先组内纵向比较（三处文本已于 2026-09-21 统一）")

    add("feedback_song_mentions", "观众反馈·曲目提及榜口径", "两栏：setlist_confirmed / mentioned_unverified（提及≠演唱）",
        "各场次观众反馈分析产物（temp/audience_analysis/*.json）的 song_top 字段",
        "project_b/analyze_audience_comments.py",
        "**2026-10-11 立规**：**「提及 ≠ 演唱」**——曲名出现在观众反馈里只代表被谈论，不代表本场唱过；"
        "分析产物分两栏 `setlist_confirmed`（已确证本场曲目，唯一可作曲目证据）与 "
        "`mentioned_unverified`（仅被提及的词，**不得用作歌单证据**，含他场曲目/点歌候选/节目名），"
        "并加跨场护栏（小红书归档只取帖子日期 ∈ [演出日, +1]）。"
        "**2026-10-10 口径变更**：① 新增**非歌曲黑名单**（节目/栏目名如 星光大道·声入人心·我是歌手；"
        "活动/主题名如 回·巡演·演唱会 及本剧名；机构/场馆名），命中即从曲目榜剔除，另存 `song_excluded` 供回溯；"
        "② 榜拆两栏：`song_top`（在本场歌单内 → 已核验）与 `song_top_pending`（不在歌单内 → **待核/非本场候选，"
        "不硬删**）；匹配做繁简/大小写/空格/变体归一；③ 本场歌单优先取长表，长表为空时回退 "
        "`data/show_setlists/<date>_<city>.json`。**只改统计口径，不改原始评论文本与证据引用**。")
    ps = _load("data/playable_songs.json") or {}
    add("playable_songs", "可试听曲目", _count(ps, "total"),
        "站内提供试听入口的曲目", "data/playable_songs.json", "")

    nc = _load("data/netease_catalog.json") or {}
    add("netease_songs", "网易云曲库曲目", _count(nc, "songs"),
        "网易云音乐侧可核验曲目", "data/netease_catalog.json", "另一平台口径，不与 QQ 音乐池混用")

    # 场次口径（长表派生）
    st = _load("data/setlists.json") or {}
    cj = _load("data/cities.json") or {}
    add("shows_all", "全站场次（旧名）", _count(cj, "show_count"),
        "六轮巡演 + 签唱会 + 其他有歌单演出", "data/cities.json（长表派生）",
        "**2026-12-13 裁定：66 = 59 巡演 + 5 签唱 + 2 其他**；新名用 setlist_shows")
    add("shows_setlists", "有歌单记录的场次", _count(st, "show_count"),
        "至少有 1 条曲目记录的场次", "data/setlists.json", "**66 = 59+5+2**；与 setlist_shows 同义")
    add("setlist_shows", "有歌单的场次（新名，替代 shows_total）", _count(st, "show_count"),
        "六轮巡演 59 + 签唱会 5 + 其他 2（2021-12-18 重庆新歌分享会、2019-04-14 忆声有你生日见面会）",
        "data/setlists.json",
        "**66**；与 activity_dates=384 严格分开，永不合用；线上大屏只覆盖官宣窗口，不含 2019-04-14 等早期场次")
    try:
        _am = _load("data/activity_master.json") or {}
        _adates = len({r.get("date") for r in (_am.get("rows") or []) if r.get("date")})
    except Exception:
        _adates = None
    add("activity_dates", "全部公开活动日期", _adates,
        "activity_master 的去重日期数（含综艺/晚会/宣传等，不等于有歌单场次）",
        "data/activity_master.json",
        "**384**；与 setlist_shows=66 严格分开，永不合用")
    add("cities", "巡演城市数", _count(cj, "city_count"), "去重城市", "data/cities.json", "")

    # 现场曲目
    live_songs = 0
    if isinstance(ei, dict):
        live_songs = sum(1 for v in (ei.get("songs") or {}).values() if v.get("live"))
    add("live_songs", "有现场记录的曲目", live_songs,
        "至少在一个场次歌单中出现过的曲目", "entity_index.json", "")

    # 知识库 / 语义层
    kb = _load("data/kb/manifest.json") or {}
    add("kb_facts", "知识库事实条数", _count(kb, "facts"), "结构化事实", "data/kb/manifest.json", "")
    ent_n = None
    if isinstance(kb.get("entities_by_type"), dict):
        ent_n = sum(kb["entities_by_type"].values())
    if ent_n is None:
        ent_n = _count(_load("data/kb/entities.json") or {}, "entity_count")
    add("kb_entities", "知识库实体数", ent_n, "人/歌/专辑/演出/城市等实体", "data/kb/manifest.json", "")
    add("kb_relations", "知识库关系数", _count(kb, "relations"), "实体间关系", "data/kb/manifest.json", "")

    sem = _load("data/kb/semantic/manifest.json") or _load("semantic/manifest.json")
    if sem:
        add("semantic_docs", "语义索引文档数", _count(sem, "doc_count", "documents", "count"),
            "可语义检索的文档块", "data/kb/semantic/manifest.json", "")

    qa = _load("data/qa_bank.json")
    qa_n = None
    if isinstance(qa, dict):
        qa_n = _count(qa, "count") or (len(qa.get("items") or []) or None)
    elif isinstance(qa, list):
        qa_n = len(qa)
    add("qa_pairs", "问答对数量", qa_n, "可引用问答（GEO 资产）", "data/qa_bank.json", "")

    # 长表原始行（真值校验用）
    try:
        import pandas as pd
        df = pd.read_excel(DEFAULT_SETLIST, sheet_name="合并长表")
        from setlist_source_review_guard import check as check_reviewed_source
        check_reviewed_source(df)
        df = df[df["曲目"].notna() & (df["曲目"].astype(str).str.strip() != "")].copy()
        df["日期"] = pd.to_datetime(df["日期"]).dt.strftime("%Y-%m-%d")
        shows = df.groupby(["日期", "场次", "巡次"]).size().reset_index(name="n")
        tour = shows["巡次"].astype(str).str.match(r"^(一巡|二巡|三巡|四巡|五巡|六巡)")
        add("shows_tour", "六轮巡演场次", int(tour.sum()),
            "一巡~六巡的巡演场次（不含签唱会）", "巡演歌单长表（单一事实源）",
            "与 setlist_shows 成对出现：全站 66 = 巡演 59 + 签唱会 5 + 其他 2")
        add("setlist_rows", "歌单曲目记录行", int(len(df)),
            "长表曲目行（含串烧拆分行前的原始记录）", "巡演歌单长表", "")
        add("setlist_songs_unique", "歌单唯一曲目（数据层归一名）",
            int(df["数据层归一名"].fillna(df["曲目"]).astype(str).str.strip().nunique()),
            "长表去重后的曲目名", "巡演歌单长表", "")
    except SetlistSourceReviewError:
        raise
    except Exception as e:
        add("shows_tour", "六轮巡演场次", None, "长表不可读", str(e), "")

    # 指数数据覆盖天数（页面"已覆盖 N 天"的唯一事实源）
    #   口径：以**已发布的指数长表**（music_index_long.csv）的唯一日期数为准，
    #   因为站点图表读的就是它；原始库文件覆盖数（music_index_raw_coverage.json）
    #   会少算补充来源的 11 天（2026-07-26~08-05），两者差异已在备忘第三十八节记录。
    try:
        import csv as _csv
        import io as _io
        from pathlib import Path as _Path
        csv_p = _Path(r"E:\wx\wx_textmine_out\music_index_long.csv")
        cov_p = _Path(r"E:\wx\wx_textmine_out\music_index_raw_coverage.json")
        dates: set[str] = set()
        if csv_p.exists():
            with _io.open(csv_p, encoding="utf-8-sig", newline="") as f:
                for row in _csv.DictReader(f):
                    v = (row.get("date") or row.get("日期") or "").strip()
                    if v:
                        dates.add(v[:10])
        raw_n = None
        if cov_p.exists():
            _c = json.loads(cov_p.read_text(encoding="utf-8"))
            raw_n = int(_c.get("span_days", 0)) - len(_c.get("missing_days") or [])
        if dates:
            note = (f"已发布长表唯一日期；{min(dates)} 至 {max(dates)}"
                    + (f"；原始库文件覆盖 {raw_n} 天（少算补充来源 11 天）" if raw_n else ""))
            add("index_days", "指数数据覆盖天数", len(dates),
                "站点图表所用指数长表的实际覆盖天数", "E:\\wx\\wx_textmine_out\\music_index_long.csv", note)
        elif raw_n:
            add("index_days", "指数数据覆盖天数", raw_n,
                "原始库文件覆盖天数（长表不可读时的回退）", "music_index_raw_coverage.json", "")
    except Exception as e:
        add("index_days", "指数数据覆盖天数", None, "数据源不可读", str(e), "")

    # 同曲配对：两套口径 + 两个 p 值（2026-10-17 用户定：旧「54 组 1.8/38.9」弃用，不上页面）
    try:
        _card = _load("data/share/cards/card_pair_54.json") or {}
        _nums = {str(n.get("label")): n.get("value") for n in (_card.get("main_numbers") or [])}
        _full = [v for k, v in _nums.items() if "主口径" in k]
        _sens = [v for k, v in _nums.items() if "敏感性" in k or "54" in str(v)]
        add("pairing_full_56",
            "同曲配对（主口径·全量）",
            f"{_full[0] if _full else 56} 组 / 中位 {_full[1] if len(_full) > 1 else 1.7} 半音 / "
            f"{_full[2] if len(_full) > 2 else 41.1}% 在 ±1 半音内",
            "同一首歌 studio↔现场 的绝对半音差；**主口径＝全量、不做事后离群筛选**",
            "data/share/cards/card_pair_54.json#main_numbers",
            "敏感性口径（剔除 2 个约 12 半音离群）：54 组 / 1.6 半音 / 42.6%——脚注并列，不替代主口径")
        add("pairing_excl_outliers_54",
            "同曲配对（敏感性·剔除离群）",
            (_sens[0] if _sens else "54 组 / 1.6 / 42.6%"),
            "剔除两个约 12 半音的离群配对后的敏感性口径",
            "data/share/cards/card_pair_54.json#main_numbers（第 4 项）",
            "只作稳健性参考；对外引用以主口径 56 组为准")
        from stat_ref import load_claim
        _claim = load_claim()
        add("pairing_p_full", "配对差异 p 值（全部配对）",
            round(float(_claim["statistics"]["p_all"]), 4),
            "自我场 vs 他人主导舞台的最低稳定音差异检验（全部配对）",
            "data/statistical_claims.json#STATS-ARCHIVE-LOW-STABLE-001.statistics.p_all", "")
        add("pairing_p_solo_only", "配对差异 p 值（仅独唱）",
            round(float(_claim["statistics"]["p_solo"]), 4),
            "同一检验的敏感性口径（仅独唱场次）",
            "data/statistical_claims.json#STATS-ARCHIVE-LOW-STABLE-001.statistics.p_solo", "")
    except Exception as e:
        add("pairing_full_56", "同曲配对（主口径·全量）", None, "口径读取失败", str(e), "")

    # 歌曲页可见口径（2026-10-24）：只渲染有王晰参与的曲目；他人独唱仅留数据层
    try:
        _sa = _load("data/songs_attribution.json") or {}
        _ex = _load("data/songs_page_exclusions.json") or {}
        _n_all = len(sm["songs"])
        _n_ex = len(set(_ex["excluded"]) & set(sm["songs"]))
        add("songs_page_visible", "歌曲页基础目录数", _n_all - _n_ex,
            "按歌曲元数据键排除已列他人独唱，小酒馆补充条目另计",
            "data/songs_meta.json + data/songs_page_exclusions.json",
            f"数据层 {_n_all} 首，页面剔除 {_n_ex} 首（他人独唱）")
        add("songs_page_excluded", "歌曲页剔除曲目数", _n_ex,
            "判为他人独唱、不在 songs.html 渲染的曲目数",
            "data/songs_page_exclusions.json", "；".join((_ex.get("excluded") or [])[:6]))
    except Exception as e:
        add("songs_page_visible", "歌曲页基础目录数", None, "口径读取失败", str(e), "")

    # 点歌 4 首「音源唯一」口径（2026-10-17 用户定）
    try:
        _sor = _load("data/song_source_of_record.json") or {}
        _recs = _sor.get("records") or []
        add("point_song_source",
            "点歌 4 首测量源（唯一）",
            len(_recs),
            "两晚点歌中**王晰独唱**的 4 首，测量源只能是工作室微博视频（中控台直出）；"
            "观众侧素材仅 corroboration_only，不进主读数；缺工作室版本则 missing_studio_source 并剔除，不得顶替",
            "data/song_source_of_record.json",
            "；".join(f"{r.get('song')}←{r.get('note_id')}#video{r.get('video_index')}" for r in _recs))
    except Exception as e:
        add("point_song_source", "点歌 4 首测量源（唯一）", None, "口径文件不可读", str(e), "")

    # 现场实测（轨迹工程）：按场次入台账的口径，**不并入录音室主口径**
    try:
        stage_p = Path(r"E:\wx\论文素材_王晰作传\音域分析\轨迹\让她降落_四版实测.json")
        if stage_p.exists():
            sd = json.loads(stage_p.read_text(encoding="utf-8"))
            rows = sd.get("rows") or []
            shows = {(r.get("city"), r.get("date")) for r in rows if r.get("date")}
            add("stage_measured_versions", "现场实测版本数", len(rows),
                "B站音轨人声分离后实测的现场演唱版本（一巡/二巡/六巡的同一首歌多场次）",
                "音域分析\\轨迹\\让她降落_四版实测.json",
                "口径纪律：现场实测按场次入台账，**不并入录音室主口径**；"
                "与 recording_studio_vocal_songs 不同范围，禁止相加或混用")
            add("stage_measured_shows", "现场实测场次数", len(shows),
                "上述现场版本覆盖的实际演出场次（同场多源只算一场）",
                "音域分析\\轨迹\\让她降落_四版实测.json",
                "同场多源仅作一致性互证，不计入场次")
    except Exception as e:
        add("stage_measured_versions", "现场实测版本数", None, "实测台账不可读", str(e), "")

    # 现场低音读数复核（2026-09-11 起：原始混音谐波列完整性 + 同场同刻多源一致）
    try:
        tour = _load("data/archive_stage_tour.json") or {}
        ts = tour.get("summary") or {}
        n_rev = ts.get("n_harmonic_reviewed")
        lo = ts.get("lowest") or {}
        if isinstance(n_rev, int):
            add("stage_low_reviewed", "巡演现场低音读数·谐波列复核通过条数", n_rev,
                "archive_stage_tour.json 中复核状态为「谐波列复核通过」的素材条数",
                "data\\archive_stage_tour.json",
                "判据：原始混音 1f0–8f0 谐波列完整性 + 同场同刻多源一致；"
                "工具 音域分析\\轨迹\\低音复核_谐波列.py（判定表与纪要留在该目录，不上站点）")
        if lo.get("hz"):
            add("stage_lowest_hz", "历史巡演现场最低读数（非现行）", lo.get("hz"),
                "旧管线历史快照筛选读数（Hz，legacy_derived_not_current；现行见 data/acoustic_usable_v1.json）",
                "data\\archive_stage_tour.json",
                f"历史归档出处：{lo.get('song')}｜{lo.get('city')} {lo.get('date')}｜旧复核标签 {lo.get('verify')}；"
                "仅保留历史原始读数，不作现行稳定音、音域极值或能力依据；现行仅见 data/acoustic_usable_v1.json（acoustic-v1.html）")
    except Exception as e:
        add("stage_low_reviewed", "巡演现场低音读数·谐波列复核通过条数", None, "巡演层数据不可读", str(e), "")

    # 跨素材精测层的人工登记「触达音」（2026-09-11 起：有证据的"到过的最低音"，不作稳定音）
    try:
        voc = _load("data/archive_vocal.json") or {}
        for s in (voc.get("songs") or []):
            if s.get("reach_evidence") and s.get("reach_hz"):
                cid = "reach_" + re.sub(r"\W+", "", str(s.get("name") or ""))
                add(cid, f'{s.get("name")} 念诵段触达音（{s.get("reach_note")}）', s.get("reach_hz"),
                    f'录音室 MV / 念诵段 @{s.get("reach_time_s")}s：混音带限自相关 + 外部耳测；'
                    f'属触达级，**不并入稳定音口径**',
                    "data\\archive_vocal.json#songs[].reach_*",
                    f'{s.get("reach_status")}；引擎 {s.get("reach_engine")}；依据 {s.get("reach_evidence")}')
            for e in (s.get("live_low_events") or []):
                add("reach_live_" + re.sub(r"\W+", "", str(s.get("name") or "")),
                    f'{s.get("name")} 现场念诵段低音事件（{e.get("note")}）', e.get("hz"),
                    f'{e.get("source")}｜@{e.get("t_s")}s（{e.get("dur_s")}s）：{e.get("status")}；'
                    f'属触达级，**不并入稳定音口径**',
                    "data\\archive_vocal.json#songs[].live_low_events",
                    "低音成分归属（人声/伴奏）未判定；不作能力主张")
    except Exception as e:
        add("reach_duotingyouyi", "多听有益 念诵段触达音", None, "archive_vocal.json 不可读", str(e), "")

    # 7.1 低音区动态范围（2026-09-13）：已过复核门槛的音级聚合，P5/P95 稳健分位
    try:
        dr = _load("data/archive_dynamic_range.json") or {}
        for c in (dr.get("classes") or []):
            d = c.get("dynamic_range_db") or {}
            if d.get("range_db") is None:
                continue
            add("dynamic_range_" + str(c.get("note")).replace("#", "s"),
                f'{c.get("note")} 低音区动态范围（P95−P5）', d.get("range_db"),
                f'已过复核门槛的音级 {c.get("note")}（{c.get("hz") or ""}）：'
                f'pp {d.get("pp_dbfs")} dBFS → mf {d.get("mf_dbfs")} dBFS，n={c.get("n")} 次出现 / '
                f'{len(c.get("songs") or [])} 曲',
                "data\\archive_dynamic_range.json#classes[]",
                "复用人声分离轨逐音符短时 RMS 的稳健分位，**不是单音教科书 pp/mf**；"
                f'{d.get("status")}；A1/A#1 未复核，不入本口径')
    except Exception as e:
        add("dynamic_range_B1", "B1 低音区动态范围", None, "archive_dynamic_range.json 不可读", str(e), "")

    # 7.5 自动化分析管线队列规模
    try:
        aq = _load("data/analysis_queue.json") or {}
        items = aq.get("items") or []
        add("analysis_queue_items", "自动化分析管线队列条目数", len(items),
            "data/analysis_queue.json：新增分析对象（含横向对比候选歌手）的唯一入口",
            "data\\analysis_queue.json#items",
            "状态流转 pending→fetched→analyzed；未测歌手不填估计值，只登记")
    except Exception as e:
        add("analysis_queue_items", "自动化分析管线队列条目数", None, str(e), "", "")

    # 歌曲×场次索引（2026-09-14：原 289 条场次问答改形为表，数据一条不丢）
    try:
        ss = _load("data/songs_shows_index.json") or {}
        add("songs_shows_rows", "歌曲×场次索引记录数", ss.get("row_count"),
            '全站 %s 场歌单展开：%s 首歌曲 × 场次' % (ss.get("show_count"), ss.get("song_count")),
            "data\\songs_shows_index.json",
            "同场同题名只计一场，曲目记录按出现次数保留，含嘉宾与串烧；原「某歌在哪些演出唱过」289 条问答改形为此表")
        add("songs_shows_songs", "歌曲×场次索引·歌曲数", ss.get("song_count"),
            "同表口径：出现在已收录歌单中的不同歌曲数",
            "data\\songs_shows_index.json", "")
    except Exception as e:
        add("songs_shows_rows", "歌曲×场次索引记录数", None, str(e), "", "")

    # Phase 0 歌曲版本账本（2026-12-13）：mid 是版本；base_name 是 work
    try:
        _sr = _load("data/graph/song_registry.json") or {}
        _ss = _sr.get("summary") or {}
        add("song_work_versions", "公开登记版本数（mid）", _ss.get("versions"),
            "公开登记版本层：每个 mid 一条；平台监测源全量另计", "data/graph/song_registry.json",
            "公开登记版本与歌曲作品数、平台追踪链接总数不可混用")
        add("song_on_shelf", "在架歌曲版本数", _ss.get("song_on_shelf"),
            "xlsx 状态=在用（不含节目/宣传物料）", "data/graph/song_registry.json",
            "**576**；与 on_shelf 总数 587 不同（587 含 11 条在架宣传物料）")
        add("song_withdrawn", "已下架歌曲版本数", _ss.get("song_withdrawn"),
            "xlsx 已下架（不含节目/宣传物料）", "data/graph/song_registry.json",
            "**7**；另有 1 条已下架宣传物料，withdrawn 总数 8")
        add("song_works", "歌曲作品数（全集）", _ss.get("song_works"),
            "xlsx ∪ 巡演引用的 song_archive ∪ live_only", "data/graph/song_registry.json",
            "作品、巡演档案、节目及物料分列，见歌曲登记汇总")
        add("song_works_tracked", "有指数追踪的歌曲作品数", _ss.get("song_works_tracked"),
            "song_registry source=xlsx_tracking", "data/graph/song_registry.json",
            "**361**；是全集的子集")
        add("song_works_archive", "巡演档案补入歌曲作品数", _ss.get("song_works_archive"),
            "song_archive 中巡演标题实际引用的作品", "data/graph/song_registry.json",
            "不含笔记/占位符")
        add("song_works_live_only", "仅现场/无 mid 歌曲作品数", _ss.get("song_works_live_only"),
            "巡演标题无 xlsx/archive 记录，建 live_only work", "data/graph/song_registry.json",
            "**4**（3 首单曲 + 1 个串烧段）")
        add("archive_only_full", "song_archive 中 xlsx 之外的作品数", _ss.get("archive_only_full"),
            "song_archive 唯一名 − xlsx 歌曲 work", "data/graph/song_registry.json",
            "未入平台表的作品另计")
        add("archive_not_in_tour", "archive 有记录但未进巡演的作品数", _ss.get("archive_not_in_tour"),
            "song_archive 中未出现在任何歌单的作品", "data/graph/song_registry.json",
            "**149**；暂不展示")
        add("material_count", "公开登记宣传物料数", _ss.get("materials"),
            "公开作品登记中的宣传物料类", "data/graph/song_registry.json",
            "宣传物料不计入歌曲作品数")
        add("song_honored", "有荣誉标记的版本数", _ss.get("honors"),
            "xlsx 荣誉 非空", "data/graph/song_registry.json", "**69**")
        add("program_count", "声音节目数", _ss.get("programs"),
            "xlsx 状态=播客（小酒馆 106 + 城市漫行 26 + 其他 6）", "data/graph/song_registry.json",
            "**138**；不是 songs_meta 的 214")
        _ssi = _load("data/songs_shows_index.json") or {}
        add("song_tour_songs", "歌曲×场次索引·标题数", _ssi.get("song_count"),
            "全站有歌单场次的曲目标题数；含 2019-04-14 新增 3 首", "data/songs_shows_index.json",
            "题名按现行歌曲×场次索引去重")
        add("song_variant_groups", "同名多 mid 组", _ss.get("variant_groups"),
            "xlsx 基名对应 >1 mid 的组数", "data/graph/song_registry.json",
            "**161**（在架 159）；不是 52")
    except Exception as e:
        add("song_work_versions", "公开登记版本数（mid）", None, str(e), "", "")

    # 爵士 / Bossa Nova 曲目线（2026-09-14 独立成页）
    try:
        jz = _load("data/jazz_repertoire.json") or {}
        _jn = len(jz.get("rows") or [])
        if _jn:
            add("jazz_repertoire_songs", "爵士/Bossa Nova 曲目线条目数", _jn,
                "站内歌单中判定为爵士/Bossa Nova 的曲目数（依据：歌单备注 + 曲目风格归属）",
                "project_b\\build_jazz_page.py", "非声学判定；只统计已收录进歌单的场次")
    except Exception as e:
        add("jazz_repertoire_songs", "爵士/Bossa Nova 曲目线条目数", None, str(e), "", "")

    # 微博语料分层（2026-09-14 第三批盘点：如实登记，避免"哪个数是真的"）
    # 数据源在仓库外（E:\wx\...），不可用时跳过，不阻塞部署。
    _WB = r"E:\wx\私有工具\weibo_merged"
    _BJH = r"E:\wx\私有工具\weibo_baijiahao_archive"
    try:
        _ap = os.path.join(_WB, "weibo_all_posts.json")
        _bk = os.path.join(_WB, "weibo_book_posts.json")
        _n_ap = len((_load_abs(_ap) or {}).get("posts") or [])
        _n_bk = len((_load_abs(_bk) or {}).get("posts") or [])
        if _n_ap:
            add("weibo_all_posts", "四源统一微博帖数", _n_ap,
                "工作室微博 + 百家号 + 本人微博（统一表，本地档案不进 git）",
                "E:\\wx\\私有工具\\weibo_merged\\weibo_all_posts.json",
                "注意：其 source=本人微博 那批仅 2024-12 之后；2014-2018 由微博书承载")
        # 各账号「可见内容」实数（2026-09-14 实测确认，非 API 计数器）
        add("weibo_personal_visible", "本人微博当前可见帖数", 33,
            "王晰本人账号（1292815744）经 API 抓取到的全部可见帖 —— "
            "**实测确认已抓完**：末页无下一页游标、增量新增 0 条",
            "E:\\wx\\私有工具\\weibo_archive\\index.json",
            "半年可见所致：仅 2024-12-16 ~ 2026-09-10；API 的 total 1936 是账号计数器，非可抓条数；"
            "2014–2023 的个人原话由微博书承载（871 条）")
        add("weibo_studio_archived", "工作室微博已归档帖数", 2206,
            "王晰工作室（7215995153）2019-08-08 ~ 2026-09-04 逐条归档",
            "E:\\wx\\私有工具\\weibo_archive_studio\\index.json",
            "API total 2225，差 19 条属增量（2019-08 ~ 2026-09-04 区间已全）")
        if _n_bk:
            add("weibo_book_posts", "微博书 OCR 基准帖数", _n_bk,
                "微博书（3 册）OCR 帖 —— 2014-2018 本人原话的主干来源",
                "E:\\wx\\私有工具\\weibo_merged\\weibo_book_posts.json",
                "⚠️ 其 date 字段是从页面页脚推的月桶，做年代统计须改用 corpus 文件名日期")
    except Exception as e:
        add("weibo_all_posts", "四源统一微博帖数", None, str(e), "", "")

    try:
        _sc = os.path.join(_WB, "shaocheng_posts_wangxi.json")
        _sc_all = os.path.join(_WB, "shaocheng_posts.json")
        _d = _load_abs(_sc) or {}
        _n = len(_d.get("posts") or [])
        if _n:
            add("shaocheng_wangxi_posts", "少城时代官博·王晰相关帖数", _n,
                "少城时代（UID 1629398873）2016-08-12 ~ 2021-03-11 的王晰相关帖，含转发",
                "E:\\wx\\私有工具\\weibo_merged\\shaocheng_posts_wangxi.json",
                "来源：searchProfile 定向搜索（非全量时间线）；含转发是刻意的——本人微博半年可见会丢转发可见性")
        _da = _load_abs(_sc_all) or {}
        _na = len(_da.get("posts") or [])
        if _na:
            add("shaocheng_union_posts", "少城时代官博·23词搜索并集（含其他艺人）", _na,
                "同账号 23 个关键词并集（多艺人厂牌号：张靓颖/王铮亮/赵露思…）",
                "E:\\wx\\私有工具\\weibo_merged\\shaocheng_posts.json",
                "**不可当王晰语料用**（王晰相关仅 %d 条）；王晰子集见 shaocheng_wangxi_posts" % _n)
    except Exception as e:
        add("shaocheng_wangxi_posts", "少城时代官博·王晰相关帖数", None, str(e), "", "")

    # 百家号（2026-09-14 补齐 8~9 月缺口后）
    try:
        _bj = _load_abs(os.path.join(_BJH, "baijiahao_archive.json")) or {}
        _ba = _bj.get("articles") or []
        if _ba:
            _dr = _bj.get("date_range") or ["", ""]
            add("baijiahao_articles", "王晰百家号帖数", len(_ba),
                "百家号（另一账号，非本人微博）：%s ~ %s" % (_dr[0], _dr[1]),
                "E:\\wx\\私有工具\\weibo_baijiahao_archive\\baijiahao_archive.json",
                "2026-09-14 补齐 8~9 月（619→625）；语料目录 wx_textmine_corpus\\百家号 同步为同等条数")
    except Exception as e:
        add("baijiahao_articles", "王晰百家号帖数", None, str(e), "", "")

    # 电台/音频节目（2026-09-14 建档：只著录元数据，不下载音频）
    try:
        ra = _load("data/radio_archive.json") or {}
        eps = sum(len(x.get("episodes") or []) for x in (ra.get("series") or []))
        ser = ra.get("series") or []
        if eps or ser:
            add("radio_episodes_archived", "电台节目已著录单集数", eps,
                "已逐集著录（标题/日期/时长/平台）的单集数，跨 %d 个系列" % len(ser),
                "data\\radio_archive.json#series[].episodes",
                "**全部来自粉丝二手存档**（B站饭制合集 + 网易云 DJ 电台）；官方平台（荔枝FM 63 集 / "
                "QQ音乐城市漫行 25 周）为客户端渲染 + 接口签名保护，纯 HTTP 不可得，未著录")
            add("radio_singles_archived", "电台/读诗单条已著录数", len(ra.get("singles") or []),
                "单集/读诗/读信类条目（含音乐图书馆专访、好梦时刻第11期等）",
                "data\\radio_archive.json#singles", "")
            add("radio_unverified_items", "电台档案·待核项数", len(ra.get("unverified") or []),
                "无法核验、已单列的条目（含荔枝 63 集清单、ELLE 8 条微博、城市漫行 25 周等）",
                "data\\radio_archive.json#unverified",
                "**不可当既成事实引用**；官方期数 63/25/7 均属此类")
    except Exception as e:
        add("radio_episodes_archived", "电台节目已著录单集数", None, str(e), "", "")

    # 声音素材库（2026-09-14：下载 + 转写全链路；媒体只本地留存，转写稿入库）
    try:
        vc = _load("data/voice_corpus.json") or {}
        c = vc.get("counts") or {}
        if c.get("items"):
            add("voice_corpus_items", "声音素材转写条目数", c.get("items"),
                "已下载并完成转写的音频/视频单集数，跨 %s 个系列" % c.get("series"),
                "data\\voice_corpus.json#items",
                "媒体原件在 E:\\wx\\声音素材库（不入 git）；转写稿由 faster-whisper large-v3-turbo 本地生成"
                "（vad_filter=False —— 开关会滤掉低音人声）")
            add("voice_corpus_chars", "声音素材转写全文字数", c.get("chars"),
                "全部转写稿字符数（可检索语料规模）",
                "data\\voice_corpus.json#items[].text", "")
            add("voice_corpus_minutes", "声音素材总时长（分钟）", c.get("duration_minutes"),
                "已下载音频/视频的总时长", "data\\voice_corpus.json#counts", "")
    except Exception as e:
        add("voice_corpus_items", "声音素材转写条目数", None, str(e), "", "")

    # 文本挖掘管线产出（E:\wx\wx_textmine_out，本地；2026-09-15 补登记）
    try:
        _TM = r"E:\wx\wx_textmine_out"
        _corpus = 0
        _cp = os.path.join(_TM, "corpus.jsonl")
        if os.path.exists(_cp):
            import collections as _c
            _src = _c.Counter()
            for _line in Path(_cp).read_text(encoding="utf-8").splitlines():
                try:
                    _src[json.loads(_line)["source"]] += 1
                    _corpus += 1
                except Exception:
                    pass
            if _corpus:
                add("textmine_corpus", "文本挖掘语料条数", _corpus,
                    "wx_textmine 管线的 corpus.jsonl 条数，来自 %d 个来源" % len(_src),
                    "E:\wx\wx_textmine_out\corpus.jsonl",
                    "来源分布：" + "、".join("%s %d" % kv for kv in _src.most_common()))
        _mt = _load_abs(os.path.join(_TM, "master_timeline.json")) or []
        _mev = _mt if isinstance(_mt, list) else (_mt.get("events") or [])
        if _mev:
            add("textmine_events", "文本挖掘抽取事件数", len(_mev),
                "从语料抽取的带日期事件（LLM 抽取，未经人工复核）",
                "E:\wx\wx_textmine_out\master_timeline.json",
                "**不得直接当站内事实引用**；站内精选时间轴另计（data/timeline.json）")
        _ee = _load_abs(os.path.join(_TM, "event_effects.json")) or {}
        _eev = _ee if isinstance(_ee, list) else (_ee.get("effects") or [])
        if _eev:
            add("event_effects_edges", "事件×歌曲 效应边数", len(_eev),
                "事件前后窗口的指数变化（baseline/post/effect_pct/spike_z/significant）",
                "E:\wx\wx_textmine_out\event_effects.json",
                "口径注意：该项目文档旧值记为 19698，2026-09-15 管线重跑后为现值；"
                "引用时须与「84场×2960观测」区分，不可混用")
    except Exception as e:
        add("event_effects_edges", "事件×歌曲 效应边数", None, str(e), "", "")

    # 声音素材库媒体清册（本地留存，不入 git）
    try:
        mm = _load_abs(os.path.join(r"E:\wx\声音素材库", "manifest", "media_manifest.json")) or {}
        items = mm.get("items") or []
        n_files = sum(len(x.get("local_files") or []) for x in items)
        n_dl = sum(1 for x in items if x.get("status") == "downloaded")
        if n_files:
            add("media_library_files", "声音素材库已下载媒体文件数", n_files,
                "本地留存的音频/视频文件数（跨 %d 个条目，%d 个条目已下载）" % (len(items), n_dl),
                "E:\\wx\\声音素材库\\manifest\\media_manifest.json",
                "**媒体原件不入 git、不公开**；下载器见 project_b\\download_media.py 等")
            add("media_library_pending", "声音素材库待采条目数",
                sum(1 for x in items if x.get("status") != "downloaded"),
                "因平台限制未下载的条目（荔枝 63 集 / QQ音乐城市漫行 / 三体单曲 / 好梦时刻 等）",
                "E:\\wx\\声音素材库\\manifest\\media_manifest.json",
                "原因逐条记在 blocked_reason；需人工浏览器协助")
    except Exception as e:
        add("media_library_files", "声音素材库已下载媒体文件数", None, str(e), "", "")

    # 收听峰值（2026-11-11 起改为「当天全部批次取最大 + 记录出现时间」）
    try:
        import glob as _g, re as _re
        import pandas as _pd
        _pairs, _days, _files = set(), set(), 0
        for _f in _g.glob(r"E:\wx\指数vs\*quick*.xlsx"):
            _b = os.path.basename(_f)
            _m = _re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})_(\d{2})(\d{2})", _b)
            if not _m:
                continue
            _d = "%s-%02d-%02d" % (_m.group(1), int(_m.group(2)), int(_m.group(3)))
            try:
                _df = _pd.read_excel(_f)
            except Exception:
                continue
            if "当前收听人数" not in _df.columns or "歌曲名称" not in _df.columns:
                continue
            _v = _df[_df["当前收听人数"].notna()]
            for _nm in _v["歌曲名称"].astype(str).str.strip():
                if _nm and _nm.lower() != "nan":
                    _pairs.add((_d, _nm))
            _days.add(_d)
            _files += 1
        add("listeners_peak_daily", "收听峰值覆盖（曲目×日）", len(_pairs),
            "%d 个批次文件 / %d 天（E:\\wx\\指数vs）" % (_files, len(_days)),
            "project_b/QQ音乐大屏生成器_GEO优化版_源码.py → dashboard_data.json",
            "每日取当天全部批次的最大收听，并记录峰值出现时间（peak_at）；"
            "实测 18 点占 69%、18 点后合计 96%，其余 4% 出现在上午 8–13 点")
    except Exception as _e:
        add("listeners_peak_daily", "收听峰值覆盖（曲目×日）", None, str(_e), "", "")

    # 长表 listeners 列（2026-11-13 起）：quick 批次的当日最高收听，日期取文件名当天
    try:
        import pandas as _pd2
        _lp = r"E:\\wx\\wx_textmine_out\\music_index_long.csv"
        _lg = _pd2.read_csv(_lp)
        if "listeners" in _lg.columns:
            _n = int(_lg["listeners"].notna().sum())
            _days = int(_pd2.to_datetime(_lg.loc[_lg["listeners"].notna(), "date"]).dt.date.nunique())
            _songs = int(_lg.loc[_lg["listeners"].notna(), "song"].nunique())
            add("long_table_listeners", "指数长表·收听列（曲目×日）", _n,
                "%d 天 / %d 首（music_index_long.csv 的 listeners 列）" % (_days, _songs),
                "E:\\wx\\wx_textmine\\00_build_matrix.py",
                "quick 批次取当日最高收听，日期用文件名当天（不回退）；"
                "index 列是昨日音乐指数（full 文件，日期回退一天），两列互补不互相覆盖")
    except Exception as _e2:
        add("long_table_listeners", "指数长表·收听列（曲目×日）", None, str(_e2), "", "")

    return [x for x in out if x["value"] is not None]


def render_md(items: list[dict], generated_at: str) -> str:
    lines = [
        "# 口径登记表（单一事实源 · 数字字典）",
        "",
        f"> 生成时间：{generated_at}　｜　生成脚本：`project_b/build_calibers.py`（幂等，部署时自动重跑）",
        ">",
        "> **纪律**：任何页面/论文/宣传材料引用数字，必须同时给出本表 id 与范围。",
        "> 不同范围的数字**不是矛盾**，混用才是错误。场次数必须成对出现（全站 = 巡演 + 签唱会）。",
        "",
        "| id | 名称 | 数值 | 范围 | 来源 |",
        "|---|---|---|---|---|",
    ]
    for x in items:
        lines.append(f"| `{x['id']}` | {x['label']} | **{x['value']}** | {x['scope']} | `{x['source']}` |")
    lines += ["", "## 常见误用", "",
              "- ❌ 把 `song_archive`(748) 当作'追踪曲目'——追踪曲目是 `tracked_songs`（见上方登记值）。",
              "- ❌ 把 `tracked_links` 与 `tracked_songs` 混为一谈——前者是链接单位。",
              "- ❌ 用'60 场'或'65 场'描述巡演——正确是 `shows_tour`(59) 或 `setlist_shows`(66 = 59+5+2)。",
              "- ❌ 跨平台比曲目数（QQ 池 vs 网易云）——平台口径不同，不可相加或相减。",
              ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="口径登记表生成器")
    ap.add_argument("--check", action="store_true", help="只检查是否与已登记文件一致")
    args = ap.parse_args()

    items = collect()
    # Public provenance labels only; collection still uses the authorized local data.
    import re
    for row in items:
        source = row.get("source")
        if isinstance(source,str) and re.match(r"^[A-Za-z]:[\\/]",source):
            row["source"] = "本地资料 · "+re.split(r"[\\/]",source)[-1]+"（私有）"
        for field in ("scope","note"):
            value = row.get(field)
            if isinstance(value,str):
                value = re.sub(r"[A-Za-z]:[\\/][^\s（（；，,]*[\\/]声音素材库", "本地声音素材库", value)
                value = re.sub(r"[A-Za-z]:[\\/][^\s（（；，,]*[\\/]指数vs", "本地指数批次库", value)
                row[field] = value
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    payload = {"generated_at": generated_at, "count": len(items), "calibers": items}
    md = render_md(items, generated_at)

    out_json = ROOT / "data" / "calibers.json"
    out_md = ROOT / "data" / "calibers.md"
    new_json = json.dumps(payload, ensure_ascii=False, indent=2)

    drift = []
    if out_json.exists():
        old = json.loads(out_json.read_text(encoding="utf-8"))
        old_map = {x["id"]: x["value"] for x in old.get("calibers", [])}
        new_map = {x["id"]: x["value"] for x in items}
        for k in sorted(set(old_map) | set(new_map)):
            if old_map.get(k) != new_map.get(k):
                drift.append(f"{k}: {old_map.get(k)} -> {new_map.get(k)}")

    print("=" * 68)
    print("口径登记表（build_calibers.py）")
    print("=" * 68)
    for x in items:
        print(f"  {x['id']:22s} {str(x['value']):>7s}  {x['label']}")
    if drift:
        print("\n与上次登记相比的变化：")
        for d in drift:
            print("  -", d)

    if args.check:
        if drift:
            sys.exit(1)
        print("\n登记表与数据一致 ✅")
        return

    out_json.write_text(new_json, encoding="utf-8")
    out_md.write_text(md, encoding="utf-8")
    print(f"\n[OK] {out_json.relative_to(ROOT)}｜{out_md.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
