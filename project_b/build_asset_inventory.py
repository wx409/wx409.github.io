#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""资产全景扫描：data JSON + phase0.db + E:\\wx 关键资产 → 一份可核对的台账。

用法：python -X utf8 project_b/build_asset_inventory.py
输出：temp/asset_inventory.json（本地）
      docs/资产全景_20261214.md（人读）
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
DB = ROOT / "temp" / "phase0" / "phase0.db"
OUT_JSON = ROOT / "temp" / "asset_inventory.json"
OUT_MD = ROOT / "docs" / "资产全景_20261214.md"


def count_of(d):
    if isinstance(d, dict):
        for k in ("count", "song_count", "n", "total", "n_songs"):
            if k in d and isinstance(d[k], (int, float)):
                return int(d[k]), k
        for k in ("songs", "items", "rows", "quotes", "claims", "entities", "records", "factoids"):
            if isinstance(d.get(k), (list, dict)):
                return len(d[k]), k
        return len(d), "keys"
    if isinstance(d, list):
        return len(d), "list"
    return None, ""


def main() -> int:
    # ---- data JSON ----
    data_assets = []
    for p in sorted(DATA.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            n, hint = count_of(d)
        except Exception:
            n, hint = None, "unreadable"
        data_assets.append({
            "name": p.name, "kb": round(p.stat().st_size / 1024, 1),
            "count": n, "count_hint": hint,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d"),
        })
    data_assets.sort(key=lambda x: -x["kb"])

    # ---- phase0 tables ----
    con = sqlite3.connect(DB)
    cur = con.cursor()
    tables = [r[0] for r in cur.execute(
        "select name from sqlite_master where type='table' order by name")]
    tbl_counts = {t: cur.execute(f"select count(*) from {t}").fetchone()[0] for t in tables}

    # ---- external key assets ----
    external = [
        {"name": "微博·合并稿", "path": r"E:\wx\私有工具\weibo_merged\合并", "count": "1,698 文件", "note": "含图文视频"},
        {"name": "微博·本人", "path": r"E:\wx\私有工具\weibo_merged\微博", "count": "214 文件", "note": "个人微博"},
        {"name": "微博·工作室完整", "path": r"E:\wx\私有工具\weibo_merged\工作室微博_完整", "count": "2,220 帖 / 8,422 文件", "note": "9.5 GB"},
        {"name": "微博·少城", "path": r"E:\wx\私有工具\weibo_shaocheng_archive", "count": "800 帖", "note": "index.json"},
        {"name": "百家号", "path": r"E:\wx\私有工具\weibo_merged\百家号", "count": "619 条", "note": "20.4 MB"},
        {"name": "小红书", "path": r"E:\wx\私有工具\xhs_archive\官方账号\王晰", "count": "129 条", "note": "含视频/文案"},
        {"name": "抖音", "path": r"E:\wx\论文素材_王晰作传\抖音", "count": "183 条", "note": "mp4 + awemes.json"},
        {"name": "快手", "path": r"E:\wx\论文素材_王晰作传\快手", "count": "40 条", "note": "主页 20 + 节目 20"},
        {"name": "微博评论库", "path": r"E:\wx\私有\王晰语料库\comments.db", "count": "128,855 条", "note": "私有，含 FTS"},
        {"name": "公开语料库", "path": r"D:\wx409.github.io\data\corpus\corpus.db", "count": "7,805 FTS 行", "note": "去重 6,616"},
        {"name": "巡演 talk 逐句", "path": r"D:\wx409.github.io\data\tour_talks_sentences.json", "count": "1,459 句 / 67 源", "note": "12 组；含时间码"},
        {"name": "小酒馆可引用金句", "path": r"D:\wx409.github.io\data\tavern_citable.json", "count": "278 条", "note": "时间码+出处"},
        {"name": "短语库", "path": r"D:\wx409.github.io\data\phrase_bank.json", "count": "4,748 条", "note": "lyrics 1,908 / interview 1,452 / talk 1,257"},
        {"name": "断言库", "path": r"D:\wx409.github.io\data\claims.json", "count": "18 条", "note": "分析断言"},
        {"name": "可引用测量断言", "path": r"D:\wx409.github.io\data\citable_claims.json", "count": "22 条", "note": "测量句+时间码"},
        {"name": "网友曲谱", "path": r"E:\wx\论文素材_王晰作传\曲谱_网友扒谱", "count": "110 条 / 348 文件", "note": "199.6 MB"},
        {"name": "声学分析", "path": r"E:\wx\论文素材_王晰作传\音域分析", "count": "约 298 GB", "note": "8,644 文件"},
        {"name": "视频索引", "path": r"E:\wx\私有工具\video_index.json", "count": "1,304 条", "note": "20.55 GB"},
        {"name": "小酒馆逐字稿", "path": r"E:\wx\私有\王晰全文库\小酒馆逐字稿", "count": "107 期 / 167,339 字", "note": "私有"},
        {"name": "指数原始库", "path": r"E:\wx\指数数据库", "count": "2,233 文件 / 81.5 MB", "note": "1379 天口径"},
    ]

    inv = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "phase0_tables": tbl_counts,
        "external": external,
        "data_json_top": data_assets[:60],
    }
    OUT_JSON.write_text(json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# 王晰数字资产全景（2026-12-14）", "",
          "> 扫描：`D:\\wx409.github.io\\data\\*.json` + `temp/phase0/phase0.db` + `E:\\wx` 关键资产。", "",
          "## 一、phase0.db：15 张表", "",
          "| 表 | 行数 |", "|---|---:|"]
    for t in tables:
        md.append(f"| `{t}` | {tbl_counts[t]:,} |")
    md += ["", "基础 8 张：source/work/version/program/tour_song/variant_group/measured/metric_snapshot；",
           "扩展 7 张：person/venue/show/occurrence/talk/phrase/claim。", "",
           "## 二、外部原始资产", "",
           "| 资产 | 规模 | 位置 |", "|---|---|---|"]
    for x in external:
        md.append(f"| {x['name']} | {x['count']} | `{x['path']}` |")
    md += ["", "## 三、data 下最大的 40 个 JSON", "",
           "| 文件 | KB | 计数 | 计数键 |", "|---|---:|---:|---|"]
    for x in data_assets[:40]:
        md.append(f"| `{x['name']}` | {x['kb']} | {x['count']} | {x['count_hint']} |")
    md += ["", "## 四、打通状态", "",
           "- 已入库：works/versions/tour_song/variant/measured + talk/phrase/claim/show/occurrence/venue/person。",
           "- 已接关系：occurrence→show/work_id；talk→speaker/source/timecode/show；claim→raw_json；phrase→type/source。",
           "- 待接：talk 的 1,459 条巡演逐句还没有 speaker 分轨；occurrence 的 mode/role/segment 只填了可判部分；",
           "  phrase/talk 未进 phase0 的 FTS，现有 corpus FTS 在 `data/corpus/corpus.db`。", ""]
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"data_json={len(data_assets)} phase0_tables={len(tables)} external={len(external)}")
    print("tables", tbl_counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
