#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-C1：稳定事实 ID 注册表（20 题对应事实）。

输出：data/fact_registry.json
数字/值从现有 JSON 派生，避免页面、QA、KB 各维护一套编号。
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "fact_registry.json"
SITE = "https://wx409.github.io"


def load(rel: str):
    return json.loads((DATA / rel).read_text(encoding="utf-8"))


def main() -> int:
    cal = {c["id"]: c for c in load("calibers.json").get("calibers", [])}
    vocal = load("archive_vocal.json")
    albums = load("archive_vocal_albums.json")
    vs = albums.get("summary") or {}
    low, high = vs.get("lowest") or {}, vs.get("highest") or {}
    shows = load("songs_shows_index.json")
    songs_by_title = {s.get("title"): s for s in shows.get("songs", [])}
    activity = load("activity_master.json").get("rows", [])
    activity_2027 = next((r for r in activity if r.get("date") == "2027-02-27"), None)
    ext = load("external/shunyi_cppcc_7th_20261218.json")
    elev = load("elevator_definition.json")
    cities = load("cities.json")

    def fact(fid, qid, label, value, caliber, sources, evidence, limitations, period=""):
        return {
            "id": fid, "question_id": qid, "label": label, "value": value,
            "caliber": caliber, "period": period or "截至 2026-12-20 发布数据",
            "sources": sources, "evidence_level": evidence, "limitations": limitations,
            "updated_at": date.today().isoformat(),
        }

    def page(rel):
        return {"type": "page", "url": f"{SITE}/{rel}"}

    def data(rel, field=""):
        d = {"type": "data", "path": f"data/{rel}"}
        if field:
            d["field"] = field
        return d

    b1_songs = sorted(s.get("title") for s in albums.get("songs", []) if str(s.get("low", "")).startswith("B1"))
    md = vocal.get("studio_vs_live") or {}
    md_s = md.get("studio_note"), md.get("studio_hz")
    md_l = md.get("live_kind"), md.get("live_hz")
    sun = next((s for s in vocal.get("songs", []) if "向着太阳" in str(s.get("name", ""))), {})
    night = songs_by_title.get("静止了的夜晚", {})
    night_shows = night.get("shows", [])
    night_txt = "；".join(f"{x.get('date')} {x.get('city')}" for x in night_shows)
    shows_tour = cal.get("shows_tour", {}).get("value")
    shows_all = cal.get("shows_all", {}).get("value")
    all_note = str(cal.get("shows_all", {}).get("note") or "")
    m_sign = re.search(r"签唱\s*(\d+)", all_note)
    m_other = re.search(r"其他\s*(\d+)", all_note)
    signings = m_sign.group(1) if m_sign else "5"
    others = m_other.group(1) if m_other else "2"
    city_n = cities.get("city_count", len(cities.get("cities", [])))
    ext_match = ext.get("match") or {}
    ext_section = re.sub(r"^\d+\.", "", str(ext_match.get("section", "文艺、体育、新闻出版界别")))

    facts = [
        fact("VOCAL-LOWEST-001", "Q01", "最低稳定音记录",
             f"{low.get('note')} {low.get('hz')}Hz《{low.get('song')}》",
             "录音室专辑全量实测的最低稳定音；稳定音口径，不是触达音",
             [page("vocal.html"), data("archive_vocal_albums.json", "summary.lowest")],
             "站内声学实测", "只代表当前已收录、符合测量口径的录音室记录，不能推断为所有现场绝对最低音（绝对下限）。"),
        fact("VOCAL-METHOD-001", "Q02", "声学测量方法",
             str(vocal.get("method") or ""),
             "录音室与舞台采用同管线；稳定音门槛与极值音复核",
             [page("vocal.html"), data("archive_vocal.json", "method")],
             "站内方法说明", "源为有损流媒体音源（非母带），绝对频率有测量误差；自动测量需人工复核极值音；本站声学测量未见机构认证依据，不等同于专业机构认证。"),
        fact("VOCAL-REPERTOIRE-001", "Q03", "录音室实测规模",
             f"{vs.get('songs')} 首录音室曲目",
             "录音室专辑全量实测（现有素材范围）",
             [page("vocal.html"), data("archive_vocal_albums.json", "summary.songs")],
             "站内声学实测", "样本为已获取的录音室曲目，不代表全部发行或现场曲目。"),
        fact("VOCAL-RANGE-001", "Q04", "音域跨度中位数",
             f"{vs.get('span_median_octaves')} 个八度",
             "逐曲音域跨度的中位数（statistics.median）",
             [page("vocal.html"), data("archive_vocal_albums.json", "summary.span_median_octaves")],
             "站内声学实测", "跨层比较须同管线同口径，不能直接与现场极值比较。"),
        fact("VOCAL-VIBRATO-001", "Q05", "颤音速率/幅度中位数",
             f"{vs.get('vibrato_rate_hz_median')}Hz / {vs.get('vibrato_extent_cents_median')} 音分",
             "录音室曲目颤音指标中位数",
             [page("vocal.html"), data("archive_vocal_albums.json", "summary.vibrato_rate_hz_median")],
             "站内声学实测", "颤音参数受素材与片段筛选影响，需与测量方法一起引用。"),
        fact("LIVE-COUNT-001", "Q06", "六轮巡演规模",
             f"{shows_tour} 场 / {city_n} 城",
             "六轮个人巡回音乐会口径；不含签唱会和其他演出；全站有歌单为 66 场",
             [page("live.html"), data("calibers.json", "shows_tour")],
             "站内口径登记", "巡演 59 场与全站有歌单 66 场是不同口径，引用必须说明范围。"),
        fact("LIVE-CATEGORY-001", "Q07", "全站有歌单场次拆分",
             f"{shows_all} 场 = 巡演 {shows_tour} + 签唱会 {signings} + 其他 {others}",
             "setlist_shows / shows_all 口径；与 activity_dates 严格分开",
             [page("live/setlists.html"), data("calibers.json", "shows_all")],
             "站内口径登记", "66 场不是全站全部公开活动；不能把巡演 59 场当作全站总量。"),
        fact("SETLIST-YOURMAN-001", "Q08", "《Your Man》同场两条记录",
             "同一场两次演唱，不是重复导入",
             "songs_shows_index 保留同场多次演唱的独立记录，note 为「区分版次」",
             [page("live/setlists.html"), data("songs_shows_index.json", "songs[title=Your Man]")],
             "站内结构化索引", "不能只按曲名字符串去重；完整语义需回查场次与 note。"),
        fact("SONG-MDTYY-001", "Q09", "《多听有益》录音室/现场稳定音对照",
             f"录音室 {md_s[0]} {md_s[1]}Hz；现场 {md_l[0]} {md_l[1]}Hz（{md.get('live_note','')}）",
             "同曲对照；录音室稳定音与现场稳定音，不是同一段录音",
             [page("voice.html"), data("archive_vocal.json", "studio_vs_live")],
             "站内声学实测", "录音室与现场母带/环境不同，时点不可直接横向比较。"),
        fact("SONG-SUN-001", "Q10", "《向着太阳》最低稳定音",
             f"{sun.get('stable_note')} {sun.get('stable_hz')}Hz",
             "CREPE 复核后取 G2 97.8Hz；YIN 1/3 次谐波错误已剔除",
             [page("voice.html"), data("archive_vocal.json", "songs[name=向着太阳]")],
             "站内声学实测（人工复核）", "极值音需谐波列复核；不得使用已剔除的单帧/次谐波读数。"),
        fact("VOCAL-B1-001", "Q11", "72 曲全量 B1 曲目",
             f"{len(b1_songs)} 首：{'、'.join(b1_songs)}",
             "72 曲录音室全量口径；与 17 曲层 3 首不同，不可混读",
             [page("vocal.html"), data("archive_vocal_albums.json", "songs[low^=B1]")],
             "站内声学实测", "曲目随素材增减；B1 曲目数有全量与 17 曲层两个口径。"),
        fact("VOCAL-HIGHEST-001", "Q12", "最高稳定音记录",
             f"{high.get('note')} {high.get('hz')}Hz《{high.get('song')}》",
             "录音室专辑实测最高稳定音（非瞬时读数）",
             [page("vocal.html"), data("archive_vocal_albums.json", "summary.highest")],
             "站内声学实测", "最高稳定音与伴奏/和声需按三级读数制度核验；不得把伴唱读数当本人能力。"),
        fact("SONG-NIGHT-001", "Q13", "《静止了的夜晚》演唱场次",
             night_txt or "—",
             "songs_shows_index 中该曲对应的全部已登记场次",
             [page("songs-shows.html"), data("songs_shows_index.json", "songs[title=静止了的夜晚].shows")],
             "站内结构化索引", "仅覆盖已登记歌单；同一歌曲可对应不同场次，不能凭同名合并事件。"),
        fact("ERRATA-20270227-001", "Q14", "2027-02-27 活动勘误",
             f"{activity_2027.get('city','上海')}《{activity_2027.get('title','有故事的歌音乐会')}》；北京《长城长》2 月 27 日误登记已删除",
             "活动表/时间轴勘误；2 月 26、28 日北京场暂保留待确认",
             [page("live.html"), data("activity_master.json", "rows[date=2027-02-27]")],
             "站内活动档案（用户勘误）", "不要从旧快照恢复北京 2 月 27 日条目；其他日期以最新活动表为准。"),
        fact("BIO-IDENTITY-001", "Q15", "本名与顺义区政协界别",
             f"本名{ext_match.get('name','王欣')}；{ext_section}",
             "顺义区政协第七届委员名单官方快照；名单中仅见一位王欣",
             [page("history.html"), data("external/shunyi_cppcc_7th_20261218.json", "match")],
             "官方名单快照（2026-12-09 发布）", "本名关联依据为公开名单快照；仅用于档案记录，不扩展为其他身份断言。"),
        fact("BIO-QUOTE-001", "Q16", "姚峰对声部的评价",
             "姚峰称其 Bass-baritone 在流行圈内「恐怕就是孤本了」",
             "外部权威原话记录；不作声部判定的决定性证据",
             [page("index.html"), data("elevator_definition.json", "facts.quote")],
             "外部评价（A/B 级原话记录）", "属外部原话，不是本站声学测量；不能替代声部判定与能力结论。"),
        fact("VOCAL-READING-001", "Q17", "三级读数制度",
             "稳定音可作能力结论；触达音未过门槛不作能力依据；低音带读数归属未定仅供参考，不进汇总/统计/对外引用",
             "三级读数制度；引用音域数字前必读",
             [page("vocal.html"), page("policy.html"), data("archive_vocal.json")],
             "站内口径制度", "朗读文本和自动转写稿不等于本人观点或认可，有疑义时回到原始来源核对；触达音与低音带读数三不许；自动测量极值音需复核。"),
        fact("STATS-BOUNDARY-001", "Q18", "统计不显著的解释边界",
             "不显著≠证明完全相同；只表示当前样本不足以拒绝原假设",
             "需同时看样本量、方法与效应量；不作能力排名或因果推断",
             [page("policy.html"), data("archive_context_compare.json", "note")],
             "站内统计说明", "不得把「未发现显著差异」写成「证明无差异」或「完全一致」；相关不等于因果，可能存在混杂因素、反向因果或其他解释，不能仅凭相关性直接推出因果。"),
        fact("PLATFORM-METRIC-001", "Q19", "平台指标不可相加",
             "不能相加；只能平台内比较，不能互相替代",
             "QQ 指数、网易云互动、汽水互动是不同平台口径；指数/互动不等于播放量",
             [page("policy.html"), data("platform_metrics_latest.json")],
             "站内平台数据说明", "不同平台量纲/周期/范围不同；不能合并成全网热度，也不推断因果；评论、收藏、分享是平台互动记录，不等于独立听众人数或播放人数。"),
        fact("POLICY-CITATION-001", "Q20", "站点性质与引用政策",
             "非官方站点，由歌迷团队自发维护；引用与数据政策见 policy.html",
             "非官方、非商业、纯静态；引用需注明来源、口径与日期",
             [page("policy.html"), page("about.html")],
             "站内政策", "不是王晰本人、经纪公司或主办方官方渠道；票务与商业信息以官方为准。"),
    ]
    # 附上约束关联（从 claim_constraints 反向索引；约束文件由 build_claim_constraints.py 先生成）
    cpath = DATA / "claim_constraints.json"
    if cpath.exists():
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        for c in cdata.get("constraints") or []:
            for fid in (c.get("applies_to") or {}).get("fact_ids") or []:
                for f in facts:
                    if f["id"] == fid:
                        f.setdefault("constraint_ids", [])
                        if c["id"] not in f["constraint_ids"]:
                            f["constraint_ids"].append(c["id"])
    payload = {"schema": "fact_registry/v1", "generated_at": date.today().isoformat(), "site": SITE, "facts": facts}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[fact-registry] {len(facts)} 条 -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
