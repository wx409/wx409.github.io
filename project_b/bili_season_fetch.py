#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_season_fetch.py —— 抓「整场拆单曲」合集（B站 合集/season），按标题里的日期+城市直接归位

用户发现（2026-11-29）：UP 7578215 的「王晰合集」有 96 条，标题格式统一为
    【王晰】<曲目> @ <YYYYMMDD> <巡演名> <城市>站
这正是最理想的来源：**一首一个视频、标题自带场次信息**。

流程：
  1 拉 season 全部条目（分页）
  2 标题解析：日期 / 城市 / 巡演别名
  3 与缺口曲目比对（同场次 + 曲名）
  4 命中即抓音轨（音频-only）→ <巡次>/<日期_城市>/[B站-<UP>]<曲目>.flac → 登 Excel
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"

CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
          "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
          "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")
TOURS = {"一巡": ("Cherish", "珍晰", "珍晰個巡", "一巡"), "二巡": ("歌頌", "歌颂", "二巡"),
         "三巡": ("圖景", "图景", "三巡"), "四巡": ("肆益", "四巡"), "五巡": ("吾", "五巡"),
         "六巡": ("沉響", "沉响", "六巡"), "签唱会": ("簽唱會", "签唱会", "分享会")}


TRAD2SIMP = [("廣州","广州"),("寧波","宁波"),("無錫","无锡"),("廈門","厦门"),("貴陽","贵阳"),
             ("長沙","长沙"),("瀋陽","沈阳"),("哈爾濱","哈尔滨"),("烏魯木齊","乌鲁木齐"),("石家莊","石家庄"),
             ("濟南","济南"),("蘭州","兰州"),("銀川","银川"),("西寧","西宁"),("鄭州","郑州"),("重慶","重庆"),
             ("鄂爾多斯","鄂尔多斯"),("南寧","南宁"),("青島","青岛"),("蘇州","苏州"),("溫州","温州"),
             ("嘉興","嘉兴"),("紹興","绍兴"),("金華","金华"),("東莞","东莞"),("汕頭","汕头"),("煙台","烟台"),
             ("濰坊","潍坊"),("洛陽","洛阳"),("遵義","遵义"),("大連","大连"),("長春","长春"),("珠海","珠海"),
             ("佛山","佛山"),("太原","太原"),("深圳","深圳"),("杭州","杭州"),("南京","南京"),("北京","北京"),
             ("上海","上海"),("天津","天津"),("成都","成都"),("西安","西安"),("昆明","昆明"),("合肥","合肥"),
             ("福州","福州"),("南昌","南昌"),("海口","海口"),("常州","常州"),("徐州","徐州"),("南通","南通"),
             ("泉州","泉州"),("惠州","惠州"),("中山","中山"),("桂林","桂林"),("台州","台州")]


def to_simp(t):
    for a, b in TRAD2SIMP:
        t = t.replace(a, b)
    return t


def norm(s):
    return re.sub(r"[\s，,。、·・\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def parse_title(t):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", t)
    d8 = m.group(0) if m else ""
    city = next((c for c in CITIES if c in t), "")
    tour = next((k for k, ws in TOURS.items() if any(w in t for w in ws)), "")
    return d8, city, tour


def audio_of(bv, h):
    q = AB.streams(bv, h)
    return q if q and q.get("a_url") else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mid", default="7578215")
    ap.add_argument("--season", default="760830")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = {}
    for m in cov["missing"]:
        miss.setdefault((m["tour"], m["date"], m["city"].split("（")[0], norm(m["song"])), m)
    print(f"缺口 {len(miss)} 个（按 场次+曲名）", flush=True)

    h = AB.headers()
    arcs, total = [], 0
    for pn in range(1, 6):
        url = (f"https://api.bilibili.com/x/polymer/web-space/seasons_archives_list"
               f"?mid={args.mid}&season_id={args.season}&page_num={pn}&page_size=30")
        j = AB.get(url, h)
        data = (j or {}).get("data") or {}
        page = data.get("archives") or []
        total = ((data.get("page") or {}).get("total")) or total
        if not page:
            break
        arcs += page
        if len(arcs) >= total:
            break
        time.sleep(2)
    print(f"合集共 {len(arcs)} 条（声明 {total}）", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    got = 0
    for a in arcs:
        if got >= args.limit:
            break
        bv, title = a.get("bvid"), a.get("title") or ""
        title_s = to_simp(title)
        d8, city, tour = parse_title(title_s)
        if not (d8 and city and tour):
            continue
        # 曲目名：标题里 【王晰】 之后、@ 之前
        m = re.search(r"】\s*(.+?)\s*@", title_s)
        song = (m.group(1) if m else "")
        key = (tour, d8, city, norm(song))
        target = miss.get(key)
        if not target:
            continue
        q = audio_of(bv, h)
        if not q:
            continue
        print(f"  {tour} {d8} {city}《{song}》← {bv} {q.get('a_kbps')}kbps {q.get('dur')}s", flush=True)
        if args.dry_run:
            got += 1
            miss.pop(key, None)
            continue
        dst_dir = AB.AUD_ROOT / tour / f"{d8}_{city}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        safe_song = re.sub(r'[\\/:*?"<>|]', "_", song)[:60]
        dst = dst_dir / f"[B站-{args.mid}]{safe_song}.flac"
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
            print("    下载失败", e, flush=True); continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            continue
        row = {"巡次": tour, "日期": d8, "城市": city, "来源": str(args.mid),
               "级别": f"A(B站 {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{bv}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": q.get("dur"), "BV": bv}
        ws.append([row.get(k) for k in cols])
        wb.save(AB.XLSX)
        got += 1
        miss.pop(key, None)
        time.sleep(1)
    wb.save(AB.XLSX)
    print(f"\n从合集补到 {got} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
