#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only WIP semantic audit / classification for production dirty files.

Never writes to --prod. For each tracked dirty file: records baseline SHA, WIP SHA,
diff stats and a conservative semantic classification.  Legacy acoustic pages and
stories meta-only WIP are detected by rules; remaining known files use the explicit
source/recommendation mapping below (unknown files are marked 待核, never auto-cleaned).

Usage:
  python -X utf8 project_b/audit_wip_semantics.py --prod D:\wx409.github.io \
      --out-json report.json --out-md report.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402
from boundary_language import unqualified_capability_hits  # noqa: E402

# Known non-story, non-quarantine files: source / unique semantics / recommendation.
OTHER_META = {
    "academic.html": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_academic.py（文献索引数据日期未变，仅页面重建日期 12-23→12-24）",
        "unique": "仅页面重建日期 2026-12-23→2026-12-24；无正文/证据/数字变化",
        "decision": "可保留（纯时间戳）或定向还原以减少噪音；不算新证据",
    },
    "community.html": {
        "category": "old_acoustic_promo_duplicate",
        "source": "project_b/build_compact.py（share_promo / build_community 的素材与引用引导条，卡片名来自 data/share/cards/）",
        "unique": "新增两条重复的“素材与引用”引导条，含旧声学专题宣传（颤音指纹/低音下限/低音动态/0.27Hz 等）；无新增证据，且重复出现",
        "decision": "定向还原到基线（去除重复与旧声学宣传条）；不在本批全量重生成 build_compact（避免覆盖其他 WIP）",
    },
    "danmaku.html": {
        "category": "dynamic_public_audience_increment",
        "source": "project_b/build_danmaku_page.py（B站公开弹幕聚合数据采集快照）",
        "unique": "公开弹幕聚合增量：视频 20→52、弹幕总数 18,036→49,370、夸/笑/哭与高频词、逐视频统计同步更新；属公开观众材料，不是旧声学读数",
        "decision": "倾向保留/重生成（公开观众材料新增证据）；须先核 B站采集源与匿名聚合口径，不覆盖其他 WIP",
    },
    "data/notifications.json": {
        "category": "dynamic_collector_notifications",
        "source": "project_b/notify.py 写入；auto_update.py / trend_watch.py / dashboard daemon / 热点雷达等动态 collector",
        "unique": "滚动通知窗：updated_at 00:12→07:01，items 仍 2000 条、替换 13 条（新增热点雷达/大屏未更新运维告警等）；属运维/采集动态，不是新事实证据",
        "decision": "保留为动态 collector 状态或由采集任务自然管理；不当证据提交、不覆盖其他 WIP",
    },
    "data/trend_alerts.json": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/trend_watch.py",
        "unique": "generated_at 00:16→07:56，hits=[]（空命中）；仅时间戳",
        "decision": "可保留（动态 collector 时间戳）或定向还原；无实质新证据",
    },
    "dongyan.html": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_dongyan_page.py",
        "unique": "dateModified/页面生成日期 2026-12-23→2026-12-24；无正文/数字变化",
        "decision": "可保留（纯时间戳）或定向还原",
    },
    "entity_index.json": {
        "category": "dynamic_index_collector_refresh",
        "source": "project_b/build_entity_index.py（q 指数 dashboard_data/entity 数据派生）",
        "unique": "generated_at 12-23→12-24 17:03；1,166 首中 14 首 dashboard latest/mean30 更新（如一生中最爱 latest 442→430、亲密爱人 111→173）；无新增/删除歌曲，无新事实证据，属指数派生刷新",
        "decision": "按指数源数据核对后可保留为动态派生数据（标源/时间）；若要最小化 WIP 可定向还原；不得当作声学/新证据",
    },
    "feed.xml": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_feed.py",
        "unique": "Atom <updated> 2026-12-22T16:30:22Z→2026-12-24T09:30:42Z；仅更新时间戳",
        "decision": "可保留或定向还原（无内容变化）",
    },
    "live-materials.html": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_live_material_ledger.py",
        "unique": "台账更新时间 12-23 00:22→12-24 17:15；候选 8979 / 已处理 1135 等数字未变；仅时间戳",
        "decision": "可保留或定向还原（无实质变化）",
    },
    "share/share-selfignite_latest.html": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_auto_cards.py",
        "unique": "触发源时间 2026-12-23T00:00→2026-12-24T00:00；阈值/命中/数字未变；仅时间戳",
        "decision": "可保留或定向还原（无实质变化）",
    },
    "share/share-weekly_findings.html": {
        "category": "dynamic_time_window",
        "source": "project_b/build_auto_cards.py",
        "unique": "周统计窗 12-16~12-23→12-17~12-24，指数最新日期 12-22→12-23；总量 7 条与构成未变，仅时间窗滚动",
        "decision": "可保留为动态周窗快照或定向还原；无新增证据",
    },
    "story.html": {
        "category": "timestamp_only_auto_generated",
        "source": "project_b/build_story.py",
        "unique": "dateModified/生成时间 12-23 00:13→12-24 17:04；正文数字未变",
        "decision": "可保留或定向还原（纯时间戳）",
    },
    "tavern/songs_compact.json": {
        "category": "dynamic_derived_song_index",
        "source": "tavern/_build_songs_compact.py（从 dashboard_data.json 派生）",
        "unique": "generated_at 12-23 00:09→12-24 13:12；1,143 条中 31 首属性/发行日/指数字段改变（如游离 latest 0→135、无人岛上 attr→EP），无新增/删除",
        "decision": "保留为指数派生刷新（先核 dashboard_data.json 源与时间）；不当作声学新证据",
    },
    "today.html": {
        "category": "old_acoustic_dynamic_regeneration",
        "source": "project_b/build_today.py（每日旧声学日记）",
        "unique": "新生成 2026-12-24 旧声学日记：更换旧最低稳定音读数/曲目（《叶塞尼亚》D#2 77.6Hz、音符内稳定性 7.3 音分等），并丢失原 feed alternate/analytics/description 后缀；把旧测量写在每日正文，非新证据且与严格限用冲突",
        "decision": "定向还原到基线（不保留新生成旧读数）；生成器后续需停用旧声学读数或改为演出/公开材料（待核，不在本批改造）",
    },
    "tools/install_tasks.ps1": {
        "category": "timestamp_only_generated_metadata",
        "source": "project_b/build_pipeline_views.py（pipeline_registry.json 派生）",
        "unique": "生成时间注释 12-23 00:32→12-24 17:32；任务内容未变",
        "decision": "可保留（生成时间注释）或定向还原；无任务变更",
    },
    "voices.html": {
        "category": "dynamic_public_audience_increment",
        "source": "project_b/build_voices_page.py（data/voices.json，微博公开评论聚合）",
        "unique": "微博评论聚合增量：128,798→128,858 条、1,251→1,258 帖、近 7 天 172→230，年度/高频词/匿名短引用更新；属公开观众材料新增证据（须核私有库本地生成源与 ≤60 字匿名口径），不是旧声学",
        "decision": "倾向保留/重生成（公开观众材料增量）；须先核 data/voices.json 来源与匿名边界，不覆盖其他 WIP",
    },
    "works-registry.html": {
        "category": "dynamic_index_derived_increment",
        "source": "project_b/build_works_registry_page.py（per-mid 指数/版本派生）",
        "unique": "per-mid 指数覆盖 137→138；新增/上移《节气歌》《游离》卡片，峰值等数字更新（如节气歌 251、游离 103→147）；属指数派生更新，非声学证据",
        "decision": "保留/重生成（先核指数源数据）；不是旧读数/新声学证据",
    },
}

LEGACY_SOURCES = {
    "growth.html": "project_b/song_growth.py（直写 growth.html）← project_b/song_growth_watcher.py 守护/--once（启动_成长线自动更新.bat）/ deploy_all 直达",
    "insight.html": "project_b/build_insight_page.py（直写 insight.html）+ build_insight_charts.py ← project_b/dashboard_freshness.py rebuild_insight ← auto_update.py/--ensure + deploy_all + 操作中心",
    "stage.html": "project_b/build_stage_page.py（直写 stage.html）；旧 build_nav.apply_legacy_noindex 路径已修",
    "skill.html": "project_b/build_skill_page.py（直写 skill.html）；旧 build_nav.apply_legacy_noindex 路径已修",
    "acoustic-report.html": "project_b/build_acoustic_report.py（直写，已在 release 加隔离守卫）；旧 build_nav 路径已修",
    "topic-vibrato.html": "project_b/build_topic_page.py / build_topic_cards.py（直写）；旧 build_nav 路径已修",
    "versions.html": "project_b/build_versions_page.py（直写）；旧 build_nav 路径已修",
    "voice.html": "project_b/refresh_voice_chain.py / inject_ability_blocks / inject_singles（已在 release 加隔离守卫）",
    "vocal.html": "project_b/build_compact.py / inject_long_notes / inject_top_verified / inject_vocal_summary / build_legacy_notes（多条路径）",
}
OLD_ACOUSTIC_TERMS = re.compile(r"最低稳定音|最高稳定音|读数|现场读数|能对上读数|B1|F5|Hz|音分|颤音|HNR|跨度|声学")
OLD_META_TERMS = re.compile(r"读数|稳定音|最高音|最低音|声学|音高|测量|Hz|HNR|B1|F5|八度")


def sha(b: bytes | None):
    return hashlib.sha256(b).hexdigest() if b is not None else None


def git(repo: Path, *args):
    r = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True)
    return r.returncode, r.stdout, r.stderr


def diffstat(a: bytes | None, b: bytes | None):
    if a is None or b is None:
        return None
    al = a.decode("utf-8", "replace").splitlines()
    bl = b.decode("utf-8", "replace").splitlines()
    add = dele = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, al, bl).get_opcodes():
        if tag in ("replace", "delete"):
            dele += i2 - i1
        if tag in ("replace", "insert"):
            add += j2 - j1
    return {"added": add, "deleted": dele, "base_lines": len(al), "wip_lines": len(bl)}


def classify(rel: str, base_b: bytes | None, wip_b: bytes, base_sha: str | None, wip_sha: str, st: dict | None) -> dict:
    wip = wip_b.decode("utf-8", "replace")
    base = base_b.decode("utf-8", "replace") if base_b is not None else ""
    stub = legacy.STUB.format()
    if rel in legacy.PAGES:
        if wip == stub:
            return {"category": "legacy_acoustic_stub_clean", "source": LEGACY_SOURCES.get(rel, ""), "unique": "严格 quarantine STUB，无变化", "decision": "无需处理"}
        wl, sl = wip.splitlines(), stub.splitlines()
        only_robots = (len(wl) == len(sl) and any('content="index, follow"' in x for x in wl) and all(
            a == b or (a.strip().startswith('<meta name="robots"') and b.strip().startswith('<meta name="robots"')
                       and 'content="index, follow"' in a and 'content="noindex,follow"' in b)
            for a, b in zip(wl, sl)))
        src = LEGACY_SOURCES.get(rel, "见 project_b 生成/注入链")
        if only_robots:
            return {"category": "legacy_robots_reindex_only", "source": src + "；robots 覆盖旧路径（build_nav.apply_legacy_noindex，已在 de0236206 修复）", "unique": "仅 robots 由 noindex,follow 被改为 index, follow；无新正文/证据；旧声学页不得重新收录", "decision": "定向还原严格 quarantine STUB（noindex + refresh）；候选修生成/注入路径防再犯"}
        hits = sorted(set(OLD_ACOUSTIC_TERMS.findall(wip)))
        return {"category": "legacy_regenerated_old_content", "source": src, "unique": "已隔离旧声学页被重新生成为旧读数/旧指标长页（命中词：" + "、".join(hits[:8]) + "）；robots=index；非新证据，与 v1.0 严格限用冲突", "decision": "定向还原严格 quarantine STUB + 生成源隔离守卫；不保留旧声学页内容，不删除原始数据"}
    if rel.startswith("stories/story-") and rel.endswith(".html"):
        dm = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', wip, re.I)
        meta = dm.group(1) if dm else ""
        # Check whether only one added meta description line differs (whitespace-tolerant)
        only_meta = False
        if base_b is not None and dm:
            wl = [x for x in wip.splitlines() if '<meta name="description"' not in x]
            bl = [x for x in base.splitlines() if '<meta name="description"' not in x]
            only_meta = wl == bl
        if only_meta and OLD_META_TERMS.search(meta):
            return {"category": "stories_old_reading_meta_only", "source": "project_b/fill_meta_h1.py（缺失 description 时从 h1+正文首段抽取，抽到 build_show_story.py 正文旧读数句）", "unique": "仅新增旧读数相关 meta description：" + meta[:160], "decision": "由修复后的生成器重生成安全 meta（可核演出/歌单/公开观众材料）；不保留旧读数 meta"}
        if only_meta and not OLD_META_TERMS.search(meta):
            return {"category": "stories_safe_meta_only", "source": "project_b/fill_meta_h1.py / story_meta.py", "unique": "仅新增安全 meta：" + meta[:160], "decision": "保留/按安全生成器重生成"}
        return {"category": "stories_other_change", "source": "project_b/build_show_story.py / fill_meta_h1.py", "unique": "故事页存在非仅 meta 的改动，需人工复核", "decision": "待核：保留原件，定向比对后再决定"}
    meta = OTHER_META.get(rel)
    if meta:
        return {"category": meta["category"], "source": meta["source"], "unique": meta["unique"], "decision": meta["decision"]}
    return {"category": "unclassified_pending", "source": "待核（未登记映射）", "unique": "未自动分类；需人工只读复核", "decision": "待核：不清理、不覆盖、不提交"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--prod", default=r"D:\wx409.github.io")
    ap.add_argument("--out-json", default="")
    ap.add_argument("--out-md", default="")
    a = ap.parse_args(argv)
    prod = Path(a.prod)
    rc, out, err = git(prod, "rev-parse", "HEAD")
    if rc != 0:
        print(err.decode("utf-8", "replace")); return 1
    head = out.decode().strip()
    _, st_out, _ = git(prod, "status", "--porcelain=v1")
    entries = []
    for line in st_out.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        xy, rel = line[:2], line[3:].strip()
        if xy.startswith("??"):
            entries.append({"status": xy, "path": rel, "untracked": True})
            continue
        entries.append({"status": xy, "path": rel, "untracked": False})
    files = []
    for e in entries:
        rel = e["path"]
        if e.get("untracked"):
            files.append({**e, "classification": "untracked_file"}); continue
        wip_p = prod / rel
        wip_b = wip_p.read_bytes() if wip_p.exists() else b""
        rc_b, base_b, _ = git(prod, "show", f"{head}:{rel}")
        base_b = base_b if rc_b == 0 else None
        bsha, wsha = sha(base_b), sha(wip_b)
        st = diffstat(base_b, wip_b)
        info = classify(rel, base_b, wip_b, bsha, wsha, st)
        files.append({"path": rel, "status": e["status"], "base_sha256": bsha, "wip_sha256": wsha,
                      "base_bytes": len(base_b) if base_b is not None else None, "wip_bytes": len(wip_b),
                      "diffstat": st, **info})
    from collections import Counter
    for f in files:
        f["classification"] = f.get("classification") or f.get("category") or "unknown"
    counts = Counter(f["classification"] for f in files)
    nonstory = [f for f in files if not f["path"].startswith("stories/")]
    story = [f for f in files if f["path"].startswith("stories/")]
    # Boundary language self-check (explicit required negative / legit negation).
    forbidden = ["最高稳定音 F5", "最低稳定音 B1"]
    bad_rank = "不主张排名。已确认最高稳定音 F5"
    legit_neg = "不列为已确认最高音或最高稳定音；未确认最高稳定音 F5"
    boundary = {
        "bad_rank_must_fail": unqualified_capability_hits(bad_rank, forbidden),
        "legit_negation_must_pass": unqualified_capability_hits(legit_neg, forbidden),
        "ok": bool(unqualified_capability_hits(bad_rank, forbidden)) and not unqualified_capability_hits(legit_neg, forbidden),
    }
    report = {"generated_at": _dt.datetime.now().isoformat(timespec="seconds"), "prod": str(prod), "base_head": head,
              "captured_dirty_count": len([f for f in files if "untracked" not in f]),
              "counts": dict(sorted(counts.items())), "boundary_language": boundary,
              "files": files}
    if a.out_json:
        Path(a.out_json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# 生产 WIP 只读语义审计（自动生成）", "",
             f"- 生成时间：{report['generated_at']}",
             f"- 只读生产 HEAD：`{head}`",
             f"- tracked dirty：**{report['captured_dirty_count']}**；分类统计：`{json.dumps(report['counts'], ensure_ascii=False)}`",
             f"- 边界语言负例自检：`不主张排名。已确认最高稳定音 F5` 命中 {len(boundary['bad_rank_must_fail'])} 项（必须失败）；合法否定命中 {len(boundary['legit_negation_must_pass'])} 项；ok={boundary['ok']}",
             "", "## 非 stories 逐项分类（路径 / 源 / 原 SHA / 基线 SHA / 独有语义 / 建议）", "",
             "| 文件 | 原 WIP SHA256 | 基线 SHA256 | 分类 | 源头 | 独有语义 | 建议 |", "|---|---|---|---|---|---|---|"]
    for f in nonstory:
        lines.append("| `{}` | `{}` | `{}` | {} | {} | {} | {} |".format(
            f["path"], (f.get("wip_sha256") or ""), (f.get("base_sha256") or ""),
            f.get("category", ""), str(f.get("source", "")).replace("|", "/"),
            str(f.get("unique", "")).replace("|", "/").replace("\n", " "),
            str(f.get("decision", "")).replace("|", "/")))
    lines += ["", f"## stories（{len(story)} 项，逐文件哈希/分类见 JSON；共同模式）", "",
              "- 源头：`project_b/fill_meta_h1.py` 对缺失 description 的页面用 h1+正文首段拼接；故事页正文含 `build_show_story.py` 的旧读数句（“现场层里能对上读数的素材 N 条”），因此仅新增旧读数 meta；无正文改动。",
              "- 建议：由修复后生成器（`story_meta.py` + `fill_meta_h1.py` + `build_show_story.py`）重生成安全 description（可核演出/歌单/观众文本反馈/公开视频/官方媒体记录）；不保留旧读数 meta。", ""]
    md = "\n".join(lines) + "\n"
    if a.out_md:
        Path(a.out_md).write_text(md, encoding="utf-8")
    print(f"WIP audit: dirty={report['captured_dirty_count']} counts={report['counts']} boundary_ok={boundary['ok']}")
    return 0 if boundary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
