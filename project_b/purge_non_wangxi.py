#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""purge_non_wangxi.py —— 逐一核对后，移出非王晰音频

核对结论（2026-11-30，28 个候选逐条看过）：
  纯他人 / 非演唱（18 条）→ 移出到 F:\\wx_cold\\_recycled\\nonwangxi_<日期>
  非巡演但为王晰本人（1 条）→ 移到 _非巡演
  合作（含王晰，9 条）→ 保留音频，备注标「合作/含嘉宾，不进声学统计」

用法：python -X utf8 project_b/purge_non_wangxi.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
REC = Path(r"F:\wx_cold\_recycled") / f"nonwangxi_{datetime.now():%Y%m%d}"

# 纯他人 / 非演唱 / 大合唱（逐条核对后的文件名关键字）
PURGE_KEYS = [
    "11 Running（金天泽）", "12 Lascia ch'io pianga（金天泽）",
    "11 Reflection（方书剑）", "12 月半小夜曲（方书剑）",
    "11 幸福的意义（高杨）", "12 大海港（高杨）", "13 她真漂亮（feat.高杨）",
    "《幸福的意义》高杨", "《大海港》高杨",
    "翟李朔天【大眼睛】", "贾凡《一江水》",
    "8--音乐的三大要素+李彦锋串词", "20--廖佳琳串词",
    "笑之歌by廖佳琳", "I_will_always_love_u_by_廖佳琳", "盘它_by_廖佳琳", "麋鹿王_by_石凯",
    "全员合唱团", "今夜无人入睡",
]
# 王晰本人但非巡演
MOVE_NONTOUR = ["凯旋之夜嘉宾in北京"]
# 合作（保留，仅标注）
DUETS = [
    "王晰_刘彬濠_真的爱你", "王晰_刘彬濠_山楂树", "王晰_刘彬濠_矜持", "王晰_刘彬濠_乌兰巴托的夜",
    "《她真漂亮》【超清】【王晰×高杨】", "美酒加咖啡", "刘海砍樵by_王晰、廖佳琳",
    "浏阳河by_王晰、廖佳琳", "王晰、翟李朔天、贾凡《夜来香》",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    from openpyxl import load_workbook

    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    purged, moved, marked, rows_to_del = [], [], [], []
    for row in ws.iter_rows(min_row=2):
        name = str(row[idx["文件名"]].value or "")
        path = Path(str(row[idx["目标路径"]].value or ""))
        if not name or not path.exists():
            continue
        if any(k in name for k in PURGE_KEYS):
            purged.append((row[0].row, name, path))
        elif any(k in name for k in MOVE_NONTOUR):
            moved.append((row[0].row, name, path))
        else:
            for d in DUETS:
                if d in name:
                    note = str(row[idx["备注"]].value or "")
                    if "合作" not in note:
                        row[idx["备注"]].value = (note + "；" if note else "") + "合作（含嘉宾），不进声学统计"
                    marked.append(name)
                    break

    print(f"待移出 {len(purged)} 条 | 待转非巡演 {len(moved)} 条 | 标注合作 {len(marked)} 条")
    if args.dry_run:
        for _, n, _ in purged:
            print("  [purge]", n[:60])
        return 0

    REC.mkdir(parents=True, exist_ok=True)
    for rownum, name, path in purged:
        try:
            shutil.move(str(path), str(REC / path.name))
            rows_to_del.append(rownum)
        except Exception as e:
            print("  移出失败", name[:40], e)

    nontour = AUD / "_非巡演"
    nontour.mkdir(parents=True, exist_ok=True)
    for rownum, name, path in moved:
        try:
            shutil.move(str(path), str(nontour / path.name))
            rows_to_del.append(rownum)
        except Exception as e:
            print("  转非巡演失败", name[:40], e)

    for r in sorted(set(rows_to_del), reverse=True):
        ws.delete_rows(r)
    wb.save(ROOT / "data" / "最优音频清单.xlsx")
    (ROOT / "data" / "非王晰移出清单.json").write_text(
        json.dumps([{"file": n, "to": str(REC)} for _, n, _ in purged], ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"已移出 {len(rows_to_del)} 条 → {REC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
