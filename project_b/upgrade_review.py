#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""upgrade_review.py —— 「只报告不改文件」的升级清单

对给定 UP 空间（默认 将至 485389682）里的视频：
  1 解析标题里的曲目 / 城市 / 年份（如「200102北京收官场」「191228太原场」）
  2 找到我们库里同场同曲的现有条目，比较音轨码率
  3 输出「可升级」清单（现有 vs 候选），不修改任何文件

用法：python -X utf8 project_b/upgrade_review.py --mid 485389682
"""
from __future__ import annotations

import argparse
import json
import re
import sys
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
AU = load("au", str(ROOT / "project_b" / "bili_up_audit.py"))
CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
          "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
          "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")


def norm(s):
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def guess_date(text):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if m:
        return m.group(0)
    m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)", text)
    if m and m.group(1) in ("19", "20"):
        return "20" + m.group(1) + m.group(2) + m.group(3) if len(m.group(1)) == 2 else m.group(0)
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mid", default="485389682")
    ap.add_argument("--pages", type=int, default=2)
    args = ap.parse_args()

    from openpyxl import load_workbook
    wb = load_workbook(DATA / "最优音频清单.xlsx")
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    # 现有条目：按曲名归一 -> 最高码率
    cur = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        note = str(r[idx["备注"]] or "") if "备注" in idx else ""
        if "已删除" in note or "已归档" in note:
            continue
        src = str(r[idx["来源"]] or "")
        if not src.startswith("B站-"):
            continue
        m = re.search(r"(\d+)\s*kbps", str(r[idx["级别"]] or ""))
        if not m:
            continue
        song = re.sub(r"^\[[^\]]+\]", "", Path(str(r[idx["文件名"]] or "")).stem)
        key = (re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8], norm(song))
        rec = {"kbps": int(m.group(1)), "src": src, "file": str(r[idx["文件名"]])}
        if key not in cur or rec["kbps"] > cur[key]["kbps"]:
            cur[key] = rec

    h = AB.headers()
    vids = AU.space(AB.DL, h, args.mid, args.pages)
    print(f"UP {args.mid} 空间 {len(vids)} 条；库里可比条目 {len(cur)}")
    ups = []
    for v in vids:
        bv, title = v.get("bvid"), v.get("title") or ""
        q = AB.streams(bv, h)
        ak = q.get("a_kbps") or 0
        if ak <= 150:
            continue
        d8 = guess_date(title)
        city = next((c for c in CITIES if c in title), "")
        # 候选曲名：去掉【】/@ 前后缀
        t = re.sub(r"^【[^】]*】", "", title)
        cand = None
        for (d, s), rec in cur.items():
            if s and s in norm(t) and rec["kbps"] < ak * 0.92:
                if d8 and d and d != d8:
                    continue
                cand = (d, s, rec); break
        if cand:
            ups.append({"bv": bv, "title": title[:52], "kbps": ak, "date": cand[0],
                        "song": cand[1], "now": cand[2]["kbps"], "file": cand[2]["file"][:34]})
    ups.sort(key=lambda x: -(x["kbps"] - x["now"]))
    print(f"可升级 {len(ups)} 条：")
    for x in ups[:20]:
        print(f"  {x['now']:>4} -> {x['kbps']:>4}kbps | {x['date']} {x['song'][:10]:12} | {x['bv']} {x['title'][:38]}")
    (DATA / "升级候选清单.md").write_text(
        "\n".join(["# 升级候选（只报告，不改文件）", "",
                   "| 现有 | 候选 | 场次 | 曲目 | BV | 标题 |", "|---|---|---|---|---|---|"] +
                  [f"| {x['now']} | {x['kbps']} | {x['date']} | {x['song'][:14]} | {x['bv']} | {x['title'][:40]} |" for x in ups]),
        encoding="utf-8")
    print("\n写出 data/升级候选清单.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
