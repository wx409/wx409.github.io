#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""import_studio_weibo.py —— 把工作室微博存档里的「点歌直拍」视频抽成音频入最优音频

数据源：E:\\wx\\私有工具\\weibo_archive_studio\\index.json + media/
筛选：带视频 + 正文含「点歌」+ 含巡演标记
映射（人工核对，2026-11-30）：
  2025-11-22 五巡上海站 → 2025-11-21 上海《好久不见》《你怎么舍得我难过》《约定》
  2023-12-11 四巡广州站 → 2023-12-10 广州《三个人的晚餐》《阿瓦尔古丽》《读你》
  2023-11-13 四巡北京站 → 2023-11-12 北京《离人》《心动》《茉莉花》(+1)
  2023-06-25 三巡深圳收官 → 2023-06-23 深圳《凄美地》《静止了的夜晚》《无与伦比的美丽》
  2019-09-03 回顾南京站   → 2019-07-28 南京《南屏晚钟》
  2019-10-22 未标注      → 一巡/未标注_工作室点歌《爱的代价》（待核）
  2026-10-12/14 六巡     → 已有中控台直出版，跳过（避免重复）
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT))
try:
    from lib import paths as LP
    AUD, FFMPEG = LP.AUDIO, LP.FFMPEG
except Exception:
    AUD = Path(r"E:\wx\王晰巡演_最优音频")
    FFMPEG = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe")

STUDIO = Path(r"E:\wx\私有工具\weibo_archive_studio")
BAD = re.compile(r'[\\/:*?"<>|]')

PLAN = {
    "5235761536565687": ("五巡", "20251121", "上海", "好久不见+你怎么舍得我难过+约定"),
    "4977819329759329": ("四巡", "20231210", "广州", "三个人的晚餐+阿瓦尔古丽+读你"),
    "4967411610554134": ("四巡", "20231112", "北京", "离人+心动+茉莉花+一首"),
    "4916620256088763": ("三巡", "20230623", "深圳", "凄美地+静止了的夜晚+无与伦比的美丽"),
    "4412504744622520": ("一巡", "20190728", "南京", "南屏晚钟"),
    "4430262441756541": ("一巡", "未标注", "工作室点歌", "爱的代价"),
}


def main():
    idx = json.loads((STUDIO / "index.json").read_text(encoding="utf-8"))
    posts = {p["id"]: p for p in idx["posts"]}
    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    cidx = {c: i for i, c in enumerate(cols)}

    got = 0
    for pid, (tour, d8, city, songs) in PLAN.items():
        p = posts.get(pid)
        if not p:
            print("缺失帖子", pid); continue
        vids = p.get("videos") or []
        for k, v in enumerate(vids, 1):
            name = Path(v["file"]).name
            hits = list((STUDIO / "media").rglob(name))
            f = hits[0] if hits else (STUDIO / v["file"])
            if not f.exists():
                print("  缺文件", f); continue
            tag = f"点歌_{songs}" + (f"_{k}" if len(vids) > 1 else "")
            d = AUD / tour / f"{d8}_{city}"
            d.mkdir(parents=True, exist_ok=True)
            dst = d / f"[微博工作室]{BAD.sub('_', tag)}.flac"
            if dst.exists():
                print("  已存在", dst.name); continue
            r = subprocess.run([str(FFMPEG), "-y", "-loglevel", "error", "-i", str(f),
                                "-vn", "-c:a", "flac", str(dst)], capture_output=True)
            if r.returncode != 0:
                print("  转码失败", f.name); continue
            row = {"巡次": tour, "日期": d8 if d8 != "未标注" else "", "城市": city,
                   "来源": "微博工作室(存档)", "级别": "B(微博直拍 720p)",
                   "文件名": dst.name, "目标路径": str(dst),
                   "原始路径": f"https://m.weibo.cn/detail/{pid} ({v['file']})",
                   "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
                   "采样率": "", "位深": "", "码率kbps": None, "时长秒": "", "BV": "",
                   "备注": f"工作室微博点歌直拍；{songs}；原帖 {p.get('date')}"}
            ws.append([row.get(c) for c in cols])
            got += 1
            print(f"  ✓ {tour} {d8} {city} {dst.name}")
    wb.save(ROOT / "data" / "最优音频清单.xlsx")
    print(f"入库 {got} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
