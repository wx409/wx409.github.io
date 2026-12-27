#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成歌曲元数据增强 data/songs_meta.json —— 歌词片段 / 专辑 / 发行 / 类型 / 试听链接。

数据源（全部合法元数据，不包含音频文件）：
- dashboard/dashboard_data.json  detail_songs: name/attr/release/latest/mean30/peak
- tavern/lyrics_fragments.json  歌曲名 -> {fragments:[{text,moods,source}]}
- entity_index.json             discography（专辑关联）
- 巡演歌单长表（经 setlists.json） 每首歌演唱场次数

用法：python project_b/build_songs_meta.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from operational_raw import raw_path
DASH = raw_path("dashboard", ROOT)
LYRICS = ROOT / "tavern" / "lyrics_fragments.json"
ENTITY = ROOT / "entity_index.json"
SETLISTS = ROOT / "data" / "setlists.json"
OUT = ROOT / "data" / "songs_meta.json"


def norm(s: str) -> str:
    import unicodedata
    import re
    s = str(s or "").replace("《", "").replace("》", "")
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\s+", "", s)


def main() -> None:
    dash = json.loads(DASH.read_text(encoding="utf-8"))
    lyrics = json.loads(LYRICS.read_text(encoding="utf-8"))
    entity = json.loads(ENTITY.read_text(encoding="utf-8"))["songs"]
    setlists = json.loads(SETLISTS.read_text(encoding="utf-8"))["setlists"]

    # 1. 主源：entity_index（433 首全量，含 dashboard 指标）
    meta = {}
    # uid 映射：dashboard song_index（325 首全量 uid）→ 歌曲名
    mid_by_name = {}
    for s in dash.get("song_index", []) or []:
        if s.get("name") and s.get("uid"):
            mid_by_name[norm(s["name"])] = s["uid"]
    for name, en in entity.items():
        dash_info = en.get("dashboard") or {}
        meta[norm(name)] = {
            "name": name,
            "attr": dash_info.get("attr"),
            "release": dash_info.get("release") or "-",
            "latest": dash_info.get("latest"),
            "mean30": dash_info.get("mean30"),
            "peak": dash_info.get("peak"),
            "lyric_frags": [],
            "album": (en.get("discography") or {}).get("album"),
            "show_count": len(en.get("live", [])),
            "cities": sorted({lv.get("city") for lv in en.get("live", []) if lv.get("city")}),
            "mid": mid_by_name.get(norm(name)),   # 试听用 songmid（可能为 null）
        }
        # live 场次精确化：用 entity 的 live 列表（含场馆）
        meta[norm(name)]["live"] = [
            {"date": lv.get("date"), "city": lv.get("city"), "venue": lv.get("venue")}
            for lv in en.get("live", [])
        ]

    # 2. 歌词片段补充（核心合规：不再写入完整歌词，仅保留 1-2 句引用片段 + 关键词）
    #    安全审查要求：完整歌词（songs_meta.lyrics 全文 + fetch_lyrics 抓取）是版权高危。
    #    本生成器改为：只存 lyric_frags（多段短引用片段，来自 tavern/lyrics_fragments.json 的合理引文）
    #    + lyric_tags（关键词）；不存连续歌词全文。
    for name, node in lyrics.items():
        if name == "_meta":
            continue
        n = norm(name)
        if n not in meta:
            meta[n] = {"name": name, "attr": None, "release": "-", "latest": None,
                       "mean30": None, "peak": None, "lyric_frags": [], "album": None,
                       "show_count": 0, "cities": [], "live": [], "mid": None}
        frags = node.get("fragments", [])
        # 只保留合理引用片段（不拼接成完整歌词）
        meta[n]["lyric_frags"] = [{"text": f.get("text", ""), "moods": f.get("moods", [])}
                                  for f in frags if len(f.get("text", "")) <= 80]
        # 关键词标签（从片段摘要提取，避免存连续全文）
        _tags = []
        for f in frags[:4]:
            for _w in re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", f.get("text", "")):
                _w = _w.lower()
                if _w not in _tags:
                    _tags.append(_w)
        meta[n]["lyric_tags"] = _tags[:6]
        # 定位句（首段片段，≤60字，合理引用）
        if frags:
            meta[n]["lyric_snippet"] = frags[0].get("text", "")[:60]

    # (原第3步「歌词只增不减从旧 songs_meta 保留完整歌词」已删除——正是它把 fetch_lyrics
    #   抓取的完整歌词回流进 songs_meta，是版权高危源头。合规要求不再保留完整歌词。)

    # 3.5 小酒馆音频条目合并（tavern_audio.json）：防止重跑后营业预告等条目丢失
    tavern_path = ROOT / "data" / "tavern_audio.json"
    if tavern_path.exists():
        try:
            tj = json.loads(tavern_path.read_text(encoding="utf-8"))
            for it in tj.get("items", []):
                nm = it.get("name")
                if not nm:
                    continue
                n = norm(nm)
                if n in meta:
                    if not meta[n].get("mid") and it.get("mid"):
                        meta[n]["mid"] = "L:" + it["mid"]
                    meta[n]["album"] = meta[n].get("album") or (it.get("album") or "日木斤深夜小酒馆")
                    meta[n]["attr"] = meta[n].get("attr") or "小酒馆音频"
                else:
                    meta[n] = {"name": nm, "attr": "小酒馆音频", "release": "-", "latest": None,
                               "mean30": None, "peak": None, "lyric_frags": [], "album": "日木斤深夜小酒馆",
                               "show_count": 0, "cities": [], "live": [],
                               "mid": ("L:" + it["mid"]) if it.get("mid") else None}
        except Exception:
            pass

    # 3.6 保留旧文件中 entity 之外的新条目（watch_releases --apply 自动入库的新歌）
    #     有 mid 的条目视为有效档案（来自 QQ 歌手页 diff），重建时不丢失
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8")).get("songs", {})
            for k, v in old.items():
                if k not in meta and v.get("mid"):
                    meta[k] = v
        except Exception:
            pass

    # 4. 输出：剔除无任何信息的空壳（仅歌词条目也可能有价值，保留全部）
    out = {k: v for k, v in meta.items() if v["name"]}
    out = dict(sorted(out.items(), key=lambda kv: kv[1]["name"]))

    # QQ 004ZfaYl39yo55, NetEase 520464862 and Kugou e3542e9897f53ba580170203e73b3daf
    # agree on the album. Do not apply to the other same-title recording.
    for recording in out.values():
        if recording.get("mid") in ("L:004ZfaYl39yo55","004ZfaYl39yo55") and recording["name"] == "晚风暖暖":
            recording.update(album="重游往昔", release="2017-11-27", attr="专辑")

    # 4.5 peak 审计（2026-12-13 裁定）：错配立即停显；原值保留在 peak_original
    dash_idx = {x.get("uid"): x for x in (dash.get("song_index") or []) if isinstance(x, dict)}
    peak_counts = {"ok": 0, "mismatch": 0, "null": 0, "unverifiable": 0}
    for rec in out.values():
        raw = rec.get("peak_original", rec.get("peak"))
        mid = str(rec.get("mid") or "").strip()
        mid = mid[2:] if mid[:2] in ("L:", "N:") else mid
        if not mid:
            audit = "unverifiable"
        else:
            row = dash_idx.get(f"L:{mid}")
            dp = (row or {}).get("peak")
            if row is None:
                audit = "unverifiable"
            elif raw is None or dp is None:
                audit = "null"
            elif abs(float(raw) - float(dp)) < 1e-6:
                audit = "ok"
            else:
                audit = "mismatch"
        rec["peak_original"] = raw
        rec["peak"] = raw if audit == "ok" else None
        rec["peak_audit"] = audit
        rec["peak_display"] = audit == "ok"
        rec["peak_scope"] = "name_level"
        peak_counts[audit] += 1

    import datetime
    result = {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "song_count": len(out),
        "peak_audit_summary": {
            "rule": "ok 保留；mismatch 立即停显；null 保持 null；unverifiable 停显",
            "counts": peak_counts,
            "note": "原值在 peak_original；peak 已置 null 的不得直接引用",
        },
        "songs": out,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    with_lyrics = sum(1 for v in out.values() if v.get("lyric_frags") or v.get("lyric_tags"))
    with_album = sum(1 for v in out.values() if v["album"])
    with_shows = sum(1 for v in out.values() if v.get("live"))
    print(f"[OK] 已生成 -> {OUT}")
    print(f"  歌曲: {len(out)} | 有歌词片段/标签: {with_lyrics} | 有专辑: {with_album} | 有演唱记录: {with_shows}")


if __name__ == "__main__":
    main()
