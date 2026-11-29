#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""housekeep_non_tour.py —— 分拣：非巡演素材 / 待完善的自录

用户要求（2026-11-29）：
  1 非巡演（商演、音乐节、嘉宾场、晚会、节目录制）单独放 `_非巡演\\`，不混在巡演目录里
  2 自录里**信息不全**（无日期/无城市/巡次不明）的先不进音频库，放 `_自录待完善\\`，
     等补齐信息后再归位

只移动文件、更新 Excel 的 巡次/城市/日期/目标路径，不删除。
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from xlsx_safe import save_xlsx  # noqa: E402

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
XLSX = ROOT / "data" / "最优音频清单.xlsx"
AUD = Path(r"E:\wx\王晰巡演_最优音频")
NON = AUD / "_非巡演"
SELF_TBD = AUD / "_自录待完善"

NON_TOUR_WORDS = ("音乐节", "商演", "嘉宾", "晚会", "颁奖", "盛典", "发布会", "开幕式",
                  "节目", "录制", "春晚", "跨年晚会", "歌友会", "见面会", "路演", "签售")


def main():
    from openpyxl import load_workbook
    wb = load_workbook(XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    moved_non = moved_self = 0
    for row in ws.iter_rows(min_row=2):
        name = str(row[idx["文件名"]].value or "")
        src = str(row[idx["来源"]].value or "")
        path = Path(str(row[idx["目标路径"]].value or ""))
        if not path.is_file():
            continue                      # 只处理真实文件；目录一律不碰（防误搬整个目录树）
        tour = str(row[idx["巡次"]].value or "")
        city = str(row[idx["城市"]].value or "")
        date8 = re.sub(r"\D", "", str(row[idx["日期"]].value or ""))

        # 1) 非巡演：B站来源 + 标题命中商演/音乐节等关键词
        if src.startswith("B站-") and any(w in name for w in NON_TOUR_WORDS):
            dst_dir = NON / (tour or "未分类")
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / name
            if path.exists() and not dst.exists():
                shutil.move(str(path), str(dst))
                moved_non += 1
            row[idx["巡次"]].value = "非巡演"
            row[idx["目标路径"]].value = str(dst)
            continue

        # 2) 自录信息不全：无日期或城市未知 → 待完善
        if any(k in src for k in ("自录", "小卡带", "中控台")) and (not date8 or city in ("", "城市未知")):
            dst_dir = SELF_TBD / (tour or "未分类")
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / name
            if path.exists() and not dst.exists():
                shutil.move(str(path), str(dst))
                moved_self += 1
            row[idx["目标路径"]].value = str(dst)
            if "备注" in idx:
                row[idx["备注"]].value = "待完善信息（日期/城市缺失）"
            continue

    wb.save(XLSX)
    print(f"非巡演移出 {moved_non} 个 → {NON}")
    print(f"自录待完善移出 {moved_self} 个 → {SELF_TBD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())