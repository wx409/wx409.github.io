#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reconcile_excel.py —— 让「清单」与「磁盘」重新对齐

背景：文件搬家后，清单里可能残留失效路径（已清），也可能有文件没登记。
做法：
  1 扫库内所有音频文件
  2 清单里没有的 → 按路径解析 巡次/日期/城市/来源，补登记（备注写「补登记」）
  3 清单里路径不存在的 → 删除该行（文件确实不在了）
输出：补登记 N 条 / 清理 M 条 / 现有 K 行
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
TOURS = ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会", "_非巡演", "_自录待完善", "未标注")
EXT = (".flac", ".wav", ".m4a", ".mp3")


def parse(path: Path):
    rel = path.relative_to(AUD).parts
    tour = rel[0] if rel and rel[0] in TOURS else "未标注"
    date = city = ""
    if len(rel) >= 2:
        m = re.match(r"(20\d{2})(\d{2})(\d{2})_(.+)$", rel[1])
        if m:
            date = m.group(1) + m.group(2) + m.group(3)
            city = m.group(4)
    src = "B站"
    m = re.match(r"\[([^\]]+)\]", path.name)
    if m:
        src = m.group(1)
    level = "A(整场/单曲)" if date else "B(场次待核)"
    return tour, date, city, src, level


def main():
    from openpyxl import load_workbook
    from material_archive_roles import reviewed_archive_cells
    xlsx = ROOT / "data" / "最优音频清单.xlsx"
    wb = load_workbook(xlsx)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    have = {}
    stale = []
    for row in ws.iter_rows(min_row=2):
        tp = str(row[idx["目标路径"]].value or "")
        if not tp:
            continue
        if Path(tp).exists():
            have[tp] = row[0].row
        else:
            # Preserve reviewed association and historical path even if media is temporarily absent.
            if reviewed_archive_cells(tuple(c.value for c in row),idx):
                continue
            stale.append(row[0].row)
    for r in sorted(stale, reverse=True):
        ws.delete_rows(r)
    # 行号变了，重新读一遍
    have = {}
    for row in ws.iter_rows(min_row=2):
        tp = str(row[idx["目标路径"]].value or "")
        if tp:
            have[tp] = row[0].row

    added = 0
    for p in AUD.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in EXT:
            continue
        if str(p) in have:
            continue
        tour, date, city, src, level = parse(p)
        note = "补登记（文件在库、清单原缺）"
        ws.append([tour, date, city, src, level, p.name, str(p), "",
                   round(p.stat().st_size / 1048576, 1), p.suffix.lstrip("."),
                   "", "", None, "", "", note])
        added += 1
    wb.save(xlsx)
    print(f"清理失效 {len(stale)} 条；补登记 {added} 条；现有 {ws.max_row - 1} 行")


if __name__ == "__main__":
    raise SystemExit(main())
