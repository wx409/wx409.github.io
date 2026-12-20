#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""口径审计（单一事实源一致性自检）——每次改数据后跑一次，防止「同一指标多个数」。

设计原则（第一性原理）：
  1. 所有计数必须从**单一事实源**派生：巡演歌单长表（xlsx）→ 场次；
     dashboard/dashboard_data.json → 追踪歌曲；各 manifest → 语义层规模。
  2. 同一指标只允许一个口径；凡「巡演场次」与「全站场次」必须成对出现。
  3. 本脚本只读不写，输出「期望值 vs 实际值」，差异即硬伤。

用法：
  python project_b/audit_caliber.py
  python project_b/audit_caliber.py --setlist <长表.xlsx>
退出码：0=全部一致；1=存在不一致（可用于 CI / 操作中心前置检查）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_SETLIST = r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"
TOUR_RE = re.compile(r"^(一巡|二巡|三巡|四巡|五巡|六巡)")

problems: list[str] = []
notes: list[str] = []


def ok(label: str, expect, actual) -> None:
    flag = "OK  " if expect == actual else "FAIL"
    line = f"[{flag}] {label}: 期望 {expect} / 实际 {actual}"
    print(line)
    if expect != actual:
        problems.append(line)


def info(label: str, value) -> None:
    notes.append(f"{label}: {value}")
    print(f"[info] {label}: {value}")


def truth_from_setlist(path: str) -> dict:
    """真值：有歌单场次（66）+ 曲目行（长表）+ 城市数。

    2026-12-13 裁定后，场次口径以 `data/setlists.json` 为准（含长表之外的
    2019-04-14 等 extra 场次）；长表只用于 `songs_rows` 交叉核对。
    """
    import pandas as pd
    from generate_tour_index import _clean_city

    songs_rows = None
    try:
        df = pd.read_excel(path, sheet_name="合并长表")
        df = df[df["曲目"].notna() & (df["曲目"].astype(str).str.strip() != "")].copy()
        songs_rows = int(len(df))
    except Exception:
        songs_rows = None

    try:
        st = json.loads((ROOT / "data" / "setlists.json").read_text(encoding="utf-8"))
        shows = st.get("setlists") or {}
        tour = sum(1 for v in shows.values() if TOUR_RE.match(str(v.get("tour", ""))))
        cities = {_clean_city(v.get("city", "")) for v in shows.values()}
        cities.discard("")
        return {
            "shows_total": int(len(shows)),
            "shows_tour": int(tour),
            "shows_other": int(len(shows) - tour),
            "cities": len(cities),
            "songs_rows": songs_rows,
        }
    except Exception:
        pass

    # 回退：长表（旧口径，仅当 setlists.json 不可读）
    df = pd.read_excel(path, sheet_name="合并长表")
    df = df[df["曲目"].notna() & (df["曲目"].astype(str).str.strip() != "")].copy()
    df["日期"] = pd.to_datetime(df["日期"]).dt.strftime("%Y-%m-%d")
    shows = df.groupby(["日期", "场次", "巡次"]).size().reset_index(name="n")
    tours = shows["巡次"].astype(str).str.extract(TOUR_RE)[0]
    tour_mask = tours.notna()
    cities = {_clean_city(s) for s in shows["场次"].astype(str)}
    cities.discard("")
    return {
        "shows_total": int(len(shows)),
        "shows_tour": int(tour_mask.sum()),
        "shows_other": int((~tour_mask).sum()),
        "cities": len(cities),
        "songs_rows": int(len(df)),
    }


def scan_stale_counts(t: dict) -> list[str]:
    """扫描站点文件里的「N 场」字面量，凡不在 {全站场次, 巡演场次} 且落在场次可疑区间的，报为陈旧口径。

    只扫对外可见/生成物（html/json/txt/md/py），跳过 .git、temp、备份文件。
    """
    good = {t["shows_total"], t["shows_tour"], t["shows_other"]}
    suspect = {"58", "59", "60", "61", "62", "63", "64", "65", "66", "67"}
    pat = re.compile(r"(\d{2})\s*场")
    # 模糊/陈旧的口径措辞（曾出现在首页：覆盖 50+ 城市、累计 60+ 场次）
    vague = re.compile(r"(50\+|60\+)\s*(城市|城|场次|场)")
    skip_dirs = {".git", "temp", "node_modules", "__pycache__", ".venv", "venv"}
    out = []
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for f in files:
            if not f.endswith((".html", ".json", ".txt", ".md", ".py", ".xml", ".js")):
                continue
            if ".bak" in f or f.endswith(".utf8"):
                continue
            p = Path(root) / f
            if p.resolve() == Path(__file__).resolve():
                continue
            try:
                s = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for m in pat.finditer(s):
                n = int(m.group(1))
                if n in suspect and n not in good:
                    rel = p.relative_to(ROOT)
                    ctx = s[max(0, m.start() - 30): m.end() + 30].replace("\n", " ")
                    out.append(f"陈旧场次口径 {n} 场 @ {rel} … {ctx.strip()} …")
            for m in vague.finditer(s):
                rel = p.relative_to(ROOT)
                ctx = s[max(0, m.start() - 30): m.end() + 30].replace("\n", " ")
                out.append(f"模糊场次口径「{m.group(0)}」 @ {rel} … {ctx.strip()} …（改用口径登记表的准确数字）")
    # 同一文件同一数字只报一次
    seen, uniq = set(), []
    for x in out:
        if x in seen:
            continue
        seen.add(x)
        uniq.append(x)
    return uniq[:40]


def main() -> None:
    ap = argparse.ArgumentParser(description="口径审计：单一事实源一致性自检")
    ap.add_argument("--setlist", default=DEFAULT_SETLIST)
    args = ap.parse_args()

    print("=" * 68)
    print("口径审计 · 单一事实源一致性自检")
    print("=" * 68)
    t = truth_from_setlist(args.setlist)
    print(f"真值（长表 {Path(args.setlist).name}）：全站 {t['shows_total']} 场 = "
          f"巡演 {t['shows_tour']} 场 + 签唱会等 {t['shows_other']} 场；城市 {t['cities']}")
    print("-" * 68)

    # ---- 1) data/cities.json ----
    cj = json.loads((ROOT / "data" / "cities.json").read_text(encoding="utf-8"))
    rows = [s for node in cj.get("cities", {}).values() for s in node.get("shows", [])]
    uniq = {s["date"] for s in rows}
    ok("cities.json 行数 = 全站场次", t["shows_total"], len(rows))
    ok("cities.json 唯一日期 = 全站场次（无重复行）", t["shows_total"], len(uniq))
    ok("cities.json show_count 字段", t["shows_total"], cj.get("show_count"))
    ok("cities.json city_count 字段", t["cities"], cj.get("city_count"))

    # ---- 2) data/setlists.json ----
    sj = json.loads((ROOT / "data" / "setlists.json").read_text(encoding="utf-8"))
    ok("setlists.json 场次键数", t["shows_total"], len(sj.get("setlists", {})))
    ok("setlists.json show_count 字段", t["shows_total"], sj.get("show_count"))
    missing = uniq - set(sj.get("setlists", {}))
    if missing:
        problems.append(f"[FAIL] setlists.json 缺场次: {sorted(missing)}")
        print(f"[FAIL] setlists.json 缺场次: {sorted(missing)}")

    # ---- 3) entity_index.json ----
    ej = json.loads((ROOT / "entity_index.json").read_text(encoding="utf-8"))
    ei_dates = set()
    for node in ej.get("songs", {}).values():
        for lv in node.get("live", []) or []:
            if lv.get("date"):
                ei_dates.add(lv["date"])
    ok("entity_index.json 场次日期数", t["shows_total"], len(ei_dates))

    # ---- 3b) 知识库关系层（kb/relations.json）：场次实体必须与真值一致 ----
    rel_path = ROOT / "data" / "kb" / "relations.json"
    if rel_path.exists():
        rel = json.loads(rel_path.read_text(encoding="utf-8"))
        show_ids = {r.get("target") for r in rel
                    if isinstance(r, dict) and str(r.get("target", "")).startswith("show:")}
        ok("kb/relations.json show: 实体数", t["shows_total"], len(show_ids))
        in_city = sum(1 for r in rel if isinstance(r, dict) and r.get("type") == "in_city")
        ok("kb/relations.json in_city 关系数", t["shows_total"], in_city)

    # ---- 4) story.html 口径成对 ----
    sp = ROOT / "story.html"
    if sp.exists():
        h = sp.read_text(encoding="utf-8")
        ok("story.html 含巡演场次（59）", True, f"{t['shows_tour']} 场" in h)
        ok("story.html 含全站场次（%s）" % t["shows_total"], True, f"{t['shows_total']} 场" in h)
        ok("story.html 无陈旧 60 场口径", True, "60 场" not in h)
        if int(t["shows_total"]) != 65:
            ok("story.html 无陈旧 65 场口径", True, "65 场" not in h)

    # ---- 5) llms.txt 计数（由 generate_llms.py 从 manifest 派生）----
    lp = ROOT / "llms.txt"
    cal = ROOT / "data" / "calibers.json"
    cal_map = {}
    if cal.exists():
        cal_map = {x["id"]: x["value"] for x in json.loads(cal.read_text(encoding="utf-8")).get("calibers", [])}
    if lp.exists():
        llms = lp.read_text(encoding="utf-8")
        # 场次口径必须成对出现：巡演 59 场 + 全站 64 场（旧实现只抓第一个"N 场"，
        # 一旦正文先出现巡演场次就误报，这里改为显式成对校验）
        ok("llms.txt 含六轮巡演场次", True, (f"{t['shows_tour']} 场" in llms) or (f"{t['shows_tour']}场" in llms))
        ok("llms.txt 含全站场次", True, (f"{t['shows_total']} 场" in llms) or (f"{t['shows_total']}场" in llms))
        # llms.txt 的知识库计数必须与口径登记表一致（同一数据、两处展示）
        pairs = [("事实层", "kb_facts"), ("实体层", "kb_entities"), ("关系层", "kb_relations"),
                 ("语义索引", "semantic_docs"), ("问答", "qa_pairs")]
        for label, cid in pairs:
            if cid not in cal_map or cal_map[cid] is None:
                continue
            # 在 llms.txt 中找包含该标签且带数字的片段
            seg = ""
            for line in llms.splitlines():
                if label in line:
                    seg = line
                    break
            nums = [int(x) for x in re.findall(r"(\d{3,6})", seg)]
            if nums:
                ok(f"llms.txt {label} 与口径登记表一致", cal_map[cid], cal_map[cid] if cal_map[cid] in nums else f"未出现（{nums[:4]}）")

    # ---- 6) 语义层 / 知识库规模（信息项，便于跨页核对）----
    for rel, keys in [
        ("kb/manifest.json", ("facts", "entities", "relations")),
        ("semantic/manifest.json", ("events", "phases", "themes")),
    ]:
        p = ROOT / rel
        if p.exists():
            j = json.loads(p.read_text(encoding="utf-8"))
            info(rel, {k: j.get(k) for k in keys if k in j})

    dd = ROOT / "dashboard" / "dashboard_data.json"
    if dd.exists():
        d = json.loads(dd.read_text(encoding="utf-8"))
        info("dashboard 追踪歌曲", d.get("total_songs"))
        info("dashboard 链接数", d.get("tracked_links"))

    # ---- 7) 数据契约：关键 JSON 的必备字段（防生成器改坏结构）----
    contracts = {
        "data/cities.json": ["generated_at", "city_count", "show_count", "cities"],
        "data/setlists.json": ["generated_at", "show_count", "setlists"],
        "data/calibers.json": ["generated_at", "count", "calibers"],
        "data/kb/manifest.json": ["facts", "relations", "entities_by_type"],
        "entity_index.json": ["generated_at", "song_count", "songs"],
        "dashboard/dashboard_data.json": ["total_songs", "tracked_links", "detail_songs"],
    }
    for rel, keys in contracts.items():
        p = ROOT / rel
        if not p.exists():
            problems.append(f"[FAIL] 数据契约缺失文件: {rel}")
            print(f"[FAIL] 数据契约缺失文件: {rel}")
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            problems.append(f"[FAIL] 数据契约无法解析 {rel}: {e}")
            print(f"[FAIL] 数据契约无法解析 {rel}: {e}")
            continue
        missing = [k for k in keys if not isinstance(obj, dict) or k not in obj]
        ok(f"数据契约 {rel} 必备字段", True, not missing)
        if missing:
            print(f"        缺字段: {missing}")

    # ---- 8) 全站扫描：陈旧场次字面量（59/60/65 等）----
    stale = scan_stale_counts(t)
    if stale:
        for s in stale:
            problems.append(s)
            print(f"[FAIL] {s}")
    else:
        ok("全站无陈旧场次字面量（59/60/65 场）", True, True)

    # ---- 9) 分享图版本指纹：图片承载事实，陈旧图片不会被 HTML 审计发现 ----
    fp_path = ROOT / "assets" / "voice" / "acoustic_id_card.fingerprint.json"
    png_path = ROOT / "assets" / "voice" / "acoustic_id_card.png"
    alb_path = ROOT / "data" / "archive_vocal_albums.json"
    if fp_path.exists() and alb_path.exists() and png_path.exists():
        import hashlib
        fp = json.loads(fp_path.read_text(encoding="utf-8"))
        alb = json.loads(alb_path.read_text(encoding="utf-8"))
        rn = fp.get("rendered_numbers") or {}
        sm = alb["summary"]
        expect = {
            "songs": sm["songs"],
            "lowest_note": sm["lowest"]["note"],
            "lowest_hz": sm["lowest"]["hz"],
            "lowest_song": sm["lowest"]["song"],
            "highest_note": sm["highest"]["note"],
            "highest_hz": sm["highest"]["hz"],
            "highest_song": sm["highest"]["song"],
            "span_median_octaves": round(sm["span_median_octaves"], 2),
            "b1_songs": sum(1 for x in alb["songs"] if str(x.get("low") or "").startswith("B1")),
        }
        for k, v in expect.items():
            ok(f"分享图指纹 {k}", v, rn.get(k))
        sha = hashlib.sha256(png_path.read_bytes()).hexdigest()
        ok("分享图与指纹 sha256 一致", fp.get("png_sha256"), sha)
    else:
        problems.append("[FAIL] 分享图指纹缺失（跑 音域分析/生成声学身份证.py 生成）")
        print("[FAIL] 分享图指纹缺失（跑 音域分析/生成声学身份证.py 生成）")

    # ---- 10) 页面引用资产存在性（本地仓库级：图片断链必须在本轮内发现）----
    for page in ("voice.html", "stage.html", "index.html"):
        pp = ROOT / page
        if not pp.exists():
            continue
        text = pp.read_text(encoding="utf-8")
        refs = set(re.findall(r'<img[^>]+src="([^"]+)"', text))
        for m in re.finditer(r'<meta[^>]+(?:property|name)="og:image"[^>]*>', text):
            mm = re.search(r'content="([^"]+)"', m.group(0))
            if mm:
                refs.add(mm.group(1))
        for u in sorted(refs):
            if u.startswith("http"):
                if "wx409.github.io/" not in u:
                    continue          # 站外图不检查
                rel = u.split("wx409.github.io/", 1)[1]
            else:
                rel = u.lstrip("/")
            rel = rel.split("?")[0].split("#")[0]
            ok(f"{page} 引用资产存在 {rel}", True, (ROOT / rel).exists())

    # ---------- 声学值防回退守卫（2026-09-15）----------
    # 为什么需要：archive_vocal_albums.json 由 批量专辑音域.py 的重算结果派生，
    # 而该重算**非确定性**（回望《无人岛上》三次跑出 D#2 77.9 / D2 74.2 / D2 75.4）。
    # 人工复核结论若只存在于派生产物里，跑一次重算就会**静默回退**。
    # 因此这里对**已在生成器输入层锁定（PIN / MANUAL_REVIEW）的关键值**做硬校验：
    # 一旦站点值与锁定值不符，立即 FAIL —— 让回退必须被人看见，而不是悄悄上线。
    try:
        _alb = json.loads((ROOT / "data" / "archive_vocal_albums.json").read_text(encoding="utf-8"))
        _rows = {a.get("album"): a for a in (_alb.get("albums") or [])}
        _songs = {(s.get("album"), s.get("title")): s for s in (_alb.get("songs") or [])}
        # (取值, 期望, 说明)：albums 汇总行只有音名；Hz 在 songs 行上
        for _got, _exp, _why in (
            ((_rows.get("回望") or {}).get("low"), "D2",
             "《无人岛上》最低音名（PIN 于 生成专辑音域报告.py；重测谐波列 1f0 最强）"),
            ((_songs.get(("回望", "无人岛上")) or {}).get("low_hz"), 75.4,
             "《无人岛上》最低音 Hz（锁定 75.4；曾漂移 D#2 77.9 / D2 74.2）"),
        ):
            if isinstance(_exp, float) and isinstance(_got, (int, float)):
                _same = abs(float(_got) - _exp) < 0.05
            else:
                _same = _got == _exp
            ok(f"声学防回退 {_exp}", True, _same)
            if not _same:
                problems.append(f"[FAIL] 声学值回退: 期望 {_exp} / 实际 {_got}｜{_why}")
                print(f"[FAIL] 声学值回退: 期望 {_exp} / 实际 {_got}｜{_why}")
    except Exception as _e:
        problems.append(f"[FAIL] 声学防回退检查无法执行: {type(_e).__name__}: {_e}")
        print(f"[FAIL] 声学防回退检查无法执行: {type(_e).__name__}: {_e}")

    # ---------- P4-1 统计旧值当前化守卫 ----------
    # 已知旧 p 值只允许留在 data/statistical_value_history.json / statistical_errata.json / docs；
    # 公开页面、生成器与 llms 不得再把旧样本版本的 p 值当当前值。
    try:
        _sc = json.loads((ROOT / "data" / "statistical_claims.json").read_text(encoding="utf-8"))
        _claim = next(c for c in _sc["claims"] if c["id"] == "STATS-ARCHIVE-LOW-STABLE-001")
        _pa = f"{_claim['statistics']['p_all']:.4f}"
        _ps = f"{_claim['statistics']['p_solo']:.4f}"
        _cal = {x["id"]: x["value"] for x in json.loads((ROOT / "data" / "calibers.json").read_text(encoding="utf-8"))["calibers"]}
        ok("统计主记录 p_all", float(_pa), round(float(_cal.get("pairing_p_full", -1)), 4))
        ok("统计主记录 p_solo", float(_ps), round(float(_cal.get("pairing_p_solo_only", -1)), 4))
        _old = ("0.1975", "0.1973", "0.1834", "0.2131", "0.9906", "0.9641", "0.2675", "0.2495")
        _check_files = ["index.html", "research.html", "why.html", "stage.html", "vocal.html", "voice.html", "ammo.html", "llms.txt", "share/index.html", "series-chenxiang.html", "singing.html"]
        _stale = []
        for _rel in _check_files:
            _pp = ROOT / _rel
            if _pp.exists():
                _txt = _pp.read_text(encoding="utf-8", errors="ignore")
                if any(_o in _txt for _o in _old) or re.search(r"p(?:p_all|p_solo)?\s*=\s*0\.197(?!\d)", _txt):
                    _stale.append(_rel)
        ok("公开关键页无已知旧 p 值", True, not _stale)
        if _stale:
            problems.append(f"[FAIL] 公开关键页残留旧 p 值: {_stale}")
            print(f"[FAIL] 公开关键页残留旧 p 值: {_stale}")
    except Exception as _e:
        problems.append(f"[FAIL] 统计旧值守卫无法执行: {type(_e).__name__}: {_e}")
        print(f"[FAIL] 统计旧值守卫无法执行: {type(_e).__name__}: {_e}")

    print("-" * 68)
    if problems:
        print(f"结论：发现 {len(problems)} 处口径不一致 —— 必须修，禁止对外引用。")
        sys.exit(1)
    print("结论：全部一致（单一事实源闭环）。")
    sys.exit(0)


if __name__ == "__main__":
    main()
