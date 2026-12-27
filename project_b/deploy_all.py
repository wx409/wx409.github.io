#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键部署流水线：长表/数据更新后，按序执行全部生成脚本并提交 git。

流程（与交接文档一致）：
  1. generate_cities_json.py    -> data/cities.json + map/index.html（地图）
  2. generate_tour_index.py     -> live/index.html（巡演目录，读长表）
  3. update_index_table.py      -> 首页表格（读 dashboard 效应）
  4. build_entity_index.py      -> entity_index.json（跨站关系图谱）
  5. build_city_guides.py       -> data/city_guides.json（22 城攻略，保留 web_tips）
  6. build_story.py             -> story.html（数据故事页）
  7. tavern/_build_episodes.py  -> tavern/ep/*.html（小酒馆逐字稿页）
  8. tavern/_build_songs_compact.py -> tavern/songs_compact.json
  9. build_music_index.py       -> data/music-index.*（音乐数据周报）
  10. git add/commit            -> 自动提交（推送需手动，沙箱限制）

用法：
  python project_b/deploy_all.py            # 完整部署（推荐）
  python project_b/deploy_all.py --no-git   # 只生成不提交（预览/调试）
  python project_b/deploy_all.py --commit "自定义提交信息"

完整说明文档：docs/deploy_all流水线使用说明.md
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# 强制 stdout/stderr 走 UTF-8：计划任务环境默认 GBK 控制台，遇到 ▶ 等符号会
# 抛 UnicodeEncodeError 导致整条链路中止（2026-08-17 8:49 曾因此崩溃）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from core_runtime import single, timed, require_clean
ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# (脚本路径, 说明, 是否关键) —— 关键脚本失败则中止
STEPS = [
    (r"E:\wx\私有工具\generate_cities_json.py", "地图 cities.json + map/index.html", True),
    (ROOT / "generate_tour_index.py", "巡演目录 live/index.html", True),
    (ROOT / "update_index_table.py", "首页表格（效应注入）", True),
    (ROOT / "project_b" / "build_home.py", "首页动态槽（最新场次摘要卡）", False),
    (ROOT / "project_b" / "inject_vocal_summary.py", "vocal.html 严格版跳转", True),
    (ROOT / "project_b" / "inject_index_facts.py", "首页事实块（轮次/城市/覆盖天数/Last updated 派生）", True),
    (ROOT / "project_b" / "build_setlists.py", "歌单 data/setlists.json（全站有歌单场次）", True),
    (ROOT / "project_b" / "build_entity_index.py", "跨站关系 entity_index.json", True),
    (ROOT / "project_b" / "build_songs_meta.py", "歌曲元数据 data/songs_meta.json", True),
    (ROOT / "project_b" / "build_songs_shows.py", "歌曲×场次索引 songs-shows.html + data/songs_shows_index.json", True),
    (ROOT / "project_b" / "build_registry_setlist_projection.py", "歌单关联与经审核作品登记投影（未知身份停止）", True),
    (ROOT / "project_b" / "build_setlist_search.py", "歌单搜索索引（保留非歌单条目）", True),
    (ROOT / "project_b" / "update_songs_meta_tags.py", "歌曲库页头计数（从 songs_meta 派生）", False),
    (ROOT / "project_b" / "build_statistical_claims.py", "P4-1 统计事实主记录 data/statistical_claims.json", True),
    (ROOT / "project_b" / "build_kb_graph.py", "知识库三层 data/kb/*.json", True),
    (ROOT / "project_b" / "build_claim_constraints.py", "P4-2 证据边界约束 data/claim_constraints.json（10 约束/41 限定语）", True),
    # audit_claim_constraints checks current pages; a scheduled setlists refresh can
    # rebuild live/setlists.html without the constraint block, so inject idempotently
    # before the early audit (the post-build_nav injections later in STEPS remain).
    (ROOT / "project_b" / "inject_claim_constraints.py", "P4-2 审计前幂等注入证据边界块（修 setlists 刷新后早审误报）", True),
    (ROOT / "project_b" / "build_fact_registry.py", "P3-C 稳定事实注册表 data/fact_registry.json（20 题，带 constraint_ids）", True),
    (ROOT / "project_b" / "build_qa_citations.py", "P3-C 高频 QA 引用层（fact_ids/citations/constraint_ids）", True),
    (ROOT / "project_b" / "audit_fact_registry.py", "P3-C 事实注册表/QA引用/三层映射审计", True),
    (ROOT / "project_b" / "audit_claim_constraints.py", "P4-2 约束/41限定语/QA页面适用覆盖审计", True),
    # 必须紧跟 build_kb_graph 之后：后者每次重建 KB，会抹掉声音素材并入的部分
    (ROOT / "project_b" / "integrate_voice_kb.py", "声音素材并入知识库（voice_series/voice_episode + 事实关系）", True),
    (ROOT / "tools" / "build_kb_vectors.py", "知识库语义索引 data/kb/semantic/*（需sentence-transformers，缺依赖停止）", True),
    (ROOT / "tools" / "build_qa_page.py", "问答库静态页 qa.html（实质问答 + FAQPage；需 build_kb_graph 先跑）", True),
    (ROOT / "project_b" / "build_songs_page.py", "歌曲库页 songs.html", True),
    (ROOT / "project_b" / "build_works_registry_page.py", "作品版本入口 works-registry.html（preferred + per-mid 峰值）", False),
    (ROOT / "project_b" / "build_jazz_page.py", "爵士/Bossa Nova 曲目专区 jazz.html（读 setlists + 专辑实测）", False),
    (ROOT / "project_b" / "inject_essay_quotes.py", "歌迷赏析摘录注入（首页听众说 + 巡演页；数据 data/essay_quotes.json）", False),
    (ROOT / "project_b" / "build_setlists_page.py", "歌单索引页 live/setlists.html", True),
    (ROOT / "project_b" / "generate_city_guides.py", "22 城攻略 data/city_guides.json", True),
    (ROOT / "project_b" / "build_story.py", "数据故事 story.html", True),
    (ROOT / "project_b" / "build_fan_essays.py", "歌迷赏析索引 data/fan_essays.json（仅元数据，不转载全文）", False),
    (ROOT / "project_b" / "build_academic.py", "学术研究页 academic.html（读 data/literature.json + fan_essays.json）", False),
    (ROOT / "project_b" / "verify_album_dates.py", "专辑发行日期 QQ 音乐核验（回写 release_date 精确日期）", False),
    (ROOT / "project_b" / "auto_new_song_vocal.py", "新歌入声学记录·只检测不改数据（--check；实测需人工确认后手动跑）", False, ["--check"]),
    (ROOT / "project_b" / "refresh_vocal_pages.py", "音域三页数据同步（输入有变化才跑生产脚本，幂等）", False),
    (ROOT / "project_b" / "build_skill_card.py", "每日唱功卡片 data/skill_cards.json + 本地传记素材归档", False),
        (ROOT / "project_b" / "build_show_blocks.py", "块级数据（双人场次）", True),
    (ROOT / "project_b" / "inject_show_blocks.py", "★ 注入块级到 archive_stage_tour.json（必须在聚合器之后、页面渲染之前，防双写覆盖）", True),
    (ROOT / "project_b" / "apply_sub_b1_marks.py", "低音带/58.2 标记（防巡演报告重建后丢失；幂等）", False),
(ROOT / "project_b" / "build_stage_page.py", "现场音域双层页 stage.html（王晰主导巡演现场 + 他人主导舞台）", False),
    (ROOT / "project_b" / "build_cut_templates.py", "模板卡四张 + weekly5 + 最近更正", False),
    (ROOT / "project_b" / "build_live_material_ledger.py", "现场素材台账 live-materials.html（每日追加）", False),
    (ROOT / "project_b" / "build_show_assignment.py", "场次认领 data/show_assignment.json（素材→具体场次，六级证据）", False),
    (ROOT / "project_b" / "build_coverage_index.py", "场次覆盖索引 data/coverage_index.json（有实测 vs 有素材 两口径 + 待采清单）", False),
    (ROOT / "project_b" / "build_asset_streams.py", "横向素材积攒看板 data/asset_streams.json", False),
    (ROOT / "project_b" / "build_explore_findings.py", "声学探索·可写方向清单", False),
    (ROOT / "project_b" / "build_audio_assets.py", "音频资产台账 data/audio_assets.json", False),
    (ROOT / "project_b" / "build_topic_page.py", "颤音指纹专题页 topic-vibrato.html", False),
    (ROOT / "project_b" / "build_topic_deepdives.py", "写作专题三题 data/topic_deepdives.json", False),
    (ROOT / "project_b" / "build_acoustic_report.py", "粉丝声学全量报告 acoustic-report.html（理论+实测+台账+图表+选曲，随数据自动刷新）", False),
    (ROOT / "project_b" / "build_cover_catalog.py", "曲目谱系 data/cover_catalog.json（293 首选曲行为：场次/首唱末唱/自有或翻唱/有无指数）", False),
    (ROOT / "project_b" / "build_cover_analysis.py", "翻唱价值分析 data/cover_analysis.json（选曲指纹/同曲多版本方差/音区适配/语言跨度/自有vs翻唱 DiD）", False),
    # 2026-12-25 P0：旧 E 盘 generate_voice_page.py（会重建旧 voice.html 读数页）已从自动发布链移除；
    # 严格限用版只保留 acoustic-v1.html；voice.html 必须保持 quarantine STUB，绝不回灌旧读数/改 robots。
    (ROOT / "project_b" / "refresh_voice_chain.py", "声学汇总刷新（严格 quarantine：不向隔离旧页注入旧读数/不改 robots）", False),
    (ROOT / "project_b" / "build_skill_page.py", "唱功实测页 skill.html（七维实测 + 今日唱功卡片）", False),
    (ROOT / "project_b" / "build_vocal_longtable.py", "声学统一长表 + 复核台账（4 套 JSON / 3 处复核状态 归一）", False),
    (ROOT / "project_b" / "apply_sub_b1_marks.py", "低音带/58.2 标记回填（长表重建后；幂等）", False),
    (ROOT / "project_b" / "build_album_verify.py", "专辑层复核状态 data/album_verify_status.json（A3 终裁 → per-song/album）", False),
    (ROOT / "project_b" / "build_vocal_longtable.py", "长表与旧源一致性校验（漂移即告警）", False, ["--check"]),
    (ROOT / "project_b" / "inject_long_notes.py", "长声实测注入（从 data/archive_long_notes.json 派生，幂等）", False),
    (ROOT / "project_b" / "inject_top_verified.py", "人耳确认读数注入（listening_verdicts 派生，幂等）", False),
    (ROOT / "project_b" / "audit_extreme_prior.py", "极值先验审计（用该曲已知音域做上限，防假极值上线）", False),
    (ROOT / "project_b" / "track_event_lifecycle.py", "活动生命周期追踪（官宣/开票/开演的指数前后窗口）", False),
    (ROOT / "project_b" / "elevator_definition.py", "电梯定义句（首页/问答库/llms/Person 单一事实源）", True),
    (ROOT / "project_b" / "build_calibers.py", "口径登记表 data/calibers.json+md（数字字典，禁混用）", True),
    (ROOT / "project_b" / "run_generate_llms.py", "llms.txt（仓库版本化严格生成器：新馆优先 + v1.0 严格限用版；计数从各 manifest 自动派生）", True),
    (ROOT / "tavern" / "_build_episodes.py", "小酒馆逐字稿页", True),
    (ROOT / "project_b" / "build_dongyan_page.py", "东演合作专区页 dongyan.html（草原之夜 / 沉响与长歌；数字从 activity_master 派生）", False),
    (ROOT / "project_b" / "comment_insights.py", "听众之声数据 data/voices.json（私有评论库→公开聚合）", False),
    (ROOT / "project_b" / "build_comment_themes.py", "评论主题/场次聚合 data/comment_themes.json", False),
    (ROOT / "project_b" / "build_voices_page.py", "听众之声页 voices.html（聚合+匿名短引用）", False),
    (ROOT / "project_b" / "build_danmaku_words.py", "弹幕高频词清洗 data/danmaku_words.json", False),
    (ROOT / "project_b" / "build_danmaku_page.py", "弹幕页 danmaku.html（B站+抖音+小红书抽样）", False),
    (ROOT / "project_b" / "build_danmaku_timeline.py", "弹幕时间轴 data/danmaku_timeline.json（峰值秒）", False),
    (ROOT / "project_b" / "build_moments.py", "瞬间库 moments.html（金句/弹幕/路人梗）", False),
    (ROOT / "project_b" / "make_quote_cards.py", "金句竖屏卡 assets/share/quotes", False),
    (ROOT / "project_b" / "build_content_calendar.py", "每周内容日历 data/content_calendar.json", False),
    (ROOT / "project_b" / "build_ammo.py", "内容补给站 ammo.html（脚本/文案/事实卡）", False),
    (ROOT / "project_b" / "build_llms_pages.py", "llms.txt 内容层自动派生（页面标记）", False),
    (ROOT / "tavern" / "_build_songs_compact.py", "小酒馆歌曲索引", False),
    (ROOT / "project_b" / "build_music_index.py", "音乐数据周报", True, ["--core-readonly"]),
    (ROOT / "project_b" / "build_feed.py", "Atom Feed feed.xml", False),
    # 2026-09-13 瘦身 2.0：精简版 7 页（对外主入口）由单一生成器派生，禁止手写数字
    (ROOT / "project_b" / "build_golden_quotes.py", "金句档案 golden_quotes 图层（跨来源，带证据级别）", True),
    # 素材与引用内容链（2026-10-13 入链）：词条 → 卡片 → 自动卡 → 分享页 → 精简版页（引导条的卡片数从目录派生）
    (ROOT / "project_b" / "build_share_entries.py", "词条库 data/share/entries.json（8 条，数字全部派生）", True),
    (ROOT / "project_b" / "build_topic_cards.py", "专题卡库 data/share/cards + rendered（数字全部派生）", True),
    (ROOT / "project_b" / "build_auto_cards.py", "自动卡（每周发现／自燃信号；未达条件不出卡）", False),
    (ROOT / "project_b" / "build_share_page.py", "素材与引用 share.html + 竖屏分享卡页", True),
    (ROOT / "project_b" / "build_tour_scale_share.py", "巡演与歌单档案事实卡（只重建三项非声学输出）", True),
    # ── 洞察层链路（2026-10-14 接入；「数据更新 → 洞察页自动更新」闭环）──
    #   顺序即依赖：语言画像/措辞差表 → 结论文案 → 钩子池 → 图 → 洞察页；
    #   全部 non-fatal（False）：失败不阻断部署，只影响洞察页新鲜度。
    (ROOT / "project_b" / "build_language_profile.py", "语言画像 data/text_profile.json（句式/意象/分期/跨源）", False),
    (ROOT / "project_b" / "build_cross_wording.py", "跨源措辞差表 data/cross_source_wording.json", False),
    (ROOT / "project_b" / "build_conclusion_copy.py", "结论成品 data/share/conclusion_copy.json（结论＋四形态文案＋证据＋禁忌）", False),
    (ROOT / "project_b" / "build_hook_candidates.py", "钩子候选池 data/share/hook_candidates.json（复用 hook_miner 规则与打分）", False),
    (ROOT / "project_b" / "build_insight_charts.py", "洞察图 assets/insight/*（图＋sha256 指纹入 data/share/insight_charts.json）", False),
    (ROOT / "project_b" / "build_insight_page.py", "洞察页 insight.html（不进主导航、进底部索引与 sitemap）", False),
    (ROOT / "project_b" / "build_upcoming.py", "已官宣未发生场次 data/upcoming.json（主页宣传）", False),
    (ROOT / "project_b" / "build_compact.py", "精简版 7 页（index/works/live/vocal/history/research/community）", True),
    (ROOT / "project_b" / "build_why.py", "深度长文 why.html（换一把尺子看王晰）", False),
    (ROOT / "project_b" / "build_today.py", "今日新入库 today.html（B站/声学/转写）", False),
    (ROOT / "project_b" / "build_monthly_events.py", "月度事件脉络数据（data/monthly_events.json：月度指数+事件归因）", False),
    (ROOT / "project_b" / "build_monthly_page.py", "月度事件脉络页（dashboard/monthly.html）", False),
    (ROOT / "project_b" / "update_praise_library.py", "社媒灵感库自动追加（有新发现才写，幂等）", False),
    (ROOT / "project_b" / "inject_ability_blocks.py", "能力主线区块（稳/准/气/控，派生数字）", False),
    (ROOT / "project_b" / "apply_song_exclusions.py", "按排除清单剔除歌曲（生成后过滤）", False),
    # ── 注入复跑守卫（2026-09-21）：compact 会重建 7 个公开页，注入块必须在其后重跑 ──
    (ROOT / "project_b" / "inject_vocal_summary.py", "注入复跑：vocal.html 严格版跳转", False),
    (ROOT / "project_b" / "inject_index_facts.py", "注入复跑：首页事实块", False),
    (ROOT / "project_b" / "inject_essay_quotes.py", "注入复跑：歌迷赏析摘录（首页听众说+巡演页）", False),
    (ROOT / "project_b" / "inject_long_notes.py", "注入复跑：长声实测章（vocal.html）", False),
    (ROOT / "project_b" / "inject_top_verified.py", "注入复跑：人耳确认读数章", False),
    (ROOT / "project_b" / "build_pending_review.py", "待人耳确认清单（台账待核+长声闸门）", False),
    (ROOT / "project_b" / "audit_injections.py", "注入审计（结果指纹版：页面上能否看到注入产物，断链即返回 1）", False),
    (ROOT / "project_b" / "template_patches.py", "大屏模板补丁（母版→快照同步，漂移即红灯）", True),
    (ROOT / "project_b" / "audit_dashboard_regression.py", "大屏/展板回归审计（A/B/C结构、平台拆分、生成器保护、旧口径清理）", True),
    (ROOT / "project_b" / "audit_dashboard_summary.py", "P4-3 Dashboard 首屏摘要/异步门/模板一致性审计", True),
    (ROOT / "project_b" / "build_nav.py", "导航单一事实源（顶部导航+底部全站索引，幂等）", True),
    (ROOT / "project_b" / "inject_claim_constraints.py", "P4-2 按约束适用页面注入证据边界块（幂等、非全站铺免责）", True),
    (ROOT / "project_b" / "fix_meta_geo.py", "GEO：补短标题/主页描述（幂等，Bing WMT 建议项）", False),
    (ROOT / "project_b" / "inject_singles_block.py", "单曲补充实测区块（voice.html，幂等）", False),
    (ROOT / "project_b" / "geo_keywords.py", "GEO：关键页 title/描述对准真实高曝光词（王晰 音域 / 男低音王晰）", False),
    (ROOT / "project_b" / "fix_meta_lengths.py", "GEO：meta description 统一到 150+ 字（Bing 建议项）", False),
    (ROOT / "project_b" / "inject_feed_link.py", "全站 <head> 注入 Atom feed 发现链接（幂等）", False),
    (ROOT / "project_b" / "inject_analytics.py", "按 data/analytics.json 注入 GoatCounter（未配置则跳过）", False),
    (ROOT / "project_b" / "apply_site_url.py", "生成后单点收口：历史域名统一为 SITE_URL（换域改一处）", True),
    (ROOT / "project_b" / "audit_git_sync.py", "origin 同步巡检（落后即 push 并复查，仍不一致红灯）", True),
    (ROOT / "project_b" / "update_site_url_list.py", "网页列表 Excel 同步（新增/未入 sitemap）", False),
    (ROOT / "project_b" / "redact_local_paths.py", "公开文件本机路径净化（notifications/calibers/essay_quotes）", True),
    (ROOT / "project_b" / "build_fact_cards.py", "Fact Card 数据派生（3 个代表页，数字全部来自 JSON）", True),
    (ROOT / "project_b" / "inject_fact_cards.py", "Fact Card 注入 3 个代表页（幂等、语义表格）", True),
    (ROOT / "project_b" / "inject_a11y.py", "静态无障碍补丁（可滚动表格键盘焦点，幂等）", True),
    (ROOT / "project_b" / "audit_fact_cards.py", "Fact Card 回归审计（字段/渲染/来源）", True),
    (ROOT / "project_b" / "inject_breadcrumbs.py", "核心页 BreadcrumbList 结构化数据注入（幂等）", True),
    (ROOT / "project_b" / "acoustic_review_sanitize.py", "声学复核止损清洗（旧 B1/F5/聚合值暂停现行引用；复核完成前保留）", True),
    (ROOT / "project_b" / "quarantine_legacy_acoustic_pages.py", "旧声学详情页降为跳转页（统一导向 acoustic-v1.html，原文本地备份）", True),
    (ROOT / "project_b" / "build_nav.py", "导航归一化（隔离跳转页后重新注入统一导航）", True),
    (ROOT / "project_b" / "inject_claim_constraints.py", "P4-2 复跑：build_nav 会重写页面，必须在导航归一化后重新注入证据边界块", True),
    (ROOT / "project_b" / "phase3_cleanup.py", "第三阶段3A：自动重建后清回旧声学表/推论/llms摘要（幂等）", True),
    (ROOT / "project_b" / "quarantine_legacy_acoustic_pages.py", "P0 终检复跑：所有生成器之后再隔离旧声学页（防止 voice.html 回退）", True),
    (ROOT / "project_b" / "build_vnext.py", "VNext 新版资料馆：根入口 + 受保护 /vnext/ + sitemap/llms/robots（生产数据动态生成）", True),
    (ROOT / "project_b" / "update_sitemap_lastmod.py", "sitemap.xml 终态：剔除 noindex/跳转/非自指 canonical 后按真实 git/工作区回填 lastmod", True),
    (ROOT / "project_b" / "build_sitemap_text.py", "sitemap.txt 兼容入口：由终态 XML 派生、仅合格 canonical HTML", True),
    (ROOT / "project_b" / "audit_vnext_public.py", "VNext 公开产物扫描（机器路径/私有账号/未授权图片/内嵌/规范链接）", True),
    (ROOT / "project_b" / "finalize_vnext_sitemap.py", "终态 sitemap 与 VNext 清单一致性", True),
    (ROOT / "project_b" / "audit_nav.py", "导航与内链审计（孤儿页=0 把关）", False),
    (ROOT / "project_b" / "audit_jsonld.py", "结构化数据审计（JSON-LD 语法/必备类型/纪律用词）", False),
    (ROOT / "project_b" / "audit_bat.py", "批处理体检（GBK/BEL/双回车/goto 目标）", False),
    (ROOT / "project_b" / "audit_long_notes_verdicts.py", "长声表 × 否决台账反连接（防被否决读数留在长声榜）", False),
    (ROOT / "project_b" / "audit_consistency.py", "汇总 vs 明细一致性审计（防未复核值被当结论）", False),
    (ROOT / "project_b" / "audit_ops_coverage.py", "操作中心覆盖审计（人工功能有入口 + 反向检查可运行脚本无孤儿）", False),
    (ROOT / "project_b" / "audit_program_status.py", "节目/歌曲状态一致性（名称像节目但状态不是播客即报）", False),
    (ROOT / "project_b" / "audit_base_names.py", "基名一致性（基名≠名称去尾部括号；bug 即报告）", False),
    (ROOT / "project_b" / "audit_stage_exclusions.py", "排除项回归审计（防已排除素材/错误曲名被生成器回吞上线）", False),
    (ROOT / "project_b" / "propagation_watch.py", "传播监测·每日轻量巡逻（cookie 三态 + 窗口簇状判定 + 规则二；秒级，不改站点页面）",
     False, ["--light"]),
    (ROOT / "project_b" / "build_pipeline_views.py", "任务视图刷新（install_tasks.ps1 / 任务登记表 / skill 任务表）", False),
    (ROOT / "project_b" / "audit_pipeline.py", "任务一致性审计（登记表 vs 部署 vs 菜单 vs 计划任务，漂移告警）", False),
    (ROOT / "project_b" / "check_index_integrity.py", "指数数据源完整性守卫（防回退到缺陷版构建）", True),
    (ROOT / "project_b" / "audit_statistical_claims.py", "P4-1 统计主记录/历史版本/勘误/旧值残留审计", True),
    (ROOT / "project_b" / "audit_caliber.py", "口径审计（单一事实源一致性自检，末尾把关）", False),
    (ROOT / "project_b" / "audit_live.py", "线上核验（图片200+sha256对指纹+关键数字+黑名单；未推送/工作区脏自动 SKIP）",
     False, ["--skip-if-unpushed", "--skip-if-dirty"]),
]

COMMIT_MSG = "自动部署: 数据更新 ({ts})"

# IndexNow：部署后通知 Bing/Yandex 即时抓取（key 为公开验证文件，协议要求公开）
INDEXNOW_KEY_FILE = ROOT / "e3f1a2b4c5d6e7f8a9b0c1d2e3f4a5b6.txt"
# 2026-12-24：撤销静态 INDEXNOW_URLS/HUB_URLS 清单；目标一律由最终可索引自指 canonical HTML 动态派生。


def indexnow_targets() -> list[str]:
    """可提交目标 = 最终 sitemap 中可索引、自指 canonical 的 HTML canonical URL（不含旧跳转/noindex/XML/静态旧清单）。"""
    try:
        sys.path.insert(0, str(ROOT / "project_b"))
        import sitemap_policy
        xml = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
        return sitemap_policy.sitemap_eligible_html_urls(ROOT, xml)
    except Exception as e:
        print(f"[IndexNow] sitemap 读取失败，跳过推送目标: {str(e)[:60]}")
        return []


INDEXNOW_MARK = ROOT / "temp" / "indexnow_last_sha.txt"


def _git_raw(args: list[str], cwd=None):
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(cwd or ROOT),
                          capture_output=True)


def _git_text(args: list[str]) -> str:
    r = _git_raw(args)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[:200] or "git 失败")
    return r.stdout.decode("utf-8", "replace").strip()


def git_changed_files(last: str, head: str) -> list[str]:
    """已提交版本差异（-z 处理中文/特殊字符；非零退出必须抛出，不能当作空变更/全量回退）。"""
    r = _git_raw(["diff", "--name-only", "-z", f"{last}..{head}"])
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[:200] or f"git diff 退出码 {r.returncode}")
    return [x.decode("utf-8", "replace") for x in r.stdout.split(b"\0") if x]


def _read_indexnow_mark() -> str:
    try:
        return INDEXNOW_MARK.read_text(encoding="utf-8").strip() if INDEXNOW_MARK.exists() else ""
    except OSError:
        return ""


def _atomic_write_indexnow_mark(head: str) -> None:
    """仅成功 POST(200/202) 且发布版本验证成功后才调用：同目录临时文件 + fsync + os.replace。"""
    import tempfile
    INDEXNOW_MARK.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".indexnow_mark_", dir=str(INDEXNOW_MARK.parent))
    tmp_p = Path(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(head)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_p, INDEXNOW_MARK)
    finally:
        try:
            if tmp_p.exists():
                tmp_p.unlink()
        except OSError:
            pass


def _release_is_published(head: str) -> bool:
    """发布版本校验：origin/main == HEAD 且没有未提交 tracked 改动（防止通知/推进未上线版本）。"""
    try:
        pub = _git_text(["rev-parse", "origin/main"])
        if not head or pub != head:
            print(f"[IndexNow] 发布版本校验失败：origin/main={pub[:10]} ≠ HEAD={head[:10]}，不通知、不推进 marker")
            return False
        r = _git_raw(["status", "--porcelain", "-z", "--untracked-files=no"])
        if r.returncode != 0:
            print("[IndexNow] 发布版本校验失败：git status 非零，保留旧 marker")
            return False
        if r.stdout.strip(b"\0\r\n "):
            print("[IndexNow] 发布版本校验失败：工作区仍有未发布的 tracked 改动，不通知、不推进 marker")
            return False
        return True
    except Exception as e:
        print(f"[IndexNow] 发布版本校验失败：{str(e)[:120]}")
        return False


def _pending_indexnow_urls(head: str, last: str, changed_files=None):
    """返回 (urls, error)。不写 marker；所有失败保留旧 marker 供下次重试。"""
    sys.path.insert(0, str(ROOT / "project_b"))
    import sitemap_policy
    if changed_files is not None:
        files = list(changed_files)
    else:
        if not last:
            return [], "missing_marker"
        if not head:
            return [], "no_head"
        if last == head:
            return [], "no_new_commit"
        try:
            files = git_changed_files(last, head)
        except Exception as e:
            return [], f"diff_failed: {e}"
    try:
        allowed = sitemap_policy.sitemap_eligible_html_urls(
            ROOT, (ROOT / "sitemap.xml").read_text(encoding="utf-8", errors="ignore"))
    except Exception as e:
        return [], f"sitemap_failed: {e}"
    try:
        urls = sitemap_policy.indexnow_changed_urls(ROOT, files, allowed_urls=allowed)
    except Exception as e:
        return [], f"filter_failed: {e}"
    return sorted(set(urls)), None


def indexnow_changed_targets(changed_files=None, update_mark: bool = True) -> list[str]:
    """只读候选计算：本次变更 ∩ 最终合法 canonical sitemap；**绝不写 marker**（marker 仅由成功 POST 后推进）。

    update_mark 仅为旧调用签名兼容而保留，已忽略；所有失败返回空列表且不动旧 marker。
    """
    try:
        head = _git_text(["rev-parse", "HEAD"])
    except Exception as e:
        print(f"[IndexNow] 读取 HEAD 失败，保留旧 marker: {str(e)[:80]}")
        return []
    last = _read_indexnow_mark()
    urls, err = _pending_indexnow_urls(head, last, changed_files)
    if err:
        msg = {
            "missing_marker": "首次缺少成功基线 marker，明示不盲发/不写 marker",
            "no_head": "无有效 HEAD，不通知/不推进 marker",
            "no_new_commit": "HEAD 未推进，无可证明的实际变更，不提交固定枢纽",
        }.get(err, f"变更集/候选计算失败（保留旧 marker，禁止退回全量）: {err}")
        print("[IndexNow]", msg)
        return []
    return urls


def _indexnow_post(urls: list[str], key: str, key_location: str):
    import json as _json
    import urllib.request as _ur
    body = _json.dumps({"host": "wx409.github.io", "key": key, "keyLocation": key_location,
                        "urlList": urls}).encode("utf-8")
    req = _ur.Request("https://api.indexnow.org/indexnow", data=body,
                      headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with _ur.urlopen(req, timeout=30) as resp:
            status = getattr(resp, "status", None)
            ok = status in (200, 202)
            return ok, f"HTTP {status}"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:120]}"


def notify_indexnow(post_fn=None, published_fn=None) -> bool:
    """IndexNow 批量 POST：仅在发布版本已成功、URL 为实际变更合格 canonical 时提交；200/202 后才原子推进 marker。"""
    if os.environ.get("WX409_NO_NOTIFY") == "1":
        print("[NO-NOTIFY] 禁通知模式：跳过 IndexNow 通知。")
        return True
    if not INDEXNOW_KEY_FILE.exists():
        print("[IndexNow] key 文件缺失，跳过")
        return False
    key = INDEXNOW_KEY_FILE.read_text(encoding="utf-8").strip()
    key_location = f"https://wx409.github.io/{INDEXNOW_KEY_FILE.name}"
    try:
        head = _git_text(["rev-parse", "HEAD"])
    except Exception as e:
        print(f"[IndexNow] 读取 HEAD 失败，保留旧 marker: {str(e)[:80]}")
        return False
    last = _read_indexnow_mark()
    if not last:
        print("[IndexNow] 首次缺少成功基线 marker：拒绝盲发/全量提交，不写 marker；待确认基线策略后再启用")
        return False
    published = published_fn(head) if published_fn is not None else _release_is_published(head)
    if not published:
        print("[IndexNow] 发布版本尚未成功，不发送 POST，保留旧 marker")
        return False
    urls, err = _pending_indexnow_urls(head, last, None)
    if err:
        if err == "no_new_commit":
            print("[IndexNow] HEAD 未推进，无可证明的实际变更，跳过（marker 不变）")
            return True
        print(f"[IndexNow] 候选/差异失败，保留旧 marker（禁止退回全量）: {err}")
        return False
    if not urls:
        print("[IndexNow] 本次无可提交的实际变更合格 canonical URL，跳过（marker 不变）")
        return True
    post = post_fn or _indexnow_post
    ok, detail = post(urls, key, key_location)
    if not ok:
        print(f"[IndexNow] 批量提交 {len(urls)} 条失败（{detail}）；保留旧 marker，下次按差异重试，不回退全量")
        return False
    published2 = published_fn(head) if published_fn is not None else _release_is_published(head)
    if not published2:
        print("[IndexNow] POST 已接收但对应发布版本校验未通过；不推进 marker，下次重试")
        return False
    if _read_indexnow_mark() != last:
        print("[IndexNow] POST 已接收但 marker 在请求期间已被并发修改；不覆盖新 marker，保留待核对")
        return False
    try:
        _atomic_write_indexnow_mark(head)
    except Exception as e:
        print(f"[IndexNow] POST 已接收但 marker 原子写入失败，保留旧 marker 供下次重试: {str(e)[:120]}")
        return False
    print(f"[IndexNow] 批量提交 {len(urls)} 条 -> 已接收（{detail}），marker 已推进到 {head[:10]}")
    return True


def run(script, desc: str, critical: bool, extra: list[str] | None = None) -> bool:
    script = Path(script)
    print(f"\n{'=' * 60}\n▶ {desc}\n   {script}\n{'=' * 60}")
    r = timed([PY, "-X", "utf8", str(script), *(extra or [])], cwd=ROOT, capture_output=True, text=True,
                       env=dict(os.environ),
                       encoding="utf-8", errors="replace")
    # 输出可能含非 GBK 字符，写到日志
    log = ROOT / "temp" / "deploy_run.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a",encoding="utf-8") as stream:
        stream.write(f"=== {script.name} ===\nstdout:\n{r.stdout}\nstderr:\n{r.stderr}\n")
    if r.returncode != 0:
        print(f"[FAIL] {desc} 退出码 {r.returncode}，详见 {log}")
        if critical:
            return False
        print("[warn] 非关键步骤，继续…")
    else:
        print(f"[OK] {desc}")
    return True


def git(args: list[str]) -> bool:
    r = timed(["git"] + args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(f"[git] {' '.join(args)} 失败: {r.stderr.strip()[:300]}")
        return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="一键部署流水线")
    parser.add_argument("--commit", default=None, help="自定义 git commit 信息")
    parser.add_argument("--no-git", action="store_true", help="只跑生成，不提交")
    parser.add_argument("--no-push", action="store_true", help="禁推：跳过 audit_git_sync 自动 push，并向子进程设置 WX409_NO_PUSH=1")
    parser.add_argument("--no-notify", action="store_true", help="禁通知：不调用 IndexNow / 不执行 notify-only")
    parser.add_argument("--safe-build", action="store_true", help="隔离安全构建：等价 --no-git --no-push --no-notify，并跳过外部根路径/联网/写外部 Excel 的步骤")
    parser.add_argument("--notify-only", action="store_true",
                        help="只发送 IndexNow 通知（供 auto_update.py 发布后调用）")
    args = parser.parse_args()
    safe_build = args.safe_build
    no_push = safe_build or args.no_push or args.no_git
    no_notify = safe_build or args.no_notify or args.no_git
    no_git = safe_build or args.no_git
    if no_push:
        os.environ["WX409_NO_PUSH"] = "1"
    if no_notify:
        os.environ["WX409_NO_NOTIFY"] = "1"
    if safe_build:
        os.environ["WX409_SANDBOX_BUILD"] = "1"
    safe_skip_names = {
        "audit_git_sync.py", "generate_cities_json.py", "generate_voice_page.py", "verify_album_dates.py",
        "propagation_watch.py", "update_site_url_list.py", "audit_live.py",
        # Independent/overlapping or network-dependent generators must not run in safe-build:
        # build_cross_wording is Dot's independent task; danmaku timeline fetches Bilibili.
        "build_cross_wording.py", "build_danmaku_timeline.py",
    }

    if args.notify_only:
        if no_notify:
            print("[NO-NOTIFY] 禁通知模式：跳过 notify-only。")
            return
        print("--- IndexNow 通知（notify-only）---")
        ok = notify_indexnow()
        print("通知完成 ✅" if ok else "通知失败（不影响站点）")
        return

    print(f"王晰 GEO 站 · 一键部署流水线\n开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # 1. git 状态安全检查（敏感文件预警）
    r = timed(["git", "status", "--short"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    r.check_returncode()
    status = r.stdout
    if not no_git and os.environ.get("WX_CORE_PARENT") != str(os.getppid()):
        require_clean()
    sensitive = [ln for ln in status.splitlines()
                 if any(k in ln.lower() for k in ("radio_proxy", "radio_cookie", "secrets", ".env", ".mp3", ".flac"))]
    if sensitive:
        print("\n[!] 警告：检测到敏感文件在工作区！")
        for s in sensitive:
            print("    ", s)
        print("[!] 中止部署，请先处理。")
        sys.exit(1)

    # 2. 顺序执行生成脚本（第 4 项为可选附加参数）
    from cycle_boundary import fingerprint, unchanged
    baseline = fingerprint(ROOT)
    for step in STEPS:
        script, desc, critical = step[0], step[1], step[2]
        extra = list(step[3]) if len(step) > 3 and isinstance(step[3], (list, tuple)) else []
        sname = Path(script).name
        if sname in {"build_monthly_page.py", "build_pipeline_views.py"}:
            print("[OWNER] 独立生成，CORE 不写大屏页面或任务安装脚本:", sname)
            continue
        if sname in {"audit_git_sync.py","build_ammo.py","build_acoustic_report.py"}:
            print(f"\n[NO-PUSH] 跳过 {sname}（禁止自动 git push）")
            continue
        if safe_build and sname in safe_skip_names:
            print(f"\n[SAFE] 跳过 {sname}（隔离安全构建不运行外部根路径/联网/写外部 Excel 步骤）")
            continue
        if not run(script, desc, critical, extra):
            print("\n[X] 流水线中止于关键步骤")
            sys.exit(2)

    if not run(ROOT/"project_b"/"release_guard.py", "Strict final checks", True):
        sys.exit(2)
    unchanged(ROOT, baseline)
    # 3. git 提交
    if no_git:
        print("\n[--no-git/--safe-build] 跳过提交。")
        return
    msg = args.commit or COMMIT_MSG.format(ts=datetime.now().strftime("%m-%d %H:%M"))
    if not git(["diff","--cached","--quiet"]):
        sys.exit(3)
    from core_runtime import stage_args
    exact = stage_args()
    if not exact:
        return
    if not git(exact):
        sys.exit(3)
    if git(["diff","--cached","--quiet"]):
        print("No tracked changes")
        return
    r = timed(["git", "commit", "-m", msg], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode == 0:
        print(f"\n[OK] 已提交: {msg}")
    else:
        print("\n[i] 无新变更或提交失败（未修改则属正常）")
        print("    ", r.stderr.strip()[:200])
        sys.exit(3)

    # 4. IndexNow 通知（部署后即时抓取，需本机能联网；失败不阻塞）
    print("\n--- IndexNow 通知 ---")
    if no_notify:
        print("[NO-NOTIFY] 禁通知模式：跳过 IndexNow 通知。")
    else:
        notify_indexnow()

    # 5. 提醒手动 push（沙箱无法 ssh）
    print("\n" + "=" * 60)
    print("流水线完成 ✅")
    print("下一步（手动，沙箱限制 ssh）:")
    print("  cd D:\\wx409.github.io")
    print("  git push origin main")
    print("  python -X utf8 project_b\\audit_live.py --wait 180   # 推送后等 Pages 构建窗口再核验")
    print("=" * 60)


if __name__ == "__main__":
    from contextlib import nullcontext
    from publish_lock import publish_lock, PublishLockBusy
    nested = os.environ.get("WX_CORE_PARENT") == str(os.getppid())
    if nested:
        # auto_update already holds the shared publish lock for the whole CORE run.
        with single("deploy_all"):
            main()
    else:
        wait = float(os.environ.get("WX409_CORE_PUBLISH_LOCK_WAIT", "180"))
        try:
            with single("auto_update"), single("deploy_all"), publish_lock("core:deploy_all", wait=wait):
                main()
        except PublishLockBusy as e:
            raise SystemExit(f"Publish lock not acquired: {e}")
