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

    strict = load("acoustic_usable_v1.json")
    facts = [
        fact("VOCAL-LOWEST-001", "Q01", '王晰的最低稳定音是多少？出自哪首录音室作品？', '未确认最低稳定音，《静止了的夜晚》旧结论已撤回。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-METHOD-001", "Q02", '王晰的录音室音域数据是如何测量的？', '人声分离及逐帧基频估算仅作筛查，旧 YIN 汇总已停用。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-REPERTOIRE-001", "Q03", '王晰录音室专辑声学实测覆盖了多少首曲目？', '旧样本规模不能用作已确认稳定音或音域统计。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-RANGE-001", "Q04", '王晰录音室曲目的音域跨度中位数是多少？', '未发布可引用的音域跨度中位数。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-VIBRATO-001", "Q05", '王晰录音室曲目的颤音速率和幅度中位数是多少？', '旧颤音聚合读数已停止引用。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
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
        fact("SONG-MDTYY-001", "Q09", '《多听有益》的录音室稳定音与现场稳定音分别是多少？', '《多听有益》的录音室短时触达候选不能外推到现场。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("SONG-SUN-001", "Q10", '《向着太阳》的最低稳定音是多少？', '未确认《向着太阳》的最低稳定音。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-B1-001", "Q11", '旧版录音室B1曲目清单现在还能引用吗？《多听有益》的低音读数应如何表述？', strict["allowed_claims"][0]["safe_text"],
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("VOCAL-HIGHEST-001", "Q12", '《带着一颗好心去流浪》的高音现在应如何表述？', strict["allowed_claims"][1]["safe_text"],
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
        fact("SONG-NIGHT-001", "Q13", "《静止了的夜晚》演唱场次",
             night_txt or "—",
             "songs_shows_index 中该曲对应的全部已登记场次",
             [page("songs-shows.html"), data("songs_shows_index.json", "songs[title=静止了的夜晚].shows")],
             "站内结构化索引", "仅覆盖已登记歌单；同一歌曲可对应不同场次，不能凭同名合并事件。"),
        fact("ERRATA-20270227-001", "Q14", "2027-02-27 活动勘误",
             f"{activity_2027.get('city','上海')}《{activity_2027.get('title','有故事的歌音乐会')}》（拼盘演唱会，非个人巡演；上海回响之地长宁馆，19:00 CST）；北京《长城长》2 月 27 日误登记已删除",
             "活动表/时间轴/event_lifecycle勘误；未来拼盘演唱会，非个人巡演；2 月 26、28 日北京场暂保留待确认；不宣称票况或猜测歌单",
             [page("live.html"), data("activity_master.json", "rows[date=2027-02-27]"),
              {"type": "external", "url": "https://www.sina.cn/news/detail/5374583734801013.html", "note": "官宣转载：上海回响之地长宁馆 19:00 CST；王晰与于毅、叶麒圣、郑棋元同台；青春繁花Musical主办、青喜LIVE承办；未来拼盘，非个人巡演。"}],
             "站内活动档案（用户勘误）+ 第二批 CAREER-005 官宣来源", "不要从旧快照恢复北京 2 月 27 日条目；票况待核，不推测歌单；其他日期以最新活动表为准。"),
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
        fact("VOCAL-READING-001", "Q17", '王晰音域数据中的稳定音、触达音、低音带读数有什么区别？', '候选读数不能作为稳定音、音域极值或歌唱能力结论。',
             strict["positioning"], [page("acoustic-v1.html"), data("acoustic_usable_v1.json","positioning")],
             "严格限用版 v1.0", "只引用候选事件，不作能力结论。", strict["review_date"]),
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
