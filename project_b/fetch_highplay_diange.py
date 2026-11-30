#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_highplay_diange.py —— 抓「高播放量的点歌」视频（有传播价值的才做）

用户口径（2026-11-30）：点歌不是全都值得留，只留**个别有价值的**——
例如杭州 20241221 唱两遍的《敕勒歌》；以及 B 站播放量高的点歌片段。

清单（2026-11-30 按播放量筛）：
  BV1EJ411x71V  379,950  《青藏高原》点歌清唱（场地不明→按投稿日推断）
  BV1Au411v7ia   81,797  三巡北京 20220409《漂洋过海来看你》《路过人间》《光阴的故事》
  BV1Za411c7Sc   81,404  二巡佛山 20201121《滚滚红尘》
  BV1rZ4y1S7uc   33,950  三巡无锡 20220109《晚风》《独角戏》《莫斯科郊外的晚上》
  BV1u2p9eDE1c   32,597  四巡北京 20240816《黄昏放牛》（两遍）
  BV11J411p7GN   27,338  一巡厦门 20191221 点歌全场
  BV1hi4y1v7VC   27,001  四巡广州 20231210《阿瓦尔古丽》
  BV1Qe4y1877s   26,311  三巡武汉 20220917《为爱痴狂》《牵手》《可爱的一朵玫瑰花》
  BV1bN4y1T7wR   26,225  三巡太原 20220715《俩俩相忘》《山清水秀太阳高》《人间》
  BV16dryYBE8v    5,311  五巡杭州 20241221《敕勒歌》两遍（用户点名）
  BV1a9kbYmErn   16,077  五巡杭州 20241221《敕勒川》《大海啊故乡》《耶利亚女郎》
"""
from __future__ import annotations

import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"
BAD = re.compile(r'[\\/:*?"<>|]')

PLAN = [
    ("BV1EJ411x71V", "", "", "", "青藏高原"),
    ("BV1Au411v7ia", "三巡", "20220409", "北京", "漂洋过海来看你+路过人间+光阴的故事"),
    ("BV1Za411c7Sc", "二巡", "20201121", "佛山", "滚滚红尘"),
    ("BV1rZ4y1S7uc", "三巡", "20220109", "无锡", "晚风+独角戏+莫斯科郊外的晚上"),
    ("BV1u2p9eDE1c", "四巡", "20240816", "北京", "黄昏放牛_两遍"),
    ("BV11J411p7GN", "一巡", "20191221", "厦门", "点歌全场"),
    ("BV1hi4y1v7VC", "四巡", "20231210", "广州", "阿瓦尔古丽"),
    ("BV1Qe4y1877s", "三巡", "20220917", "武汉", "为爱痴狂+牵手+可爱的一朵玫瑰花"),
    ("BV1bN4y1T7wR", "三巡", "20220715", "太原", "俩俩相忘+山清水秀太阳高+人间"),
    ("BV16dryYBE8v", "五巡", "20241221", "杭州", "敕勒歌_两遍"),
    ("BV1a9kbYmErn", "五巡", "20241221", "杭州", "敕勒川+大海啊故乡+耶利亚女郎"),
]


def main():
    from openpyxl import load_workbook
    wb = load_workbook(ROOT / "data" / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    h = AB.headers()
    got = 0
    for bv, tour, d8, city, songs in PLAN:
        j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        d = (j or {}).get("data") or {}
        pub = datetime.fromtimestamp(d.get("pubdate") or 0).strftime("%Y%m%d") if d.get("pubdate") else ""
        up = (d.get("owner") or {}).get("name") or "B站"
        play = (d.get("stat") or {}).get("view") or 0
        if not tour:
            # 按投稿日就近推断（一巡 2019 系列）
            tour, city, d8 = "一巡", "城市未知", "日期未知"
        target_dir = AB.AUD_ROOT / tour / (f"{d8}_{city}" if d8 != "日期未知" else "日期未知_城市未知")
        target_dir.mkdir(parents=True, exist_ok=True)
        dst = target_dir / f"[B站-{BAD.sub('_', up)[:14]}]点歌_{BAD.sub('_', songs)}.flac"
        if dst.exists():
            print("已存在", dst.name[:50]); continue
        q = AB.streams(bv, h)
        if not q or not q.get("a_url"):
            print("无音轨", bv); continue
        tmp = AB.STAGE / f"{bv}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print("下载失败", bv, e); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        row = {"巡次": tour, "日期": d8, "城市": city, "来源": f"B站-{up}",
               "级别": f"A(B站 {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{bv}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv,
               "备注": f"高播放点歌（{play:,} 播放）；曲目：{songs}；投稿日 {pub}"}
        ws.append([row.get(c) for c in cols])
        wb.save(ROOT / "data" / "最优音频清单.xlsx")
        got += 1
        print(f"  ✓ {tour} {d8} {city} {songs[:26]} {q.get('a_kbps')}kbps ({play:,}播放)")
    print("\n入库", got, "条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
