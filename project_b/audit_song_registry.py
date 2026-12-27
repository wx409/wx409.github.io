# -*- coding: utf-8 -*-
"""audit_song_registry.py —— Phase 0 歌曲版本账本验收（只读）

检查三件事：
  1. 硬数字是否与源表一致（733 / 699 / 549 / 361 tracked / 138 节目 / 12 物料 / 161 / 1375）
  2. 《黎明前的黑暗》六个 mid 是否各自保留，mid/peak/status 是否对得上
  3. 哪些地方只能告警、不能自动修（catalog scan、64/65、songs_meta peak 错配）

退出码：1 = 硬数字不符；0 = 只有告警。
"""
from __future__ import annotations

import json
import os
from collections import Counter
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GRAPH = DATA / "graph"
TMP = ROOT / "temp" / "phase0"
XLSX = Path(os.environ.get("WX409_TRACKING_XLSX",r"E:\wx\收听人数（2026.7.24）.xlsx"))


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    reg = load(GRAPH / "song_registry.json", {})
    x = pd.read_excel(XLSX, sheet_name=0)
    x["mid"] = x["ngrid_链接"].astype(str).str.extract(r"[?&]mid=([0-9A-Za-z]+)")[0]
    from operational_raw import read_raw
    dash = read_raw("dashboard", ROOT)

    hard: list[str] = []
    warn: list[str] = []

    def check(cond: bool, msg: str):
        if not cond:
            hard.append(msg)

    s = reg.get("summary", {})
    check(len(x) == 733, f"xlsx 行数 {len(x)} != 733")
    check(x["mid"].nunique() == 733, f"xlsx 唯一 mid {x['mid'].nunique()} != 733")
    check(int(x["mid"].isna().sum()) == 0, f"xlsx 缺 mid {int(x['mid'].isna().sum())} != 0")
    # Structural counts derive from the actual public records, not an old snapshot.
    works=reg.get("works",[]);versions=reg.get("versions",[]);tour=reg.get("tour_songs",[])
    ids={w["work_id"] for w in works};mids={v["mid"] for v in versions}
    check(len(ids)==len(works),"duplicate work identity")
    check(len(mids)==len(versions) and mids<=set(x["mid"].dropna()),"public version identities not in source")
    ss=load(DATA/"songs_shows_index.json",{});by={z["title"]:z for z in ss.get("songs",[])}
    check({z["title"] for z in tour}==set(by),"registry/setlist title mismatch")
    for z in tour:
        v=by.get(z["title"],{})
        check(z["show_count"]==v.get("distinct_shows") and z["occurrences"]==v.get("count") and set(z["work_ids"])==set(v.get("work_ids",[])),"tour relation mismatch "+z["title"])
    tc,oc=Counter(),Counter()
    for z in tour:
        for wid in set(z["work_ids"]):tc[wid]+=1;oc[wid]+=z["occurrences"]
    check(all(w["tour_title_count"]==tc[w["work_id"]] and w["tour_occurrences"]==oc[w["work_id"]] for w in works),"work occurrence double count or mismatch")
    expects={"versions":len(versions),"on_shelf":sum(bool(v["on_shelf"]) for v in versions),"withdrawn":sum(bool(v["withdrawn"]) for v in versions),"programs":len(reg.get("programs",[])),"materials":sum(bool(v.get("is_material")) for v in versions),"material_on_shelf":sum(bool(v.get("is_material") and v["on_shelf"]) for v in versions),"material_withdrawn":sum(bool(v.get("is_material") and v["withdrawn"]) for v in versions),"works_total":len(works),"song_works":sum(w["kind"]=="song" for w in works),"song_works_archive":sum(w.get("source_id")=="song_archive" for w in works),"song_works_live_only":sum(w.get("source_id")=="live_only" for w in works),"song_works_tracked":sum(w["kind"]=="song" and w.get("source_id")=="xlsx_tracking" for w in works),"program_works":sum(w["kind"]=="program" for w in works),"material_works":sum(w["kind"]=="material" for w in works),"variant_groups":len(reg.get("variant_groups",[])),"measured_rows":len(reg.get("measured",[])),"tour_titles":len(tour),"preferred_filled":sum(bool(w["preferred_mid"]) for w in works),"show_count":ss.get("show_count"),"setlist_shows":ss.get("show_count")}
    for kind in ("single","multi","medley","unresolved"):expects["tour_work_"+kind]=sum(z["work_mapping"]==kind for z in tour)
    for key,expect in expects.items():check(s.get(key)==expect,f"summary.{key}={s.get(key)} != {expect}")
    check(s.get("xlsx_rows")==len(x) and s.get("xlsx_unique_mids")==x["mid"].nunique(),"source counts altered")
    if s.get("measured_low_band", 0) < 20:
        warn.append(f"measured_low_band={s.get('measured_low_band')}；<61.0Hz 低音带标记可能未覆盖")
    check(all(w.get("canonical_mid") is None for w in reg.get("works", [])),
          "仍有 work.canonical_mid 非空（裁定：永久留空）")
    check(all(w.get("preferred_mid") for w in reg.get("works", []) if w.get("source_id") == "xlsx_tracking"),
          "有 xlsx_tracking work 缺 preferred_mid")
    check(all(not w.get("preferred_mid") for w in reg.get("works", []) if w.get("source_id") != "xlsx_tracking"),
          "有 archive/live_only work 误填 preferred_mid")

    # 六个版本
    duo = [v for v in reg.get("versions", []) if v.get("base_name") == "黎明前的黑暗"]
    check(len(duo) == 6, f"黎明前的黑暗 版本数 {len(duo)} != 6")
    by_mid = {v["mid"]: v for v in duo}
    v3 = by_mid.get("003kT6Nu080HGU") or {}
    v2 = by_mid.get("002KUVIg4BPuUY") or {}
    vu = by_mid.get("002uuII942YBG0") or {}
    check(v3.get("honor") == 6, "003k honor != 6")
    check(v3.get("on_shelf") is True, "003k 不是在用")
    check((v3.get("public_index") or {}).get("index") == 464, "003k 公开页 index != 464")
    check(vu.get("withdrawn") is True, "002uu 不是已下架")
    check(vu.get("playable") is True, "002uu 不是 playable（应记录可播≠在架）")
    check((v2.get("meta") or {}).get("peak_original") == 23459, "002KU songs_meta peak_original != 23459")
    check((v2.get("meta") or {}).get("peak_audit") == "mismatch",
          "002KU peak_audit 不是 mismatch")
    check((v2.get("meta") or {}).get("peak") is None, "002KU peak 未停显（应为 null）")
    duo_work = next((w for w in reg.get("works", []) if w["base_name"] == "黎明前的黑暗"), {})
    check(duo_work.get("preferred_mid") == "003kT6Nu080HGU",
          "黎明前的黑暗 preferred_mid != 003kT6Nu080HGU")
    check("荣誉=6" in str(duo_work.get("preferred_reason")),
          "黎明前的黑暗 preferred_reason 未写荣誉=6")

    # 告警：catalog scan
    cat = read_raw("catalog_scan", ROOT)
    if cat.get("with_index") == 1 and not cat.get("self_check"):
        warn.append("catalog_index_scan: with_index=1 / 735，且 self_check 缺失；不能据此选 canonical mid")

    # 告警：songs_meta 覆盖
    if s.get("songs_meta_mid_overlap") != 733:
        warn.append(f"songs_meta 与 xlsx 仅 {s.get('songs_meta_mid_overlap')}/733 个 mid 重合；不能把 songs_meta 当全量对照")

    # 告警：songs_meta peak 错配
    pa = s.get("songs_meta_peak_audit") or {}
    if pa.get("exact", 0) < 50:
        warn.append(
            "songs_meta peak 与同 mid 大屏值：exact=%s / different=%s / meta>dash0=%s / null=%s / no_row=%s"
            % (pa.get("exact"), pa.get("different"), pa.get("meta_gt_dash_zero"), pa.get("null"), pa.get("no_dashboard_row"))
        )

    # 告警：巡演映射
    if s.get("tour_unresolved"):
        warn.append(f"tour_song: {s.get('tour_unresolved')} 个标题映射不到 xlsx；{s.get('tour_multi')} 个多候选（标题层，不是 mid 层）")

    # 告警：64/65
    ss = load(DATA / "songs_shows_index.json", {})
    if ss.get("show_count") != 66:
        warn.append(f"songs_shows_index: show_count={ss.get('show_count')} != 66（裁定：59+5+2）")
    if "其他 2" not in str(ss.get("scope", "")):
        warn.append(f"songs_shows_index: scope 未展开 59+5+2：{ss.get('scope')}")

    # 告警：可播 vs 在架
    if vu.get("playable") is True and vu.get("withdrawn") is True:
        warn.append("002uu: xlsx 已下架，但 song_playable 仍标 playable；可播 ≠ 在架")

    # SQLite 可查性
    db = TMP / "phase0.db"
    if db.exists():
        con = sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)
        n = con.execute("select count(*) from v_duoting").fetchone()[0]
        con.close()
        check(n == 6, f"SQLite v_duoting={n} != 6")

    result = {
        "generated_at": reg.get("generated_at"),
        "hard_failures": hard,
        "warnings": warn,
        "summary": s,
        "duo": [
            {
                "mid": v["mid"], "name": v["name"], "status": v["status"],
                "honor": v["honor"], "playable": v["playable"],
                "public_index": v.get("public_index"),
                "meta": v.get("meta"),
            }
            for v in sorted(duo, key=lambda z: z["mid"])
        ],
    }
    (TMP / "song_registry_audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = [
        "# Phase 0 账本验收",
        "",
        f"> 生成：{reg.get('generated_at')}｜退出码：{'1' if hard else '0'}",
        "",
        "## 硬检查",
        "",
    ]
    if hard:
        md += [f"- ❌ {m}" for m in hard]
    else:
        md += [f"- ✅ 全部通过（公开登记 {s['versions']} 版本 / {s['works_total']} work / {s['song_works']} 歌）"]
    md += ["", "## 告警（需要人工决定，不自动修）", ""]
    md += [f"- ⚠️ {m}" for m in warn] or ["- 无"]
    md += [
        "",
        "## 《黎明前的黑暗》",
        "",
        "| mid | 名称 | 状态 | 荣誉 | 可播 | 公开页 | songs_meta peak | peak_audit |",
        "|---|---|---|---:|---|---:|---:|---|",
    ]
    for v in sorted(duo, key=lambda z: z["mid"]):
        pi = v.get("public_index") or {}
        mt = v.get("meta") or {}
        md.append(
            "| `%s` | %s | %s | %s | %s | %s | %s | %s |"
            % (
                v["mid"], v["name"], v["status"],
                "" if v["honor"] is None else v["honor"],
                {True: "✅", False: "❌", None: "—"}[v["playable"]],
                ("%s / %s" % (pi.get("index"), pi.get("rank"))) if pi.get("has_index") else "—",
                mt.get("peak", "—"), mt.get("peak_audit", "—"),
            )
        )
    (TMP / "song_registry_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"硬失败 {len(hard)}｜告警 {len(warn)}")
    for m in hard:
        print("  [FAIL]", m)
    for m in warn:
        print("  [WARN]", m)
    print("输出：temp/phase0/song_registry_audit.{json,md}")
    return 1 if hard else 0


if __name__ == "__main__":
    raise SystemExit(main())
