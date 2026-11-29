#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""add_wanwu_xiyou_songs.py —— 把「万物晰有」新歌分享会（2021-12-18 重庆）逐曲写入长表

依据：小卡带分曲实档
  01 惑许 / 02 时空 / 03 知晓 / 04 倒叙 / 05 哑光 / 06 游离 / 07 玩笑 / 08 分岔 / 彩蛋 重庆野玫瑰
处理：
  1 备份长表
  2 若已有该场的「曲目待补」汇总行 → 删掉，改写成 9 行逐曲
  3 把小卡带分曲复制进 最优音频\\签唱会\\20211218_重庆\\（[小卡带] 前缀），登记 Excel
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
XLSX = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
CARD = Path(r"E:\wx\论文素材_王晰作传\现场录音-小卡带\20211218 新歌分享会·重庆")

SONGS = [
    ("1", "惑许", "专辑《B面图景》曲目"),
    ("2", "时空", "专辑《B面图景》曲目"),
    ("3", "知晓", "专辑《B面图景》曲目"),
    ("4", "倒叙", "专辑《B面图景》曲目"),
    ("5", "哑光", "专辑《B面图景》曲目"),
    ("6", "游离", "专辑《B面图景》曲目"),
    ("7", "玩笑", "专辑《B面图景》曲目"),
    ("8", "分岔", "专辑《B面图景》曲目"),
    ("彩蛋", "重庆野玫瑰", "返场彩蛋（重庆限定）"),
]


def main():
    from openpyxl import load_workbook
    bak = XLSX.with_name(XLSX.stem + f".bak_{datetime.now():%Y%m%d_%H%M}" + XLSX.suffix)
    shutil.copy2(XLSX, bak)
    print("备份:", bak.name, flush=True)

    wb = load_workbook(XLSX)
    ws = wb["合并长表"]
    head = [c.value for c in ws[1]]
    idx = {h: i for i, h in enumerate(head)}

    # 1) 删掉旧的汇总行（2021-12-18 且曲目为空）
    dels = []
    for r in ws.iter_rows(min_row=2):
        if str(r[idx["日期"]].value or "")[:10] == "2021-12-18" and not str(r[idx["曲目"]].value or "").strip():
            dels.append(r[0].row)
    for row in sorted(dels, reverse=True):
        ws.delete_rows(row)
    print(f"删除旧汇总行 {len(dels)} 行", flush=True)

    # 2) 写入逐曲
    for no, song, note in SONGS:
        ws.append(["新歌分享会", "2021-12-18", "重庆", no, song,
                   note + "；小卡带分曲实录", song,
                   "小卡带 20211218「万物晰有」全程"])
    wb.save(XLSX)
    print(f"长表已写入 {len(SONGS)} 首逐曲", flush=True)

    # 3) 小卡带分曲复制进 最优音频
    wb2 = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws2 = wb2["最优音频"]
    cols = [c.value for c in ws2[1]]
    dst = AUD / "签唱会" / "20211218_重庆"
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for src in sorted(CARD.glob("*.wav")):
        name = f"[小卡带]{src.stem}.wav"
        target = dst / name
        if not target.exists():
            shutil.copy2(src, target)
            copied += 1
        row = {"巡次": "签唱会", "日期": "20211218", "城市": "重庆", "来源": "小卡带",
               "级别": "S(真无损·小卡带 44.1k/16bit)", "文件名": target.name,
               "目标路径": str(target), "原始路径": str(src),
               "大小MB": round(target.stat().st_size / 1048576, 1), "格式": "wav",
               "采样率": 44100, "位深": 16, "码率kbps": 1411, "时长秒": "", "BV": "",
               "备注": "「万物晰有」新歌分享会 2021-12-18 重庆"}
        ws2.append([row.get(c) for c in cols])
    wb2.save(ROOT / "data" / "最优音频清单.xlsx")
    print(f"复制小卡带 {copied} 个到 {dst}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
