# -*- coding: utf-8 -*-
"""audit_cross_chain.py —— A/B/C 三链差异审计（只读）

四类差异：
  coverage    覆盖范围不同（A 近期/官宣窗口 vs B 百科+微博全量）——可接受
  granularity 粒度不同（A mid / B 名字 / C 名字）——可接受，但页面必须标来源
  bug         该出现没出现 / 该相等不相等——需要修
  pending     规则未定 / 待人工判——需要人看

输出：data/graph/cross_chain_audit.json / .md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
from operational_raw import raw_path
A = raw_path("dashboard", ROOT)
ACT_XLSX = Path(r"E:\wx\index_records\王晰演出活动.xlsx")
import os
LONG_XLSX = Path(os.environ.get("WX409_TOUR_XLSX", str(Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"))))
TRACK = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")


def jload(p, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    a = jload(A, {}) or {}
    b_meta = jload(DATA / "songs_meta.json", {}) or {}
    b_act = jload(DATA / "activity_master.json", {}) or {}
    b_set = jload(DATA / "setlists.json", {}) or {}
    b_ss = jload(DATA / "songs_shows_index.json", {}) or {}
    b_reg = jload(DATA / "graph" / "song_registry.json", {}) or {}
    b_base = jload(DATA / "graph" / "base_name_audit.json", {}) or {}
    b_single = jload(DATA / "graph" / "single_char_regression.json", {}) or {}
    b_prog = jload(DATA / "graph" / "program_status_audit.json", {}) or {}
    c_kb = jload(DATA / "kb" / "manifest.json", {}) or {}

    # ---- A 侧（直接从 Excel 读数，避免只用 dashboard 输出） ----
    act = pd.read_excel(ACT_XLSX, sheet_name=0)
    act_dates = set(str(x)[:10] for x in act["时间"].dropna())
    long = pd.read_excel(LONG_XLSX, sheet_name="合并长表")
    long = long[long["曲目"].notna()].copy()
    long["日期"] = pd.to_datetime(long["日期"]).dt.strftime("%Y-%m-%d")
    long_shows = long.groupby(["日期", "场次"]).ngroups

    # ---- 统计 ----
    a_detail = len(a.get("detail_songs") or [])
    a_index = len(a.get("song_index") or [])
    a_uids = len({x.get("uid") for x in (a.get("song_index") or []) if x.get("uid")})
    a_perf = len(a.get("performance_events") or [])
    b_names = len(b_meta.get("songs") or {})
    b_act_n = int(b_act.get("n_events") or 0)
    b_act_dates = len({r.get("date") for r in (b_act.get("rows") or []) if r.get("date")})
    b_set_n = int(b_set.get("show_count") or 0)
    b_set_rows = sum(len(v.get("songs") or []) for v in (b_set.get("setlists") or {}).values())
    b_ss_n = int(b_ss.get("show_count") or 0)
    b_ss_rows = int(b_ss.get("row_count") or 0)
    c_songs = int((c_kb.get("entities_by_type") or {}).get("song") or 0)

    summary = {
        "A": {"detail_songs": a_detail, "song_index": a_index, "unique_uids": a_uids,
              "performance_events": a_perf, "activity_rows": int(len(act)),
              "activity_dates": len(act_dates), "long_rows": int(len(long)),
              "long_shows": int(long_shows)},
        "B": {"songs_meta": b_names, "activity_events": b_act_n, "activity_dates": b_act_dates,
              "setlist_shows": b_set_n, "setlist_rows": b_set_rows,
              "songs_shows_shows": b_ss_n, "songs_shows_rows": b_ss_rows,
              "songs_shows_work_id_single": b_ss.get("work_id_single"),
              "songs_shows_work_id_multi": b_ss.get("work_id_multi"),
              "songs_shows_work_id_medley": b_ss.get("work_id_medley"),
              "songs_shows_work_id_unresolved": b_ss.get("work_id_unresolved"),
              "tour_work_single": (b_reg.get("summary") or {}).get("tour_work_single"),
              "tour_work_multi": (b_reg.get("summary") or {}).get("tour_work_multi"),
              "tour_work_medley": (b_reg.get("summary") or {}).get("tour_work_medley"),
              "tour_work_unresolved": (b_reg.get("summary") or {}).get("tour_work_unresolved"),
              "archive_not_in_tour": (b_reg.get("summary") or {}).get("archive_not_in_tour"),
              "songs_meta_peak": (b_meta.get("peak_audit_summary") or {}).get("counts")},
        "C": {"kb_songs": c_songs, "kb_facts": c_kb.get("facts"), "kb_relations": c_kb.get("relations")},
    }

    tours = b_reg["tour_songs"]
    missing = sum(t["mapping_status"]=="unresolved" for t in tours)
    unlinked = {v["name"] for v in b_meta["songs"].values() if not v.get("mid")}
    archive = {v["name"] for v in jload(DATA / "song_archive.json", {})["songs"]}
    if not tours or not archive or {t["title"] for t in tours}!={t["title"] for t in b_ss["songs"]} or missing!=b_reg["summary"]["tour_unresolved"]:
        raise ValueError("stale registry or missing archive")
    coverage = [
        {"key": "activity_rows", "A": len(act), "B": b_act_n,
         "why": "A 只读王晰演出活动.xlsx；B 合并百科版 + 微博核对版"},
        {"key": "activity_dates", "A": len(act_dates), "B": b_act_dates,
         "why": "同上；B 日期池更大"},
        {"key": "setlist_rows", "A": len(long), "B": b_set_rows,
         "why": "B = 长表 + extra_setlists（2019-04-14 等）"},
        {"key": "setlist_shows", "A": long_shows, "B": b_set_n,
         "why": f"B 合并口径 {b_set_n}；A 长表 {long_shows}（不含 extra）"},
        {"key": "performance_events", "A": a_perf, "B": b_act_n,
         "why": "A 的 performance_events 只是大屏近期窗口，不是全量活动表"},
        {"key": "tour_mid_missing", "A": 0, "B": missing,
         "why": f"{missing} 个歌单题名未映射 xlsx mid；作品层待解 {b_ss['work_id_unresolved']}"},
        {"key": "archive_not_in_tour", "A": 0, "B": (b_reg.get("summary") or {}).get("archive_not_in_tour"),
         "why": "song_archive 有记录但未进任何歌单；暂不展示"},
        {"key": "songs_meta_no_mid", "A": 0, "B": len(unlinked),
         "why": f"{len(archive & unlinked)}/{len(unlinked)} 个无 mid 名称与 song_archive 同名，不据此绑定版本"},
    ]
    granularity = [
        {"key": "identity", "A": f"{a_uids} 个 mid", "B": f"{b_names} 个名字",
         "C": f"{c_songs} 个 song 实体", "why": "A 按 mid；B/C 按名字，天然多对一"},
        {"key": "curated_detail", "A": f"detail_songs={a_detail}", "B": f"songs_meta={b_names}",
         "why": "大屏 detail_songs 是精选；B 是全量名字表"},
        {"key": "duo_case", "A": "002KU peak=0；003k peak=23459",
         "B": "songs_meta 002KU peak=null / peak_original=23459",
         "why": "同名多 mid 的峰值被名字层重挂；不能反向证明 A 错"},
    ]

    bugs = []
    base_bugs = int(b_base.get("bugs") or 0)
    if base_bugs:
        bugs.append({"kind": "base_name", "count": base_bugs,
                     "detail": "见 data/graph/base_name_audit.md"})
    row14 = next((r for r in (b_act.get("rows") or []) if str(r.get("date")) == "2019-04-14"), None)
    if row14 and len(row14.get("songs") or []) != 8:
        bugs.append({"kind": "2019-04-14_songs", "expected": 8,
                     "actual": len(row14.get("songs") or []),
                     "detail": "王晰演出活动.xlsx 第136行为 8 首（含《谁》）"})
    single_missing = []
    if isinstance(b_single, dict):
        for it in b_single.get("items") or []:
            if it.get("activity_hits") and not it.get("b_activity_hits"):
                single_missing.append(it.get("base"))
    if single_missing:
        bugs.append({"kind": "single_char_missing_in_B", "detail": sorted(set(single_missing))})
    if int(b_prog.get("bugs") or 0):
        bugs.append({"kind": "program_status", "count": int(b_prog.get("bugs") or 0),
                     "detail": "名称像节目但状态不是播客；见 data/graph/program_status_audit.md"})

    pending = [
        {"kind": "peak_mismatch", "count": int(((b_meta.get("peak_audit_summary") or {}).get("counts") or {}).get("mismatch") or 0),
         "detail": "songs_meta 已停显；尚未 per-mid 重算"},
        {"kind": "catalog_scan", "count": 1,
         "detail": "公开指数页只 1/735；不能据此选 canonical"},
        {"kind": "base_name_review", "count": int(b_base.get("review") or 0),
         "detail": "尾部括号/组合曲/节目名；人工核"},
    ]
    if int(b_ss.get("work_id_unresolved") or 0):
        pending.append({"kind": "songs_shows_work_id_unresolved", "count": int(b_ss.get("work_id_unresolved")),
                        "detail": "巡演标题未映射到 work_id"})

    out = {"generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
           "summary": summary, "coverage": coverage, "granularity": granularity,
           "bugs": bugs, "pending": pending}
    (DATA / "graph" / "cross_chain_audit.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# A/B/C 三链差异审计", "",
          f"> {out['generated_at']}｜只报 bug / pending 需人工看；coverage / granularity 是已知差异", "",
          "## 总账", "",
          "| 链 | 关键规模 |", "|---|---|",
          f"| A | detail_songs {a_detail} / song_index {a_index} / unique mid {a_uids} / activity {len(act)} 行 {len(act_dates)} 日期 / long {len(long)} 行 {long_shows} 场 |",
          f"| B | songs_meta {b_names} / activity {b_act_n} 行 {b_act_dates} 日期 / setlists {b_set_n} 场 {b_set_rows} 行 / songs_shows {b_ss_n} 场 {b_ss_rows} 行 |",
          f"| C | songs {c_songs} / facts {c_kb.get('facts')} / relations {c_kb.get('relations')} |", "",
          "## bug（必须修）", ""]
    md += [f"- **{x['kind']}**：{x}" for x in bugs] or ["- 无"]
    md += ["", "## pending（待人工判）", ""]
    md += [f"- **{x['kind']}**：{x['count']}｜{x['detail']}" for x in pending]
    md += ["", "## coverage（可接受）", ""]
    md += [f"- {x['key']}：A={x['A']} / B={x['B']}｜{x['why']}" for x in coverage]
    md += ["", "## granularity（可接受，但页面必须标来源）", ""]
    md += [f"- {x['key']}：A={x['A']} / B={x['B']} / C={x.get('C','')}｜{x['why']}" for x in granularity]
    (DATA / "graph" / "cross_chain_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"bug {len(bugs)}｜pending {len(pending)}｜coverage {len(coverage)}｜granularity {len(granularity)}")
    for x in bugs:
        print("BUG", x)
    print("输出 data/graph/cross_chain_audit.{json,md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
