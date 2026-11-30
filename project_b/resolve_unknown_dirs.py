#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""resolve_unknown_dirs.py —— 把「日期未知 / 城市未知 / 未标注」的文件归位

证据优先级（都要经过长表交叉验证）：
  A 路径/文件名里的完整日期（YYYYMMDD、或 6 位 yymmdd，如 191201 / 200102）
  B 路径里的城市 + 文件名里的曲目 → 该城市若只有一场唱过这首，则唯一定位
  C 只有曲目 → 全库若只有一场唱过，则唯一定位
  D 都定不了 → 保持原状，写入报告

同时处理：
  - 目标目录同名文件：完全一致的进回收站；不同则加后缀保留
  - 更新 最优音频清单.xlsx 的 巡次/日期/城市/目标路径

用法：
  python -X utf8 project_b/resolve_unknown_dirs.py --dry-run
  python -X utf8 project_b/resolve_unknown_dirs.py --apply
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
REC = Path(r"F:\wx_cold\_recycled") / f"dedupe_{datetime.now():%Y%m%d}"
SETLIST = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")

NONTOUR = ("音乐节", "颁奖", "盛典", "生日会", "凯旋", "座谈", "嘉宾", "晚会",
           "春晚", "发布会", "商演", "见面会", "发布会", "首映", "路演", "直播")
SKIP_DIRS = ("_非巡演", "_自录待完善")

CITY_ALIAS = {"上海（首场）": "上海", "上海（加场）": "上海", "上海（跨年）": "上海",
              "杭州（返场·金沙湖）": "杭州", "长沙（元旦）": "长沙", "北京（收官）": "北京"}


def norm(s: str) -> str:
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/？！!?_.]+", "", str(s or "")).lower()


def base_song(name: str) -> str:
    s = re.sub(r"^\[[^\]]+\]", "", name)
    s = re.sub(r"^\d+[\.\s、_]*", "", s)
    return norm(s)


def load_shows():
    from openpyxl import load_workbook
    wb = load_workbook(SETLIST, read_only=True, data_only=True)
    ws = wb["合并长表"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c or "") for c in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    shows = defaultdict(lambda: {"songs": set(), "tour": "", "city": "", "date": ""})
    for r in rows[1:]:
        d = re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8]
        if not d:
            continue
        city = str(r[idx["场次"]] or "").split("（")[0]
        tour = str(r[idx["巡次"]] or "")[:2]
        if "签唱会" in str(r[idx["巡次"]] or "") or "分享会" in str(r[idx["巡次"]] or ""):
            tour = "签唱会"
        key = (tour, d, city)
        shows[key]["tour"] = tour
        shows[key]["date"] = d
        shows[key]["city"] = city
        song = norm(r[idx["曲目"]] or "")
        if song:
            shows[key]["songs"].add(song)
    return dict(shows)


_BV_CACHE = {}


def bv_pubdate(text: str) -> str:
    """从文本里找 BV 号，查投稿日期——判断演出日期最硬的外部证据。"""
    m = re.search(r"(BV[0-9A-Za-z]{10})", str(text or ""))
    if not m:
        return ""
    bv = m.group(1)
    if bv in _BV_CACHE:
        return _BV_CACHE[bv]
    out = ""
    try:
        import json as _j
        import urllib.request as _u
        h = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}
        req = _u.Request("https://api.bilibili.com/x/web-interface/view?bvid=" + bv, headers=h)
        d = _j.loads(_u.urlopen(req, timeout=20).read().decode("utf-8", "ignore"))
        ts = ((d.get("data") or {}).get("pubdate")) or 0
        if ts:
            from datetime import datetime as _dt
            out = _dt.fromtimestamp(ts).strftime("%Y%m%d")
    except Exception:
        out = ""
    _BV_CACHE[bv] = out
    return out


def _valid_date(d8: str) -> bool:
    try:
        from datetime import datetime as _dt
        _dt.strptime(d8, "%Y%m%d")
        return 1990 <= int(d8[:4]) <= 2030
    except Exception:
        return False


def guess_date(text: str) -> str:
    """从文本里找日期：20241221 / 2024-12-21 / 24.12.21 / 241221 都认。"""
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if m and _valid_date(m.group(0)):
        return m.group(0)
    m = re.search(r"(20\d{2})[.\-/年](\d{1,2})[.\-/月](\d{1,2})", text)
    if m:
        cand = f"{m.group(1)}{int(m.group(2)):02d}{int(m.group(3)):02d}"
        if _valid_date(cand):
            return cand
    m = re.search(r"(?<!\d)(\d{2})[.\-/](\d{2})[.\-/](\d{2})(?!\d)", text)
    if m and 19 <= int(m.group(1)) <= 26:
        cand = "20" + f"{int(m.group(1)):02d}{int(m.group(2)):02d}{int(m.group(3)):02d}"
        if _valid_date(cand):
            return cand
    m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)", text)
    if m and 19 <= int(m.group(1)) <= 26:
        cand = "20" + m.group(0)
        if _valid_date(cand):
            return cand
    return ""


TOUR_RANGE = [("一巡", 20190101, 20200131), ("二巡", 20200901, 20210331),
              ("三巡", 20210601, 20230630), ("四巡", 20231001, 20240630),
              ("五巡", 20240901, 20260228), ("六巡", 20260401, 20261231)]


def tour_of_date(d8: str, shows) -> str:
    for (t, d, c) in shows:
        if d == d8:
            return t
    for t, lo, hi in TOUR_RANGE:
        if lo <= int(d8) <= hi:
            return t
    return ""


def md5(p: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    apply = args.apply and not args.dry_run

    shows = load_shows()
    by_date = defaultdict(list)
    by_city = defaultdict(list)
    by_song = defaultdict(list)
    for k, v in shows.items():
        by_date[v["date"]].append(k)
        by_city[v["city"]].append(k)
        for s in v["songs"]:
            by_song[s].append(k)

    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    row_by_path = {}
    for row in ws.iter_rows(min_row=2):
        tp = str(row[idx["目标路径"]].value or "")
        if tp:
            row_by_path[tp] = row

    targets = [p for p in AUD.rglob("*") if p.is_file() and ("未知" in str(p) or "未标注" in str(p))]
    plan, unresolved = [], []
    for p in sorted(targets, key=lambda x: str(x)):
        rel = str(p.relative_to(AUD))
        if any(rel.startswith(s) for s in SKIP_DIRS):
            continue
        name = p.name
        text = rel + " " + name
        row0 = row_by_path.get(str(p))
        if row0 is not None:
            raw = str(row0[idx["原始路径"]].value or "")
            note0 = str(row0[idx["备注"]].value or "") if "备注" in idx else ""
            text = text + " " + raw + " " + note0
        d8 = guess_date(text)
        if row0 is not None and not d8:
            d0 = re.sub(r"\D", "", str(row0[idx["日期"]].value or ""))[:8]
            # 只信「长表里真有的日期」；否则那多半是投稿日，不是演出日
            if len(d0) == 8 and (any(k[1] == d0 for k in shows) or d0 in ("20261012", "20261014")):
                d8 = d0
        city = ""
        for c in ["北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆",
                  "长沙", "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨",
                  "海口", "珠海", "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南",
                  "福州", "南昌", "贵阳", "兰州", "大连", "莫斯科"]:
            if c in rel:
                city = c
                break
        tour_hint = ""
        for tt in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会"):
            if rel.startswith(tt) or (tt + "·") in text or ("王晰" + tt) in text:
                tour_hint = tt
                break
        if not tour_hint:
            m = re.search(r"(一巡|二巡|三巡|四巡|五巡|六巡)", text)
            if m:
                tour_hint = m.group(1)
        nontour = any(w in text for w in NONTOUR)
        why, key = "", None

        if d8:
            cands = by_date.get(d8, [])
            if city:
                cands = [k for k in cands if k[2] == city] or cands
            if cands and not nontour:
                key, why = cands[0], f"日期 {d8}"
            elif not cands:
                city = city or "城市未知"
                tt = tour_of_date(d8, shows)
                if tt and not nontour:
                    plan.append({"src": p, "dst": AUD / tt / f"{d8}_{city}" / name,
                                 "tour": tt, "date": d8, "city": city,
                                 "why": f"日期 {d8} 推断巡次 {tt}"})
                else:
                    plan.append({"src": p, "dst": AUD / "未标注" / f"{d8}_{city}" / name,
                                 "tour": "未标注", "date": d8, "city": city,
                                 "why": "日期明确但长表无此场"})
                continue
            else:
                city = city or "城市未知"
                dst_dir = AUD / "未标注" / f"{d8}_{city}"
                plan.append({"src": p, "dst": dst_dir / name, "tour": "未标注",
                             "date": d8, "city": city, "why": "非巡演活动"})
                continue
        elif city and city in by_city and not nontour:
            if re.search(r"上半场|下半场|全场|整场|全程", name):
                cands = [k for k in by_city[city] if (not tour_hint or k[0] == tour_hint)]
                if len(cands) > 1:
                    if "首场" in text:
                        cands = sorted(cands, key=lambda k: k[1])[:1]
                    elif "返场" in text or "加场" in text:
                        cands = sorted(cands, key=lambda k: k[1])[-1:]
                if len(cands) == 1:
                    key, why = cands[0], f"整场文件 + 城市唯一定位（{city}）"
                    tour, d, c = key
                    plan.append({"src": p, "dst": AUD / tour / f"{d}_{c}" / name,
                                 "tour": tour, "date": d, "city": c, "why": why})
                    continue
            song = base_song(name)
            cands = [k for k in by_city[city]
                     if (not tour_hint or k[0] == tour_hint)
                     and song and any(song in s or s in song for s in shows[k]["songs"])]
            if len(cands) == 1:
                key, why = cands[0], f"城市+曲目唯一定位（{city}）"
        if key is None:
            if not d8:
                song = base_song(name)
                if song:
                    cands = by_song.get(song, [])
                    if len(cands) == 1 and not nontour:
                        key, why = cands[0], "全库曲目唯一定位"
        if key is None:
            pub = bv_pubdate(text)
            if pub:
                cands = [k for k in shows if (not tour_hint or k[0] == tour_hint)
                         and (not city or k[2] == city)]
                if cands:
                    best = min(cands, key=lambda k: abs((int(k[1]) if k[1].isdigit() else 0) - int(pub)))
                    if abs((int(best[1]) if best[1].isdigit() else 0) - int(pub)) <= 60:
                        key, why = best, "BV 投稿 " + pub + " → 最近场次"
        if key is None:
            unresolved.append({"file": rel, "reason": "无法唯一定位"})
            continue
        tour, d, c = key
        dst_dir = AUD / tour / f"{d}_{c}"
        plan.append({"src": p, "dst": dst_dir / name, "tour": tour,
                     "date": d, "city": c, "why": why})

    print(f"待归位 {len(plan)} 条；无法定位 {len(unresolved)} 条")
    for x in plan[:12]:
        print(f"  {x['src'].name[:44]:46} → {x['tour']}\\{x['date']}_{x['city']}  [{x['why']}]")
    if unresolved:
        print("无法定位（前 8）：")
        for u in unresolved[:8]:
            print("  ", u["file"][:80])

    if not apply:
        print("\n[dry-run] 未改动任何文件；加 --apply 执行")
        return 0

    moved = dedup = 0
    for x in plan:
        src, dst = x["src"], x["dst"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            try:
                if md5(src) == md5(dst):
                    REC.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(REC / src.name))
                    dedup += 1
                    continue
            except Exception:
                pass
            dst = dst.with_name(dst.stem + "_dup" + dst.suffix)
        shutil.move(str(src), str(dst))
        moved += 1
        row = row_by_path.get(str(src))
        if row is not None:
            row[idx["巡次"]].value = x["tour"]
            row[idx["日期"]].value = x["date"]
            row[idx["城市"]].value = x["city"]
            row[idx["目标路径"]].value = str(dst)
    wb.save(ROOT / "data" / "最优音频清单.xlsx")
    (ROOT / "data" / "未知归位报告.json").write_text(
        json.dumps({"moved": moved, "dedup": dedup, "unresolved": unresolved,
                    "plan": [{"src": str(x["src"]), "dst": str(x["dst"]), "why": x["why"]} for x in plan]},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已移动 {moved} 条，去重 {dedup} 条；报告 data/未知归位报告.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
