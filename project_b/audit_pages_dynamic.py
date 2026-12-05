#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_pages_dynamic.py —— 全站页面「写死 vs 动态」审计

输入：E:\\wx\\index_records\\wx.github.io网页列表.xlsx（URL 清单）
输出：docs/动态化审计_20261205.md

判定：
  动态：页面含 fetch( 或引用 .json / .csv 数据文件
  写死风险：出现「更新 20xx-xx-xx」「共 N 首/场/城/张」「待补」等硬编码模式，
            且与页面数据源无关（人工复核清单里的 high 项）
"""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import unquote
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\wx409.github.io")
XLSX = Path(r"E:\wx\index_records\wx.github.io网页列表.xlsx")
OUT = ROOT / "docs" / "动态化审计_20261205.md"

PATTERNS = {
    "写死更新日期": r"更新\s*20\d{2}-\d{2}-\d{2}",
    "写死年份范围": r"20\d{2}–20\d{2}|20\d{2}-20\d{2}",
    "写死数量(首/场/城/张)": r"(共|累计)?\s*\d+\s*(首|场|城|张)(曲目|专辑|EP)?",
    "待补/待补充": r"待补充|待补",
    "写死榜单名次": r"第\s*\d+\s*名|排名\s*\d+",
}


def url_to_file(u: str) -> Path | None:
    u = str(u).strip()
    if not u.startswith("http"):
        return None
    path = unquote(u.split("wx409.github.io", 1)[-1]).split("?")[0].split("#")[0]
    if path in ("", "/"):
        path = "/index.html"
    local = ROOT / path.lstrip("/")
    if local.is_dir():
        local = local / "index.html"
    return local


def main() -> int:
    x = pd.ExcelFile(XLSX)
    df = pd.read_excel(XLSX, sheet_name=x.sheet_names[0])
    rows = []
    for _, r in df.iterrows():
        u = r.get("URL")
        f = url_to_file(u) if isinstance(u, str) else None
        if not f or not f.exists():
            rows.append({"url": u, "file": "", "status": "缺失", "dynamic": "", "hits": {}})
            continue
        t = f.read_text(encoding="utf-8", errors="ignore")
        dynamic = ("fetch(" in t) or (".json" in t) or (".csv" in t)
        hits = {}
        for k, pat in PATTERNS.items():
            n = len(re.findall(pat, t))
            if n:
                hits[k] = n
        rows.append({"url": u, "file": str(f.relative_to(ROOT)), "status": "存在",
                     "dynamic": "动态" if dynamic else "静态", "hits": hits})

    total = len(rows)
    exist = [r for r in rows if r["status"] == "存在"]
    dyn = [r for r in exist if r["dynamic"] == "动态"]
    risky = [r for r in exist if r["hits"]]

    lines = [
        "# 全站页面「写死 vs 动态」审计",
        "",
        f"> 扫描时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}　｜　清单：`wx.github.io网页列表.xlsx`（{total} 条）",
        "",
        "## 总览",
        "",
        f"- 清单条目：**{total}**",
        f"- 本地存在：**{len(exist)}**（缺失 {total - len(exist)}）",
        f"- 含动态数据读取（fetch/json/csv）：**{len(dyn)}**",
        f"- 出现写死模式：**{len(risky)}**",
        "",
        "## 建议优先处理（写死模式命中最多，且页面非动态）",
        "",
        "| 页面 | 动态 | 命中 |",
        "|---|---|---|",
    ]
    risky.sort(key=lambda r: (r["dynamic"] == "动态", -sum(r["hits"].values())))
    for r in risky[:40]:
        hs = "、".join(f"{k}×{v}" for k, v in r["hits"].items())
        lines.append(f"| {r['file']} | {r['dynamic']} | {hs} |")
    lines += ["", "## 全部页面明细", "", "| 页面 | 动态 | 命中模式 |", "|---|---|---|"]
    for r in exist:
        hs = "、".join(r["hits"].keys()) or "—"
        lines.append(f"| {r['file']} | {r['dynamic']} | {hs} |")
    if total - len(exist):
        lines += ["", "## 清单里本地缺失的页面", ""]
        for r in rows:
            if r["status"] == "缺失":
                lines.append(f"- {r['url']}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"清单 {total}｜存在 {len(exist)}｜动态 {len(dyn)}｜写死命中 {len(risky)}")
    print("写出", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
