#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rename_weibo_clips.py —— 根据转写歌词给微博直拍片段命名

依据：转写文本里的歌词关键词 + 歌单顺序（六巡广州 20260823）
  上半场 01 开头有微博水印，4.2 分钟 → 判为开场曲《花儿为什么这样红》(存疑)
  上半场 02 "When I was young, I'd listen to the radio" → Yesterday Once More
  上半场 03 "Why do birds suddenly appear" → Close to You
  上半场 04 "昨夜的星空…月半弯…" → 月半弯
  上半场 05 "goodbye my love 我的爱人" → 再见我的爱人
  上半场 06 "有多久没见你…过去让它过去…" → 心动
  上半场 07 "等待着你…这一生守候" → 一生守候
  下半场 01/02 "记忆的线索在你手中…" → 让她降落（两段）
  下半场 03 西语歌词 → Besame Mucho
  下半场 04 "The falling leaves…autumn leaves" → Autumn Leave
  下半场 05 "我打开爱情就擅闯…" → 情网
  下半场 06 "平凡又美好的晚上" → 平凡又美好的晚上
  下半场 07 "女人花 摇曳在红尘中" → 女人花 mix 水中花
  下半场 08 "Baby, lock the door…" → Your Man
  下半场 09 "夜色 成阑珊" → 夜色
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
D = AUD / "六巡" / "20260823_广州"

MAP = {
    "上半场_01": ("花儿为什么这样红", "开头有微博水印，按开场曲推定，待确认"),
    "上半场_02": ("Yesterday Once More", "转写歌词 When I was young I'd listen to the radio"),
    "上半场_03": ("Close to You", "转写歌词 Why do birds suddenly appear"),
    "上半场_04": ("月半弯", "转写歌词 昨夜的星空/月半弯"),
    "上半场_05": ("再见我的爱人", "转写歌词 goodbye my love 我的爱人"),
    "上半场_06": ("心动", "转写歌词 有多久没见你/过去让它过去"),
    "上半场_07": ("一生守候", "转写歌词 等待着你/这一生守候"),
    "下半场_01": ("让她降落_1", "转写歌词 记忆的线索在你手中（第一段）"),
    "下半场_02": ("让她降落_2", "转写歌词 记忆的线索在你手中（第二段）"),
    "下半场_03": ("Besame Mucho", "西语歌词，按歌单推定"),
    "下半场_04": ("Autumn Leave", "转写歌词 The falling leaves / autumn leaves"),
    "下半场_05": ("情网", "转写歌词 我打开爱情就擅闯"),
    "下半场_06": ("平凡又美好的晚上", "转写歌词 平凡又美好的晚上"),
    "下半场_07": ("女人花 mix 水中花", "转写歌词 女人花 摇曳在红尘中"),
    "下半场_08": ("Your Man", "转写歌词 Baby, lock the door"),
    "下半场_09": ("夜色", "转写歌词 夜色 成阑珊"),
}


def main():
    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    # 文件名 -> (新名, 备注) 映射：用序号匹配
    renamed = 0
    for p in sorted(D.glob("*微博-*.flac")):
        m = re.search(r"(上半场|下半场)_(\d{2})", p.name)
        if not m:
            continue
        key = f"{m.group(1)}_{m.group(2)}"
        if key not in MAP:
            continue
        song, why = MAP[key]
        new = p.with_name(re.sub(r"(上|下)半场_\d{2}", f"{m.group(1)}_{song}", p.name))
        if new != p and not new.exists():
            try:
                p.rename(new)
                renamed += 1
            except Exception as e:
                print("改名失败", p.name, e)
                continue
        for r in ws.iter_rows(min_row=2):
            if str(r[idx["目标路径"]].value or "") == str(p):
                r[idx["文件名"]].value = new.name
                r[idx["目标路径"]].value = str(new)
                r[idx["备注"]].value = f"曲名按转写歌词推定：{why}"
                break
        print(f"  {key} -> {song}")
    wb.save(ROOT / "data" / "最优音频清单.xlsx")
    print(f"改名 {renamed} 个文件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
