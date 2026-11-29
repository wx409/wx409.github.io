#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""place_studio_wavs.py —— 工作室微博「中控台直出」的 8 个 wav 归位

依据（2026-11-29 反查本地工作室微博存档）：
  2026-10-12 帖子：#沉响与长歌# 点歌环节 《哭砂》《亲密爱人》
  2026-10-14 帖子：#沉响与长歌# 点歌环节 《南屏晚钟》《一生中最爱》
即：这两天的 4 段视频 = 六巡「沉响与长歌」点歌直出。

处理：
  - 4 段原始（单声道 44.1k 706kbps）保留为正式档，命名带曲目
  - 4 个 `_2` 立体声副本（1411kbps，内容相同、无增益信息）删除，省空间
  - 放到 六巡\\<YYYYMMDD>_城市未知\\ ，并登记 Excel（来源=中控台，备注写清来源帖子与"点歌环节"）
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
TBD = AUD / "_自录待完善"

PLAN = {
    "20261012": {1: "哭砂", 2: "亲密爱人"},
    "20261014": {1: "南屏晚钟", 2: "一生中最爱"},
}
NOTE = "中控台直出；来源：工作室微博 #沉响与长歌# 点歌环节；城市未知（长表无此日期）"


def main():
    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    files = list(TBD.rglob("*中控台*.wav"))
    moved = deleted = 0
    for f in files:
        name = f.name
        if name.endswith("_2.wav"):
            try:
                f.unlink(); deleted += 1
            except Exception:
                pass
            continue
        d8 = next((k for k in PLAN if k in name), "")
        vi = 1 if "video1" in name else (2 if "video2" in name else 0)
        song = PLAN.get(d8, {}).get(vi, "")
        if not (d8 and song):
            continue
        dst_dir = AUD / "六巡" / f"{d8}_城市未知"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"[中控台]{d8}_点歌_{song}.wav"
        if not dst.exists():
            shutil.move(str(f), str(dst))
            moved += 1
        row = {"巡次": "六巡", "日期": d8, "城市": "城市未知", "来源": "中控台（工作室微博直出）",
               "级别": "A(中控台 44.1k/16bit 直出)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"工作室微博存档 2026-{'10-12' if d8 == '20261012' else '10-14'}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "wav",
               "采样率": 44100, "位深": 16, "码率kbps": 706, "时长秒": "", "BV": "", "备注": NOTE}
        ws.append([row.get(c) for c in cols])
        print(f"  ✓ {dst.name}")
    wb.save(ROOT / "data" / "最优音频清单.xlsx")
    print(f"归位 {moved} 个，删除立体声副本 {deleted} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
