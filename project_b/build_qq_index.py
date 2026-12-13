#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_qq_index.py —— 从本地全量指数底账补全「每首歌的 QQ 收听指数」

数据源：E:\\wx\\index_records\\raw_archive\\raw_latest.xlsx
        （276k 行 / 689 首 / 2023-01-01 起，每日约 240 首）
用 index_source.load() 读（带 parquet 缓存），口径与大屏生成器一致：
  latest   = 最近一个有指数日的 current_index
  mean30   = 最近 30 个自然日 current_index 均值
  peak     = 历史最大 current_index
  mean_all = 全期均值
  days     = 有指数的天数

写入：
  data/song_qq_index.json       每首一份（含原始日序列长度）
  并把 latest/mean30/peak 合并进 data/songs_meta.json（song_index_lite 不动）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
import index_source as IX  # noqa: E402


def main():
    df = IX.load()
    print("底账行数:", len(df), "| 曲目数:", df["canon"].nunique(), "| 日期范围:",
          df["data_date"].min(), "→", df["data_date"].max())
    df = df.dropna(subset=["current_index"])
    out = {}
    for canon, g in df.groupby("canon"):
        g = g.sort_values("data_date")
        vals = g["current_index"].astype(float)
        last_date = g["data_date"].max()
        recent = g[g["data_date"] >= (last_date - __import__("datetime").timedelta(days=30))]
        out[canon] = {
            "songs_raw": sorted(set(g["song_name"].astype(str)))[:3],
            "latest": round(float(vals.iloc[-1]), 1),
            "mean30": round(float(recent["current_index"].astype(float).mean()), 1) if len(recent) else None,
            "mean_all": round(float(vals.mean()), 1),
            "peak": round(float(vals.max()), 1),
            "days": int(len(g)),
            "first": str(g["data_date"].min())[:10],
            "last": str(last_date)[:10],
        }
    (ROOT / "data" / "song_qq_index.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("写出 data/song_qq_index.json，曲目", len(out))

    # 合并进 songs_meta
    meta_path = ROOT / "data" / "songs_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    songs = meta["songs"]
    from song_names import canon
    filled = 0
    for k, v in songs.items():
        key = canon(v.get("name") or k)
        rec = out.get(key)
        if rec:
            v["latest"] = rec["latest"]
            v["mean30"] = rec["mean30"]
            # 2026-12-13：songs_meta 的 peak 已有审计；mismatch/unverifiable 不得被名字级聚合覆盖
            if v.get("peak_audit") in ("mismatch", "unverifiable"):
                v["peak_candidate"] = rec["peak"]
            else:
                v["peak"] = rec["peak"]
            v["index_days"] = rec["days"]
            filled += 1
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"songs_meta 补指数 {filled} / {len(songs)} 首")


if __name__ == "__main__":
    raise SystemExit(main())
