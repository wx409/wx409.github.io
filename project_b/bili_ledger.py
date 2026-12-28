#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_ledger.py —— BV 线索台账：所有来源都留痕，未来可反查

汇总三样东西到 data/BV台账.md / .json：
  1 Excel「最优音频」里每条 B站/微博 来源（BV、分P、曲目、场合、码率、文件路径）
  2 拉黑清单（混剪/跨场，记录原因）
  3 用户提供过的线索链接（data/用户线索.json，手工维护的权威来源）

目的（用户要求）：未来要找某首歌/某场次，一定查得到当初是从哪条视频、哪个 UP 来的。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
XLSX = DATA / "最优音频清单.xlsx"
LEADS = DATA / "用户线索.json"


def main():
    from openpyxl import load_workbook
    from material_archive_roles import project_index, index_note
    wb = load_workbook(XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        src = str(r[idx["来源"]] or "")
        raw = str(r[idx["原始路径"]] or "")
        if not raw.startswith("http"):
            continue
        bv = ""
        m = re.search(r"(BV[0-9A-Za-z]+)", raw)
        if m:
            bv = m.group(1)
        page = ""
        mp = re.search(r"[?&]p=(\d+)", raw)
        if mp:
            page = mp.group(1)
        rows.append({"BV": bv, "page": page, "url": raw, "来源": src,
                     "巡次": r[idx["巡次"]], "日期": r[idx["日期"]], "城市": r[idx["城市"]],
                     "级别": r[idx["级别"]], "文件": r[idx["文件名"]],
                     "路径": r[idx["目标路径"]], "备注": (r[idx["备注"]] if "备注" in idx else "")})

    rows = [project_index(x) for x in rows]
    black = []
    bl = DATA / "ingest_blacklist.json"
    if bl.exists():
        black = json.loads(bl.read_text(encoding="utf-8"))

    leads = []
    if LEADS.exists():
        leads = json.loads(LEADS.read_text(encoding="utf-8"))

    md = ["# BV 线索台账", "",
          f"> 生成 {datetime.now():%Y-%m-%d %H:%M}｜在用条目 {len(rows)}｜拉黑 {len(black)}｜用户线索 {len(leads)}", "",
          "## 一、在用来源（点 BV 可回原视频）", "",
          "| BV | P | 巡次/日期/城市 | 曲目/文件 | 码率 | 状态 |", "|---|---|---|---|---|---|"]
    for x in sorted(rows, key=lambda y: (str(y["巡次"]), str(y["日期"]))):
        status = "已归档" if "已归档" in str(x["备注"] or "") else ("待核" if "待核" in str(x["备注"] or "") else "在用")
        link = f"[{x['BV']}](https://www.bilibili.com/video/{x['BV']}{'?p=' + x['page'] if x['page'] else ''})" if x["BV"] else (x["url"][:42] if x["url"] else "")
        md.append(f"| {link}{index_note(x)} | {x['page']} | {x['巡次']} {x['日期']} {x['城市']} | {str(x['文件'])[:40]} | "
                  f"{str(x['级别'])[:22]} | {status} |")

    if black:
        md += ["", "## 二、拉黑（混剪/跨场，禁止再入库）", "", "| BV | 原因 | 标题摘要 |", "|---|---|---|"]
        for b in black:
            md.append(f"| {b.get('bv','')} | {b.get('reason','')} | {str(b.get('title',''))[:50]} |")

    if leads:
        md += ["", "## 三、用户提供的线索（权威来源）", "", "| BV/链接 | 用途 | 备注 |", "|---|---|---|"]
        for l in leads:
            md.append(f"| {l.get('bv') or l.get('url','')} | {l.get('purpose','')} | {l.get('note','')} |")

    (DATA / "BV台账.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "BV台账.json").write_text(json.dumps({"items": rows, "blacklist": black, "leads": leads},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"台账写出：{len(rows)} 条来源，{len(black)} 条拉黑，{len(leads)} 条用户线索")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
