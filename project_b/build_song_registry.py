# -*- coding: utf-8 -*-
"""build_song_registry.py —— Phase 0 歌曲版本账本（只读现有数据，不改页面）

目的
----
把「歌曲名」拆成三层，阻止《黎明前的黑暗》这类多版本歌曲被名字合并：

    work      基名（歌曲身份）          511
    version   mid（可独立统计的版本）    733
    program   声音节目（xlsx 状态=播客）  89

再挂两张工作清单：

    variant_group  基名 → 多 mid        161（decision=pending）
    tour_song      巡演标题 → 候选 mid   292（113 映射 / 67 多候选 / 179 待解）

输出
----
    data/graph/song_registry.json          公开安全（不含本地绝对路径）
    data/graph/song_registry_summary.md    人读摘要
    temp/phase0/phase0.db                  SQLite（本地查询用，不入 git）
    temp/phase0/unresolved_worklist.json   待解清单（本地）

纪律
----
· mid 是 version 的身份；base_name 是 work 的身份；不允许用名字合并版本。
· `canonical_mid` 只在「该 work 只有一个版本」时自动填；多版本一律留空，等人工判。
· `catalog_index_scan.has_index` 只作「公开指数页快照」，不作 canonical 依据
  （该扫描 735 行只有 1 行有页，且没有 self_check）。
· 场次口径按 2026-12-13 裁定：setlist_shows=66 = 59+5+2；activity_dates 独立按当前活动登记日期计。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
GRAPH = DATA / "graph"
TMP = ROOT / "temp" / "phase0"
XLSX = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")

sys.path.insert(0, str(ROOT / "project_b"))
from song_names import canon, norm as sn  # noqa: E402

NOW = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def sha256(path: Path) -> str:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except Exception:
        return ""


def mid_of(url) -> str | None:
    if not isinstance(url, str):
        return None
    m = re.search(r"[?&]mid=([0-9A-Za-z]+)", url)
    return m.group(1) if m else None


def strip_uid(raw) -> str:
    s = str(raw or "").strip()
    return re.sub(r"^[A-Za-z]:", "", s)


def parse_program(title: str, status: str) -> dict | None:
    m = re.match(
        r"^第\s*(\d+)\s*期\s*(\d+)?\s*[|｜]?\s*(?:【([^】]+)】)?\s*(.*?)(?:\s*\(节目\))?$",
        str(title),
    )
    if not m:
        return None
    series = "小酒馆" if "小酒馆" in status else ("城市漫行" if "城市漫行" in status else "")
    return {
        "series": series,
        "episode_no": int(m.group(1)),
        "part_no": int(m.group(2)) if m.group(2) else 0,
        "sub_series": (m.group(3) or "").strip(),
        "episode_title": (m.group(4) or "").strip(),
    }


def version_kind(name: str, status: str) -> str:
    if "播客" in status:
        return "program"
    if "宣传物料" in status:
        return "material"
    n = str(name or "")
    if "+" in n or "＋" in n:
        return "medley"
    if re.search(r"\(live\)|（live）|现场|live", n, re.I):
        return "live"
    if re.search(r"\bdj\b|remix", n, re.I):
        return "remix"
    if "伴奏" in n:
        return "instrumental"
    if "翻唱" in n or "cover" in n.lower():
        return "cover"
    return "studio_or_unknown"


def main() -> int:
    GRAPH.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)

    x = pd.read_excel(XLSX, sheet_name=0)
    x["mid"] = x["ngrid_链接"].map(mid_of)
    x["base_name"] = x["歌曲名称.1"].astype(str).str.strip()

    # ---------- 源 ----------
    sources = [
        {
            "id": "xlsx_tracking",
            "label": "QQ音乐收听人数表（733 个受监测版本）",
            "rows": int(len(x)),
            "sha256": sha256(XLSX),
            "as_of": "2026-07-24（文件名）",
            "note": "L1 版本层主源；不是全站作品的唯一真源",
        },
        {
            "id": "song_archive",
            "label": "歌曲档案（含巡演与无指数作品）",
            "rows": len(load(DATA / "song_archive.json", {}).get("songs", [])),
            "sha256": sha256(DATA / "song_archive.json"),
            "as_of": "2026-12-14",
            "note": "平台表以外的巡演作品补充",
        },
        {
            "id": "songs_meta",
            "label": "站点歌曲元数据（按名字聚合）",
            "rows": len(load(DATA / "songs_meta.json", {})["songs"]),
            "sha256": sha256(DATA / "songs_meta.json"),
            "as_of": "2026-12-07",
            "note": "按名称聚合，平台标识仅用于对照",
        },
        {
            "id": "song_playable",
            "label": "可播/不可播清单",
            "rows": 782,
            "sha256": sha256(DATA / "song_playable.json"),
            "as_of": "2026-11-02",
            "note": "419 playable / 220 unplayable / 143 no_mid（no_mid 是计数不是列表）",
        },
        {
            "id": "catalog_index_scan",
            "label": "全曲库公开指数页扫描",
            "rows": 735,
            "sha256": sha256(DATA / "catalog_index_scan.json"),
            "as_of": "2026-12-02",
            "note": "with_index=1；self_check 缺失；只作公开页快照",
        },
        {
            "id": "songs_shows_index",
            "label": "歌曲×场次索引",
            "rows": load(DATA / "songs_shows_index.json", {})["row_count"],
            "sha256": sha256(DATA / "songs_shows_index.json"),
            "as_of": "2026-12-12",
            "note": "按歌单题名和场次统计；同场重复另列",
        },
        {
            "id": "vocal_measurements",
            "label": "声学测量统一长表",
            "rows": 1352,
            "sha256": sha256(DATA / "vocal_measurements.json"),
            "as_of": "2026-12-12",
            "note": "五层合计 1352 行 / 663 首；录音室 72 行",
        },
        {
            "id": "coverage_index",
            "label": "场次覆盖与证据级别",
            "rows": 65,
            "sha256": sha256(DATA / "coverage_index.json"),
            "as_of": "2026-12-12",
            "note": "shows_total=65；L1 64 / L2 1",
        },
    ]

    # ---------- 辅助索引 ----------
    meta = load(DATA / "songs_meta.json", {}).get("songs", {})
    meta_by_mid: dict[str, dict] = {}
    meta_by_norm: dict[str, dict] = {}
    for k, v in meta.items():
        if not isinstance(v, dict):
            continue
        m = strip_uid(v.get("mid"))
        if m:
            meta_by_mid.setdefault(m, v)
        meta_by_norm.setdefault(sn(k), v)

    playable = load(DATA / "song_playable.json", {})
    play_set = {x.get("mid") for x in playable.get("playable", []) if isinstance(x, dict)}
    unplay_set = {x.get("mid") for x in playable.get("unplayable", []) if isinstance(x, dict)}

    catalog = load(DATA / "catalog_index_scan.json", {}).get("rows", {})
    dash = load(ROOT / "dashboard" / "dashboard_data.json", {})
    dash_idx = {x.get("uid"): x for x in (dash.get("song_index") or []) if isinstance(x, dict)}

    # ---------- 逐版本 ----------
    versions: list[dict] = []
    work_versions: dict[str, list[dict]] = defaultdict(list)
    program_rows: list[dict] = []
    program_ids: Counter = Counter()

    for _, r in x.sort_values("2026-7 序号").iterrows():
        mid = r["mid"]
        if not mid:
            continue
        name = str(r["歌曲名称"]).strip()
        base = str(r["base_name"]).strip()
        status = str(r["状态"]).strip()
        honor = None if pd.isna(r["荣誉"]) else int(r["荣誉"])
        is_program = "播客" in status
        is_material = "宣传物料" in status

        uid_raw = None
        if mid in meta_by_mid:
            uid_raw = str(meta_by_mid[mid].get("mid") or "")

        cat = catalog.get(mid)
        public_index = None
        if cat:
            public_index = {
                "has_index": bool(cat.get("has_index")),
                "index": cat.get("index"),
                "rank": cat.get("rank"),
                "checked": cat.get("checked"),
                "scan_valid": False,
                "note": "catalog_index_scan 只有 1/735 命中且无 self_check；只作公开页快照",
            }

        m = meta_by_mid.get(mid)
        meta_block = None
        if m:
            row = dash_idx.get(f"L:{mid}")
            raw_peak, dp = m.get("peak_original", m.get("peak")), (row or {}).get("peak")
            if not row:
                detail = "no_dashboard_row"
            elif raw_peak is None or dp is None:
                detail = "null"
            elif abs(float(raw_peak) - float(dp)) < 1e-6:
                detail = "exact"
            elif float(raw_peak) > 0 and float(dp) == 0:
                detail = "meta_gt_dash_zero"
            else:
                detail = "different"
            audit = m.get("peak_audit") or {
                "exact": "ok", "different": "mismatch", "meta_gt_dash_zero": "mismatch",
                "null": "null", "no_dashboard_row": "unverifiable",
            }[detail]
            meta_block = {
                "present": True,
                "uid_raw": str(m.get("mid") or ""),
                "peak": m.get("peak"),
                "peak_original": raw_peak,
                "latest": m.get("latest"),
                "mean30": m.get("mean30"),
                "scope": "name_level",
                "peak_audit": audit,
                "peak_audit_detail": detail,
                "peak_display": m.get("peak_display", audit == "ok"),
                "dashboard_uid": (row or {}).get("uid"),
                "dashboard_peak": dp,
            }

        v = {
            "mid": mid,
            "work_id": f"work:{base}",
            "name": name,
            "base_name": base,
            "performers": str(r["演唱者"]).strip(),
            "status": status,
            "on_shelf": status == "在用" or ("宣传物料" in status and "在架" in status),
            "withdrawn": "已下架" in status,
            "is_program": is_program,
            "is_material": is_material,
            "program_id": None,
            "honor": honor,
            "honored": honor is not None,
            "catalog_code": None if pd.isna(r["歌曲编号"]) else str(r["歌曲编号"]),
            "version_kind": version_kind(name, status),
            "playable": True if mid in play_set else (False if mid in unplay_set else None),
            "public_index": public_index,
            "meta": meta_block,
            "source_id": "xlsx_tracking",
        }

        if is_program:
            p = parse_program(name, status)
            series = (p["series"] if p else "") or (
                "小酒馆" if "小酒馆" in status else
                "城市漫行" if "城市漫行" in status else "其他"
            )
            ep = p["episode_no"] if p else 0
            part = p["part_no"] if p else 0
            if p:
                pid = f"program:{series}:{ep:02d}:{part:02d}"
            else:
                # 非「第N期」类节目（营业预告/福利/有声书）：用 mid 保证唯一
                pid = f"program:{series}:other:{mid}"
            program_ids[pid] += 1
            if program_ids[pid] > 1:
                pid = f"{pid}-{program_ids[pid]}"
            v["program_id"] = pid
            program_rows.append(
                {
                    "program_id": pid,
                    "mid": mid,
                    "title": name,
                    "series": series,
                    "episode_no": ep,
                    "part_no": part,
                    "sub_series": p["sub_series"] if p else "",
                    "episode_title": p["episode_title"] if p else name,
                    "status": status,
                    "source_id": "xlsx_tracking",
                }
            )

        versions.append(v)
        work_versions[v["work_id"]].append(v)

    # ---------- work ----------
    def _dash(v: dict) -> dict:
        return dash_idx.get(f"L:{v['mid']}") or {}

    def choose_preferred(vs: list[dict]) -> tuple[dict, str, str]:
        """返回 (preferred_version, reason, warning)。canonical 永久留空，只做推荐。"""
        if len(vs) == 1:
            return vs[0], "单版本", ""

        def score(v: dict):
            d = _dash(v)
            return (
                v["honor"] if v["honor"] is not None else -1,
                1 if v["on_shelf"] else 0,
                d.get("peak") or 0,
                d.get("active_days") or 0,
                1 if v["version_kind"] == "studio_or_unknown" else 0,
            )

        hon = [v for v in vs if v["honored"] and v["on_shelf"]]
        if hon:
            best = max(hon, key=score)
            reason = f"xlsx 荣誉={best['honor']} 且 在用（{len(hon)} 个荣誉在架版本中优先）"
        else:
            on = [v for v in vs if v["on_shelf"]]
            pool = on or vs
            with_data = [v for v in pool if (_dash(v).get("peak") or 0) > 0]
            if with_data:
                best = max(with_data, key=score)
                reason = f"在架且有指数数据（peak={int(_dash(best).get('peak') or 0)}）"
            else:
                orig = [v for v in pool if v["version_kind"] == "studio_or_unknown"]
                best = (orig or pool)[0]
                reason = "在架；无荣誉/指数，按原版优先" if on else "仅下架版本；按 xlsx 顺序"

        warning = ""
        if "/" in best["performers"] or best["version_kind"] in ("live", "remix", "instrumental"):
            warning = f"该值来自：{best['name']} {best['performers']}".strip()
        return best, reason, warning

    works: list[dict] = []
    for wid, vs in work_versions.items():
        base = vs[0]["base_name"]
        kinds = {v["version_kind"] for v in vs}
        if all(v["is_program"] for v in vs):
            kind = "program"
        elif all(v["is_material"] for v in vs):
            kind = "material"
        elif kinds & {"program", "material"}:
            kind = "mixed"
        else:
            kind = "song"
        pref, pref_reason, pref_warn = choose_preferred(vs)
        works.append(
            {
                "work_id": wid,
                "base_name": base,
                "kind": kind,
                "version_count": len(vs),
                "on_shelf_count": sum(1 for v in vs if v["on_shelf"]),
                "withdrawn_count": sum(1 for v in vs if v["withdrawn"]),
                "program_count": sum(1 for v in vs if v["is_program"]),
                "honored_count": sum(1 for v in vs if v["honored"]),
                "canonical_mid": None,
                "canonical_status": "disabled_by_ruling",
                "preferred_mid": pref["mid"],
                "preferred_name": pref["name"],
                "preferred_performers": pref["performers"],
                "preferred_version_kind": pref["version_kind"],
                "preferred_reason": pref_reason,
                "preferred_warning": pref_warn,
                "tour_title_count": 0,
                "tour_occurrences": 0,
                "measured_rows": 0,
                "source_id": "xlsx_tracking",
            }
        )
    work_by_id = {w["work_id"]: w for w in works}
    work_by_norm: dict[str, list[str]] = defaultdict(list)
    for w in works:
        work_by_norm[sn(w["base_name"])].append(w["work_id"])

    # ---------- variant_group ----------
    groups: list[dict] = []
    for wid, vs in work_versions.items():
        mids = [v["mid"] for v in vs]
        if len(mids) <= 1:
            continue
        base = vs[0]["base_name"]
        groups.append(
            {
                "group_id": f"vg:{base}",
                "work_id": wid,
                "base_name": base,
                "mids": mids,
                "display_names": [v["name"] for v in vs],
                "count": len(mids),
                "on_shelf_count": sum(1 for v in vs if v["on_shelf"]),
                "withdrawn_count": sum(1 for v in vs if v["withdrawn"]),
                "decision": "pending",
                "note": "同名 ≠ 同一首；按 mid 保留，等人工判 same_work_diff_version / different_works",
            }
        )

    # ---------- tour_song ----------
    tour_data = load(DATA / "songs_shows_index.json", {})
    base_by_norm: dict[str, list[str]] = defaultdict(list)
    for v in versions:
        base_by_norm[sn(v["base_name"])].append(v["mid"])

    tour_songs: list[dict] = []
    for i, s in enumerate(tour_data.get("songs", []), 1):
        title = str(s.get("title") or "").strip()
        key = sn(title)
        key2 = sn(canon(title))
        mids = base_by_norm.get(key) or base_by_norm.get(key2) or []
        status = "single" if len(mids) == 1 else ("multi" if len(mids) > 1 else "unresolved")
        note = ""
        if "+" in title or "＋" in title:
            note = "medley：需拆成多条 occurrence"
        elif "嘉宾" in title:
            note = "嘉宾段：归属待判"
        wids = {f"work:{v['base_name']}" for v in versions if v["mid"] in mids}
        wid_one = next(iter(wids)) if len(wids) == 1 else None
        tour_songs.append(
            {
                "tour_song_id": f"tour:{i:03d}",
                "title": title,
                "canon": canon(title),
                "show_count": int(s["distinct_shows"]), "occurrences": int(s["count"]),
                "candidate_mids": mids,
                "mapping_status": status,
                "work_id": wid_one,
                "note": note,
            }
        )
        if mids:
            for wid in wids:
                if wid in work_by_id:
                    work_by_id[wid]["tour_title_count"] += 1
                    work_by_id[wid]["tour_occurrences"] += int(s.get("count") or 0)

    # ---------- 扩 work universe：xlsx 之外，补 song_archive / live_only ----------
    archive_rows = load(DATA / "song_archive.json", {}).get("songs", []) or []
    archive_by_norm: dict[str, dict] = {}
    for s in archive_rows:
        n = str(s.get("name") or "").strip()
        if n:
            archive_by_norm.setdefault(sn(n), s)

    xlsx_song_norms = {sn(w["base_name"]) for w in works if w["kind"] == "song"}
    extra_norms: set[str] = set()
    archive_added = 0
    live_added = 0

    def add_extra_work(base: str, source_id: str) -> None:
        nonlocal archive_added, live_added
        base = str(base or "").strip()
        k = sn(base)
        if not base or not k or k in xlsx_song_norms or k in extra_norms:
            return
        wid = f"work:{base}"
        if wid in work_by_id:
            return
        w = {
            "work_id": wid, "base_name": base, "kind": "song",
            "version_count": 0, "on_shelf_count": 0, "withdrawn_count": 0,
            "program_count": 0, "honored_count": 0,
            "canonical_mid": None, "canonical_status": "disabled_by_ruling",
            "preferred_mid": None, "preferred_name": None,
            "preferred_performers": "王晰",
            "preferred_version_kind": source_id,
            "preferred_reason": "仅 song_archive，无 QQ mid" if source_id == "song_archive"
                               else "仅现场歌单，无 QQ mid",
            "preferred_warning": "",
            "tour_title_count": 0, "tour_occurrences": 0,
            "measured_rows": 0, "source_id": source_id,
        }
        works.append(w)
        work_by_id[wid] = w
        work_by_norm[k].append(wid)
        extra_norms.add(k)
        if source_id == "song_archive":
            archive_added += 1
        else:
            live_added += 1

    def medley_parts(t: str) -> list[str]:
        out = []
        for p in re.split(r"[+＋]", str(t or "")):
            p = re.sub(r"[（(][^）)]*[）)]", "", p).strip()
            if p:
                out.append(p)
        return out

    # 1) 巡演未解标题：archive 精确命中 → archive；否则 live_only
    # 2) 串烧：拆段，各段优先 archive，段内无档则 live_only
    for t in tour_songs:
        if t["mapping_status"] != "unresolved":
            continue
        title = t["title"]
        if "+" in title or "＋" in title:
            for seg in medley_parts(title):
                row = archive_by_norm.get(sn(seg))
                add_extra_work(row["name"] if row else seg,
                               "song_archive" if row else "live_only")
        else:
            row = archive_by_norm.get(sn(title))
            add_extra_work(row["name"] if row else title,
                           "song_archive" if row else "live_only")

    # 给 tour_songs 补 work 层映射（mid 层 unresolved 不变）
    for t in tour_songs:
        title = t["title"]
        if "+" in title or "＋" in title:
            parts = medley_parts(title)
            wids = []
            for seg in parts:
                wids.extend(work_by_norm.get(sn(seg), []))
                wids.extend(work_by_norm.get(sn(canon(seg)), []))
            wids = sorted(set(wids))
            if not wids:
                # 已映射到复合 work 的串烧（如 Westway+Wellerman）没有可拆段，保留复合 work
                wids = sorted(set(work_by_norm.get(sn(title), []) +
                                  work_by_norm.get(sn(canon(title)), [])))
            t["work_ids"] = wids
            t["work_mapping"] = "medley" if wids else "unresolved"
        else:
            wids = sorted(set(work_by_norm.get(sn(title), []) +
                              work_by_norm.get(sn(canon(title)), [])))
            t["work_ids"] = wids
            t["work_mapping"] = "single" if len(wids) == 1 else ("multi" if len(wids) > 1 else "unresolved")
        t["work_id"] = wids[0] if t["work_mapping"] == "single" else None
        for wid in t["work_ids"]:
            if wid in work_by_id:
                work_by_id[wid]["tour_title_count"] += 1
                work_by_id[wid]["tour_occurrences"] += int(t["occurrences"] or 0)

    # ---------- measured ----------
    vm = load(DATA / "vocal_measurements.json", {})
    measured: list[dict] = []
    measured_songs = set()
    measured_blank = 0
    for r in vm.get("rows", []):
        song = str(r.get("song") or "").strip()
        if not song:
            measured_blank += 1
        else:
            measured_songs.add(song)
        wids = work_by_norm.get(sn(song), [])
        if len(wids) == 1:
            wid, mstat = wids[0], "single"
        elif len(wids) > 1:
            wid, mstat = None, "multi"
        else:
            wid, mstat = None, "unresolved"
        metrics = r.get("metrics") or {}
        verify = r.get("verify") or {}
        measured.append(
            {
                "measurement_id": r.get("id"),
                "song": song,
                "version": r.get("version"),
                "layer": r.get("layer"),
                "album": r.get("album"),
                "low_hz": metrics.get("low_hz"),
                "high_hz": metrics.get("high_hz"),
                "span_octaves": metrics.get("span_octaves"),
                "verify_state": verify.get("state"),
                "low_status": r.get("low_status"),
                "low_status_reason": r.get("low_status_reason"),
                "work_id": wid,
                "mapping_status": mstat,
            }
        )
        if wid and wid in work_by_id:
            work_by_id[wid]["measured_rows"] += 1

    # ---------- metric snapshots ----------
    metrics: list[dict] = []
    cat_003 = catalog.get("003kT6Nu080HGU") or {}
    d002 = dash_idx.get("L:002KUVIg4BPuUY") or {}
    d003 = dash_idx.get("L:003kT6Nu080HGU") or {}
    n_main = dash_idx.get("N:黎明前的黑暗") or {}
    n_live = dash_idx.get("N:黎明前的黑暗(Live)") or {}
    metrics.append(
        {
            "source": "catalog_index_scan",
            "scope": "single_mid",
            "name": "黎明前的黑暗 (Live)",
            "mid": "003kT6Nu080HGU",
            "metric": "index",
            "value": cat_003.get("index"),
            "as_of": cat_003.get("checked"),
            "note": "公开指数页单点；全库 735 行仅 1 行命中，无 self_check",
        }
    )
    metrics.append(
        {
            "source": "catalog_index_scan",
            "scope": "single_mid",
            "name": "黎明前的黑暗 (Live)",
            "mid": "003kT6Nu080HGU",
            "metric": "rank",
            "value": cat_003.get("rank"),
            "as_of": cat_003.get("checked"),
            "note": "公开指数页单点；不是全站排名口径",
        }
    )
    sm_duo = meta.get("黎明前的黑暗") or {}
    metrics.append(
        {
            "source": "songs_meta",
            "scope": "name_level",
            "name": "黎明前的黑暗",
            "mid": strip_uid(sm_duo.get("mid")),
            "metric": "peak",
            "value": sm_duo.get("peak_original", sm_duo.get("peak")),
            "as_of": "2026-12-07",
            "note": "songs_meta 原值 mid=002KU、peak=23459；已停显（mismatch）；大屏同 mid peak=0，23,459 实际落在 003k",
        }
    )
    qq = load(DATA / "song_qq_index.json", {}).get("黎明前的黑暗") or {}
    metrics.append(
        {
            "source": "song_qq_index",
            "scope": "multi(3 names)",
            "name": "黎明前的黑暗",
            "mid": None,
            "metric": "peak",
            "value": qq.get("peak"),
            "as_of": qq.get("last"),
            "note": "3 个原始名聚合：黎明前的黑暗 / (Live) / (Live) 张韶涵/王晰",
        }
    )
    for uid, row, note in [
        ("L:002KUVIg4BPuUY", d002, "大屏 L: 单 mid；该 mid peak=0，说明 23,459 不属于它"),
        ("L:003kT6Nu080HGU", d003, "大屏 L: 单 mid；23,459 落在这个 Live 版本上"),
        ("N:黎明前的黑暗", n_main, "大屏 N: 名字级聚合"),
        ("N:黎明前的黑暗(Live)", n_live, "大屏 N: 名字级聚合（Live）"),
    ]:
        if row:
            metrics.append(
                {
                    "source": "dashboard_data",
                    "scope": "name_level(N:)" if uid.startswith("N:") else "single_mid(L:)",
                    "name": "黎明前的黑暗" if uid.startswith("N:") else row.get("name"),
                    "mid": None if uid.startswith("N:") else uid[2:],
                    "metric": "peak",
                    "value": row.get("peak"),
                    "as_of": dash.get("timestamp"),
                    "note": note,
                }
            )
    for month in dash.get("timeline_narrative") or []:
        if month.get("month") == "2026-12":
            for p in month.get("points") or []:
                if p.get("uid") == "L:003kT6Nu080HGU":
                    metrics.append(
                        {
                            "source": "dashboard_data",
                            "scope": "single_mid(L:)",
                            "name": "黎明前的黑暗",
                            "mid": "003kT6Nu080HGU",
                            "metric": "monthly_value",
                            "value": (p.get("value") or [None])[0],
                            "as_of": "2026-12",
                            "note": "大屏 L: 单 mid 月值，不是峰值",
                        }
                    )

    # ---------- unresolved ----------
    tour_unresolved = [t for t in tour_songs if t["mapping_status"] == "unresolved"]
    meta_no_mid = [k for k, v in meta.items() if isinstance(v, dict) and not strip_uid(v.get("mid"))]
    meta_not_in_xlsx = [k for k in meta if sn(k) not in base_by_norm]
    xlsx_not_in_meta = [w["base_name"] for w in works if sn(w["base_name"]) not in meta_by_norm]
    measured_unresolved = sorted({m["song"] for m in measured if m["mapping_status"] == "unresolved"})

    unresolved = {
        "tour_unresolved": [
            {"title": t["title"], "show_count": t["show_count"], "note": t["note"]}
            for t in tour_unresolved
        ],
        "songs_meta_no_mid": meta_no_mid,
        "songs_meta_not_in_xlsx": meta_not_in_xlsx,
        "xlsx_works_not_in_meta": xlsx_not_in_meta,
        "measured_unresolved": measured_unresolved,
    }

    # ---------- summary ----------
    by_tour = tour_data.get("by_tour") or {}
    tour_sum = sum(v for k, v in by_tour.items() if k.startswith(("一巡", "二巡", "三巡", "四巡", "五巡", "六巡")))
    signing = int(by_tour.get("签唱会") or 0)
    other = int(by_tour.get("其他") or 0)
    show_count = int(tour_data.get("show_count") or 0)
    am = load(DATA / "activity_master.json", {})
    activity_dates = len({r.get("date") for r in (am.get("rows") or []) if r.get("date")})

    peak_audit = Counter(v["meta"]["peak_audit_detail"] for v in versions if v.get("meta"))
    peak_audit_all = (load(DATA / "songs_meta.json", {}).get("peak_audit_summary") or {}).get("counts") or {}
    norm_groups: dict[str, list[str]] = defaultdict(list)
    simple_groups: dict[str, list[str]] = defaultdict(list)
    for k in meta:
        norm_groups[sn(k)].append(k)
        simple_groups[re.sub(r"\s+", "", str(k)).lower()].append(k)

    summary = {
        "xlsx_rows": int(len(x)),
        "xlsx_unique_mids": int(x["mid"].nunique()),
        "xlsx_missing_mid": int(x["mid"].isna().sum()),
        "versions": len(versions),
        "on_shelf": sum(1 for v in versions if v["on_shelf"]),
        "withdrawn": sum(1 for v in versions if v["withdrawn"]),
        "programs": len(program_rows),
        "materials": sum(1 for v in versions if v["is_material"]),
        "song_on_shelf": sum(1 for v in versions if v["on_shelf"] and not v["is_program"] and not v["is_material"]),
        "song_withdrawn": sum(1 for v in versions if v["withdrawn"] and not v["is_program"] and not v["is_material"]),
        "material_on_shelf": sum(1 for v in versions if v["on_shelf"] and v["is_material"]),
        "material_withdrawn": sum(1 for v in versions if v["withdrawn"] and v["is_material"]),
        "honors": sum(1 for v in versions if v["honored"]),
        "works_total": len(works),
        "song_works": sum(1 for w in works if w["kind"] == "song"),
        "song_works_tracked": sum(1 for w in works if w["kind"] == "song" and w.get("source_id") == "xlsx_tracking"),
        "song_works_archive": sum(1 for w in works if w.get("source_id") == "song_archive"),
        "song_works_live_only": sum(1 for w in works if w.get("source_id") == "live_only"),
        "archive_only_full": len(archive_by_norm) - len(xlsx_song_norms),
        "archive_not_in_tour": len(archive_by_norm) - len(xlsx_song_norms) - archive_added,
        "program_works": sum(1 for w in works if w["kind"] == "program"),
        "material_works": sum(1 for w in works if w["kind"] == "material"),
        "variant_groups": len(groups),
        "variant_groups_on_shelf": sum(1 for g in groups if g["on_shelf_count"] > 0),
        "preferred_filled": sum(1 for w in works if w["preferred_mid"]),
        "preferred_multi": sum(1 for w in works if w["version_count"] > 1),
        "preferred_honored": sum(1 for w in works if w["preferred_reason"].startswith("xlsx 荣誉")),
        "preferred_indexed": sum(1 for w in works if w["preferred_reason"].startswith("在架且有指数")),
        "preferred_default": sum(1 for w in works if w["preferred_reason"].startswith("在架；无")),
        "preferred_warnings": sum(1 for w in works if w["preferred_warning"]),
        "tour_titles": len(tour_songs),
        "tour_mapped": sum(1 for t in tour_songs if t["mapping_status"] != "unresolved"),
        "tour_single": sum(1 for t in tour_songs if t["mapping_status"] == "single"),
        "tour_multi": sum(1 for t in tour_songs if t["mapping_status"] == "multi"),
        "tour_unresolved": len(tour_unresolved),
        "tour_work_single": sum(1 for t in tour_songs if t.get("work_mapping") == "single"),
        "tour_work_multi": sum(1 for t in tour_songs if t.get("work_mapping") == "multi"),
        "tour_work_medley": sum(1 for t in tour_songs if t.get("work_mapping") == "medley"),
        "tour_work_unresolved": sum(1 for t in tour_songs if t.get("work_mapping") == "unresolved"),
        "measured_rows": len(measured),
        "measured_songs": len(measured_songs),
        "measured_blank_song_rows": measured_blank,
        "measured_studio_rows": sum(1 for m in measured if m["layer"] == "studio_album"),
        "measured_low_band": sum(1 for m in measured if m.get("low_status") in ("sub_b1", "invalid")),
        "measured_invalid_582": sum(1 for m in measured if m.get("low_status") == "invalid"),
        "songs_meta_rows": len(meta),
        "songs_meta_with_mid": sum(1 for v in meta.values() if isinstance(v, dict) and strip_uid(v.get("mid"))),
        "songs_meta_unique_mids": len({strip_uid(v.get("mid")) for v in meta.values() if isinstance(v, dict) and strip_uid(v.get("mid"))}),
        "songs_meta_no_mid": len(meta_no_mid),
        "songs_meta_mid_overlap": len(set(x["mid"].dropna()) & {strip_uid(v.get("mid")) for v in meta.values() if isinstance(v, dict)}),
        "songs_meta_base_overlap": len(set(base_by_norm) & set(meta_by_norm)),
        "songs_meta_norm_collisions": sum(1 for v in norm_groups.values() if len(v) > 1),
        "songs_meta_simple_spelling_groups": sum(1 for v in simple_groups.values() if len(v) > 1),
        "songs_meta_peak_audit": dict(peak_audit),
        "songs_meta_peak_audit_all": dict(peak_audit_all),
        "catalog_scan_rows": len(catalog),
        "catalog_scan_with_index": sum(1 for v in catalog.values() if v.get("has_index")),
        "show_count": show_count,
        "setlist_shows": show_count,
        "activity_dates": activity_dates,
        "show_breakdown": {"tour": tour_sum, "signing": signing, "other": other},
        "scope_decision": "ruled 2026-12-13: setlist_shows=66 = 59 巡演 + 5 签唱 + 2 其他；activity_dates 独立按当前活动登记日期计",
        "canonical_mid_policy": "canonical_mid 永久留空；每个 work 用 preferred_mid + preferred_reason；不用 has_index 自动选",
    }

    caveats = [
        "catalog_index_scan 只有 1/735 命中，且 self_check 缺失；只作公开页快照，不能据此选 canonical mid。",
        "平台标识交集见本版 summary，不以同名推定同版。",
        f"巡演 {len(tour_songs)} 个标题中 {summary['tour_unresolved']} 个无 xlsx mid（mid 层），但 work 层 "
        f"{summary['tour_work_unresolved']} 个待解：{summary['tour_work_single']} single / "
        f"{summary['tour_work_multi']} multi / {summary['tour_work_medley']} medley。",
        "66 场 = 六轮巡演 59 + 签唱会 5 + 其他 2（2019-04-14 忆声有你生日见面会、2021-12-18 重庆新歌分享会）；activity_dates 独立按当前活动登记日期计。",
        "002uuII942YBG0 在 xlsx 已下架，但 song_playable 仍标 playable：可播 ≠ 在架。",
        "songs_meta 含“第”214 条，但干净节目是 138 条（xlsx 状态=播客；原有 89 + 49 条(节目)状态修正）；214 含空格重复与非节目条目。",
        "歌曲编号 654 行为空、39 行 live、4 行 '-'，不能当 version_kind 主字段。",
        "xlsx 曲名干净，但 URL 列含 qq.com（全表 1466 次）；‘0 命中’只对曲名列成立。",
        "songs_meta 与 xlsx 重合的 297 个 mid 中，只有 44 个 peak 与大屏同 mid 完全一致；21 个不同、15 个 meta>0 而大屏=0、136 个 null、81 个大屏无行。peak 不能当 per-mid 指标。",
        "《黎明前的黑暗》songs_meta 指向 002KU 且 peak=23459；大屏 002KU peak=0，003k peak=23459 → 23,459 属于 003k，不属于 002KU。",
        "vocal_measurements 有 42 行 song 为空；去空后 663 首，与文件 counts.songs 一致。",
    ]

    registry = {
        "schema": "song-registry/v1",
        "generated_at": NOW,
        "discipline": [
            "mid 是 version 的身份，base_name 是 work 的身份；不用名字合并版本。",
            "canonical_mid 只在单版本时自动填；多版本留空等人工判。",
            "每个数字必须带 scope/source；catalog_index_scan.has_index 不作 canonical 依据。",
        ],
        "sources": sources,
        "summary": summary,
        "caveats": caveats,
        "works": sorted(works, key=lambda w: (w["kind"] != "song", w["base_name"])),
        "versions": sorted(versions, key=lambda v: (v["base_name"], v["mid"])),
        "programs": program_rows,
        "variant_groups": sorted(groups, key=lambda g: (-g["count"], g["base_name"])),
        "tour_songs": tour_songs,
        "measured": measured,
        "metric_snapshots": metrics,
        "unresolved_counts": {
            "tour_unresolved": len(tour_unresolved),
            "songs_meta_no_mid": len(meta_no_mid),
            "songs_meta_not_in_xlsx": len(meta_not_in_xlsx),
            "xlsx_works_not_in_meta": len(xlsx_not_in_meta),
            "measured_unresolved": len(measured_unresolved),
        },
    }

    out_json = GRAPH / "song_registry.json"
    out_json.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    (TMP / "unresolved_worklist.json").write_text(
        json.dumps(unresolved, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # ---------- SQLite ----------
    db_path = TMP / "phase0.db"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE source (source_id TEXT PRIMARY KEY, label TEXT, rows INT, sha256 TEXT, as_of TEXT, note TEXT);
        CREATE TABLE work (work_id TEXT PRIMARY KEY, base_name TEXT, kind TEXT, version_count INT,
            on_shelf_count INT, withdrawn_count INT, program_count INT, honored_count INT,
            canonical_mid TEXT, canonical_status TEXT,
            preferred_mid TEXT, preferred_name TEXT, preferred_performers TEXT, preferred_version_kind TEXT,
            preferred_reason TEXT, preferred_warning TEXT,
            tour_title_count INT, tour_occurrences INT, measured_rows INT, source_id TEXT);
        CREATE TABLE version (mid TEXT PRIMARY KEY, work_id TEXT, name TEXT, base_name TEXT, performers TEXT,
            status TEXT, on_shelf INT, withdrawn INT, is_program INT, program_id TEXT, honor INT, honored INT,
            catalog_code TEXT, version_kind TEXT, playable INT, public_index_json TEXT, meta_json TEXT, source_id TEXT);
        CREATE TABLE program (program_id TEXT PRIMARY KEY, mid TEXT, title TEXT, series TEXT, episode_no INT,
            part_no INT, sub_series TEXT, episode_title TEXT, status TEXT, source_id TEXT);
        CREATE TABLE variant_group (group_id TEXT PRIMARY KEY, work_id TEXT, base_name TEXT, mids_json TEXT,
            display_names_json TEXT, count INT, on_shelf_count INT, withdrawn_count INT, decision TEXT, note TEXT);
        CREATE TABLE tour_song (tour_song_id TEXT PRIMARY KEY, title TEXT, canon TEXT, show_count INT,
            candidate_mids_json TEXT, mapping_status TEXT, work_id TEXT, note TEXT);
        CREATE TABLE measured (measurement_id TEXT PRIMARY KEY, song TEXT, version TEXT, layer TEXT, album TEXT,
            low_hz REAL, high_hz REAL, span_octaves REAL, verify_state TEXT, low_status TEXT, work_id TEXT, mapping_status TEXT);
        CREATE TABLE metric_snapshot (source TEXT, scope TEXT, name TEXT, mid TEXT, metric TEXT, value REAL,
            as_of TEXT, note TEXT);
        """
    )
    cur.executemany(
        "INSERT INTO source VALUES (?,?,?,?,?,?)",
        [(s["id"], s["label"], s["rows"], s["sha256"], s["as_of"], s["note"]) for s in sources],
    )
    cur.executemany(
        "INSERT INTO work VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                w["work_id"], w["base_name"], w["kind"], w["version_count"], w["on_shelf_count"],
                w["withdrawn_count"], w["program_count"], w["honored_count"], w["canonical_mid"],
                w["canonical_status"], w["preferred_mid"], w["preferred_name"], w["preferred_performers"],
                w["preferred_version_kind"], w["preferred_reason"], w["preferred_warning"],
                w["tour_title_count"], w["tour_occurrences"], w["measured_rows"], w["source_id"],
            )
            for w in works
        ],
    )
    cur.executemany(
        "INSERT INTO version VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                v["mid"], v["work_id"], v["name"], v["base_name"], v["performers"], v["status"],
                int(v["on_shelf"]), int(v["withdrawn"]), int(v["is_program"]), v["program_id"],
                v["honor"], int(v["honored"]), v["catalog_code"], v["version_kind"],
                None if v["playable"] is None else int(v["playable"]),
                json.dumps(v["public_index"], ensure_ascii=False),
                json.dumps(v["meta"], ensure_ascii=False),
                v["source_id"],
            )
            for v in versions
        ],
    )
    cur.executemany(
        "INSERT INTO program VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            (p["program_id"], p["mid"], p["title"], p["series"], p["episode_no"], p["part_no"],
             p["sub_series"], p["episode_title"], p["status"], p["source_id"])
            for p in program_rows
        ],
    )
    cur.executemany(
        "INSERT INTO variant_group VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            (g["group_id"], g["work_id"], g["base_name"], json.dumps(g["mids"], ensure_ascii=False),
             json.dumps(g["display_names"], ensure_ascii=False), g["count"], g["on_shelf_count"],
             g["withdrawn_count"], g["decision"], g["note"])
            for g in groups
        ],
    )
    cur.executemany(
        "INSERT INTO tour_song VALUES (?,?,?,?,?,?,?,?)",
        [
            (t["tour_song_id"], t["title"], t["canon"], t["show_count"],
             json.dumps(t["candidate_mids"], ensure_ascii=False), t["mapping_status"], t["work_id"], t["note"])
            for t in tour_songs
        ],
    )
    cur.executemany(
        "INSERT INTO measured VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (m["measurement_id"], m["song"], m["version"], m["layer"], m["album"], m["low_hz"],
             m["high_hz"], m["span_octaves"], m["verify_state"], m["low_status"], m["work_id"],
             m["mapping_status"])
            for m in measured
        ],
    )
    cur.executemany(
        "INSERT INTO metric_snapshot VALUES (?,?,?,?,?,?,?,?)",
        [(m["source"], m["scope"], m["name"], m["mid"], m["metric"], m["value"], m["as_of"], m["note"]) for m in metrics],
    )
    cur.executescript(
        """
        CREATE VIEW v_duoting AS
          SELECT * FROM version WHERE work_id = 'work:黎明前的黑暗' ORDER BY mid;
        CREATE VIEW v_work_counts AS
          SELECT kind, COUNT(*) AS works, SUM(version_count) AS versions FROM work GROUP BY kind;
        """
    )
    con.commit()
    con.close()

    # ---------- 摘要 ----------
    md = [
        "# Phase 0 歌曲版本账本 · 摘要",
        "",
        f"> 生成：{NOW}｜脚本：`project_b/build_song_registry.py`｜机读：`data/graph/song_registry.json`",
        "> 原则：mid 是版本身份，base_name 是作品身份；多版本不自动选 canonical。",
        "",
        "## 〇、三句话",
        "",
        f"- **版本账**：733 个 mid，161 个基名有多个版本；138 个声音节目、12 条宣传物料单独隔离；"
        f"work {len(works)} = {sum(1 for w in works if w['kind'] == 'song')} 歌"
        f"（361 指数追踪 + {archive_added} 巡演档案 + {live_added} 仅现场）+ 138 节目 + 12 物料。",
        "- **入口账**：每个 work 都有 `preferred_mid` + 理由；`canonical_mid` 永久留空。",
        f"- **现场账**：{len(tour_songs)} 个巡演标题，{sum(1 for t in tour_songs if t['mapping_status'] != 'unresolved')} 个有 xlsx mid；"
        f"mid 层 {len(tour_unresolved)} 个无 mid（archive/live_only），work 层 {summary['tour_work_unresolved']} 个待解。",
        "- **数字账**：`songs_meta` 的 peak 只有 44/297 与同 mid 大屏一致；不能当 per-mid 指标。",
        "",
        "## 一、总账",
        "",
        "| 项 | 数值 |",
        "|---|---:|",
    ]
    for k in [
        "xlsx_rows", "xlsx_unique_mids", "versions", "on_shelf", "withdrawn", "programs", "materials",
        "song_on_shelf", "song_withdrawn", "material_on_shelf", "material_withdrawn", "honors",
        "works_total", "song_works", "song_works_tracked", "song_works_archive", "song_works_live_only",
        "archive_only_full", "archive_not_in_tour",
        "program_works", "material_works", "variant_groups", "variant_groups_on_shelf",
        "preferred_filled", "preferred_multi", "preferred_honored", "preferred_indexed",
        "preferred_default", "preferred_warnings",
        "tour_titles", "tour_mapped", "tour_single", "tour_multi", "tour_unresolved",
        "tour_work_single", "tour_work_multi", "tour_work_medley", "tour_work_unresolved",
        "measured_rows", "measured_songs", "measured_blank_song_rows", "measured_studio_rows",
        "measured_low_band", "measured_invalid_582",
        "songs_meta_rows", "songs_meta_with_mid", "songs_meta_no_mid",
        "songs_meta_mid_overlap", "songs_meta_base_overlap",
        "songs_meta_norm_collisions", "songs_meta_simple_spelling_groups",
        "catalog_scan_rows", "catalog_scan_with_index", "show_count", "setlist_shows", "activity_dates",
    ]:
        md.append(f"| `{k}` | {summary[k]} |")
    md += [
        "",
        "## 二、《黎明前的黑暗》六个版本",
        "",
        "| mid | 名称 | 演唱者 | 状态 | 荣誉 | 可播 | 公开指数页 | preferred |",
        "|---|---|---|---|---:|---|---|---|",
    ]
    duo_work = work_by_id.get("work:黎明前的黑暗") or {}
    for v in sorted([v for v in versions if v["base_name"] == "黎明前的黑暗"], key=lambda z: z["mid"]):
        pi = v["public_index"] or {}
        md.append(
            "| `%s` | %s | %s | %s | %s | %s | %s | %s |"
            % (
                v["mid"], v["name"], v["performers"], v["status"],
                "" if v["honor"] is None else v["honor"],
                {True: "✅", False: "❌", None: "—"}[v["playable"]],
                ("%s / rank %s" % (pi.get("index"), pi.get("rank"))) if pi.get("has_index") else "—",
                "✅" if v["mid"] == duo_work.get("preferred_mid") else "",
            )
        )
    md += [
        "",
        f"> preferred：`{duo_work.get('preferred_mid')}`（{duo_work.get('preferred_reason')}）。"
        "`canonical_mid` 永久留空；页面取 preferred 时必须显示来源行。",
    ]
    md += [
        "",
        "## 三、同一首歌的多个口径数字（不是三个峰值）",
        "",
        "| 来源 | 口径 | 值 | 说明 |",
        "|---|---|---:|---|",
    ]
    for m in metrics:
        md.append(f"| `{m['source']}` | {m['scope']} | {m['value']} | {m['note']} |")
    md += [
        "",
        "## 四、songs_meta 的 peak 与同 mid 大屏值对照",
        "",
        "| 状态 | 条数 |",
        "|---|---:|",
    ]
    for k in ["exact", "different", "meta_gt_dash_zero", "null", "no_dashboard_row"]:
        md.append(f"| `{k}` | {peak_audit.get(k, 0)} |")
    md += [
        "",
        "## 五、待解清单",
        "",
        "| 类别 | 数量 |",
        "|---|---:|",
        f"| 巡演标题映射不到 xlsx | {len(tour_unresolved)} |",
        f"| songs_meta 无 mid | {len(meta_no_mid)} |",
        f"| songs_meta 不在 xlsx 基名 | {len(meta_not_in_xlsx)} |",
        f"| xlsx 基名不在 songs_meta | {len(xlsx_not_in_meta)} |",
        f"| 测量行映射不到 work | {len(measured_unresolved)} 首 |",
        "",
        "## 六、必须记住的口径",
        "",
    ]
    md += [f"- {c}" for c in caveats]
    md += [
        "",
        "## 七、SQLite",
        "",
        "`temp/phase0/phase0.db`（本地，不入 git）；视图 `v_duoting` 可直接看六个版本。",
        "",
    ]
    (GRAPH / "song_registry_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"[OK] {out_json} ({out_json.stat().st_size/1024:.0f} KB)")
    print(f"[OK] {GRAPH/'song_registry_summary.md'}")
    print(f"[OK] {db_path} ({db_path.stat().st_size/1024:.0f} KB)")
    print("[SUMMARY]", json.dumps(summary, ensure_ascii=False))

    # 钩子（2026-12-16）：phase0.db 是整库重写的，会丢 7 张扩展表
    # （person/venue/show/occurrence/talk/phrase/claim）→ 重建后立刻补回，
    # 不能靠人记。见 docs/修补钩子.md。
    try:
        import subprocess
        import sys
        _ext = Path(__file__).resolve().parent / "build_phase0_extensions.py"
        if _ext.exists():
            _r = subprocess.run([sys.executable, "-X", "utf8", str(_ext)])
            if _r.returncode != 0:
                print(f"[WARN] build_phase0_extensions.py 退出码 {_r.returncode}；扩展表可能缺失")
    except Exception as _e:
        print(f"[WARN] 扩展表补回失败: {_e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
