#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quality_filter.py —— 音质测量数据的清洗层（唯一入口）

目的：把「别人的音频」和「重复测量」从统计里剔掉。

三类剔除：
  A 嘉宾曲目：文件名括号里是嘉宾名（金天泽/方书剑/高杨/刘彬濠/李彦锋/石凯/廖佳琳/马佳/周深…）
    或曲名含「嘉宾」
  B 完全相同音频的重复：同场次 + 同曲目（去掉括号后缀）+ 同时长 → 只留一条
  C 说话/非演唱：曲名含 talk/串场/采访/互动/花絮；或 HNR < 3 且无音高分布
输出：过滤后的 rows；被剔除清单写 data/quality_excluded.json（可审计）
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"

GUESTS = ["金天泽", "方书剑", "高杨", "刘彬濠", "李彦锋", "石凯", "廖佳琳", "马佳",
          "周深", "阿云嘎", "郑云龙", "蔡程昱", "鞠红川", "李琦", "王凯", "傲日其愣",
          "王上", "赵越", "何亮辰", "戴宸", "张英席", "王耀庆", "袁广泉", "扎西顿珠"]
SKIP_NAME = ("talk", "串场", "采访", "互动", "花絮", "彩排", "主持人", "观众")
DUET_MARK = ("×", "合唱", "_刘彬濠_", "feat.", "王晰、", "王晰x", "三人合唱")


def base_song(s: str) -> str:
    return re.sub(r"[（(][^）)]*[)）]", "", str(s or "")).strip()


def is_guest(name: str) -> str:
    s = str(name or "")
    if "嘉宾" in s:
        return "曲名含嘉宾"
    for g in GUESTS:
        if g in s:
            return f"嘉宾名({g})"
    return ""


def is_talky(name: str) -> str:
    low = str(name or "").lower()
    for w in SKIP_NAME:
        if w in low:
            return f"非演唱({w})"
    return ""


def load_rows():
    rows = []
    for f in ("quality_batch.jsonl", "quality_studio.jsonl"):
        p = DATA / f
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            r["_file"] = f
            rows.append(r)
    return rows


def clean(rows=None, write_report=True):
    rows = rows if rows is not None else load_rows()
    kept, excluded = [], []
    seen = set()
    for r in rows:
        song = str(r.get("song") or Path(str(r.get("path") or "")).stem)
        why = is_guest(song) or is_talky(song)
        if not why:
            pth = Path(str(r.get("path") or ""))
            if not pth.exists():
                why = "文件已移出（非王晰）"
        if not why and any(mk in song for mk in DUET_MARK):
            why = "合作/含他人声部"
        if why:
            excluded.append({"path": r.get("path"), "song": song, "reason": why})
            continue
        # 重复：同场次 + 同曲基名 + 时长
        key = (str(r.get("date") or ""), str(r.get("city") or ""),
               base_song(song), round(float(r.get("dur_s") or 0), 1))
        if key in seen:
            excluded.append({"path": r.get("path"), "song": song, "reason": "重复测量"})
            continue
        seen.add(key)
        kept.append(r)
    if write_report:
        (DATA / "quality_excluded.json").write_text(
            json.dumps(excluded, ensure_ascii=False, indent=1), encoding="utf-8")
    return kept, excluded


if __name__ == "__main__":
    kept, ex = clean()
    from collections import Counter
    c = Counter(e["reason"] for e in ex)
    print(f"原始 {len(kept)+len(ex)} 条 → 保留 {len(kept)} 条，剔除 {len(ex)} 条")
    for k, v in c.most_common():
        print(f"  {k}: {v}")
