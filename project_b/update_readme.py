#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""update_readme.py —— 重写「最优音频」目录的 README（数据实时统计）
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
AUD = Path(r"E:\wx\王晰巡演_最优音频")
XLSX = ROOT / "data" / "最优音频清单.xlsx"


def main():
    from openpyxl import load_workbook
    wb = load_workbook(XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True)]

    files = [p for p in AUD.rglob("*") if p.is_file()]
    total_gb = round(sum(p.stat().st_size for p in files) / (1024 ** 3), 2)

    src = Counter()
    for r in rows:
        s = str(r[idx["来源"]] or "")
        if s.startswith("B站-"):
            src["B站"] += 1
        elif s.startswith("微博"):
            src["微博"] += 1
        elif "小卡带" in s:
            src["小卡带"] += 1
        elif "自录" in s:
            src["自录"] += 1
        elif "中控台" in s:
            src["中控台"] += 1
        elif "官方直传" in s:
            src["官方直传"] += 1
        else:
            src[s or "其它"] += 1

    cov = json.loads((ROOT / "data" / "song_coverage_status.json").read_text(encoding="utf-8"))
    talk = json.loads((ROOT / "data" / "talk覆盖.json").read_text(encoding="utf-8")) if (ROOT / "data" / "talk覆盖.json").exists() else []

    by_tour = defaultdict(lambda: [0, 0])
    for r in rows:
        t = str(r[idx["巡次"]] or "")
        by_tour[t][0] += 1
        try:
            by_tour[t][1] += float(r[idx["大小MB"]] or 0)
        except Exception:
            pass

    lines = [
        "# 王晰 一到六巡 · 最优音频集中目录",
        "",
        f"更新时间：2026-11-29　总计 **{len(files)} 个文件 / {total_gb} GB**",
        "",
        "## 一、目录规则",
        "",
        "    <巡次>\\<YYYYMMDD_城市>\\[来源]文件名",
        "",
        "来源前缀：",
        "",
        "| 前缀 | 含义 |",
        "|---|---|",
        "| `[小卡带]` | SD 卡录音机自录（ALAC 分曲 / 整场 WAV，44.1k/16bit 真无损） |",
        "| `[自录]` / `[自录视频抽音频]` | ZOOM / 大疆自录，部分 96kHz/24bit |",
        "| `[中控台]` | 工作室官微、调音台直出 |",
        "| `[微博-<作者>]` | 微博直拍视频抽出的音频 |",
        "| `[B站-<UP>]` | B站投稿（整场分P / 单曲），上限约 330kbps AAC |",
        "",
        "## 二、质量分级（选源优先级）",
        "",
        "| 级别 | 说明 |",
        "|---|---|",
        "| **S** | 真无损：小卡带（44.1k/16bit）、自录（最高 96k/24bit）、中控台直出 |",
        "| **A** | B站高码率音轨（≥190kbps）或整场分P |",
        "| **B** | B站低码率（<190kbps）、录音笔 |",
        "| **C** | 官方直传 m4a（中位 131kbps），**不复制**，仅在 Excel 登记 |",
        "| 档案 | 仅一句/片段，**不作声学分析**（备注已注明） |",
        "",
        "## 三、当前统计",
        "",
        f"- 清单在用行：**{len(rows)}**",
        "- 来源构成：",
        "",
        "| 来源 | 条数 |",
        "|---|---|",
    ]
    for k, v in src.most_common():
        lines.append(f"| {k} | {v} |")
    lines += ["", "- 按巡次：", "", "| 巡次 | 文件 | 体积 GB |", "|---|---|---|"]
    for t, (n, gb) in sorted(by_tour.items()):
        if t:
            lines.append(f"| {t} | {n} | {round(gb/1024,1)} |")

    lines += [
        "",
        "## 四、覆盖情况（2026-11-29 核对）",
        "",
        "| 巡次 | 曲目 | 缺口 |",
        "|---|---|---|",
    ]
    tour_songs = {"一巡": 341, "二巡": 233, "三巡": 238, "四巡": 169, "五巡": 156, "六巡": 37, "签唱会": 38}
    summ = cov.get("summary") or {}
    for t in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会"):
        miss = (summ.get(t) or {}).get("none", 0)
        lines.append(f"| {t} | {tour_songs.get(t,'')} | **{miss}** |")
    lines += [
        f"| **合计** | **{sum(tour_songs.values())}** | **{cov.get('missing_count', 0)}** |",
        "",
        f"- 另有 **{cov.get('suspect_count', 0)} 首**已在长表标注「疑似未唱」（多份整场分P 里都没有），不计入缺口",
        f"- talk（串词）覆盖：{sum(1 for x in talk if x.get('has_talk'))}/{len(talk)} 场" if talk else "",
        "",
        "## 五、配套文件",
        "",
        "| 文件 | 内容 |",
        "|---|---|",
        "| `D:\\wx409.github.io\\data\\最优音频清单.xlsx` | 全量清单（含 BV 号、原始链接） |",
        "| `data\\缺口登记.md` | 每场缺什么、原因、状态 |",
        "| `data\\疑似未唱.md` | 按整场分P 核对出的疑似未唱 |",
        "| `data\\talk覆盖.md` | talk 覆盖与转写状态 |",
        "| `data\\BV台账.md` | 每条来源的 BV / 原帖链接，未来可回查 |",
        "| `data\\成长线_同曲跨年.md` | 同曲跨年索引（做成长线用） |",
        "| `data\\升级候选清单.md` | 发现更高码率时的候选（只报告不改文件） |",
        "",
        "## 六、纪律",
        "",
        "1. **原始素材永不删除/移动**（小卡带、自录都在原目录），这里只是副本",
        "2. 同一场同一曲只保留最高码率版本；旧的删除前会在 Excel 备注记「已删除（被 xx kbps 替换）」",
        "3. 混剪、跨场合集、非王晰内容**一律不入库**（黑名单在 `data\\ingest_blacklist.json`）",
        "4. 极短片段（<90 秒）入库时备注标「仅片段，不作声学分析」",
        "5. 嘉宾曲目（长表备注含「嘉宾」）不要求收录",
        "",
        "## 七、生成脚本",
        "",
        "`D:\\wx409.github.io\\project_b\\` 下：",
        "",
        "- `song_coverage_audit.py` —— 逐曲覆盖核对（唯一的真相源）",
        "- `refresh_reports.py` —— 一键刷新全部报告",
        "- `bili_*.py` —— B站抓取（整场分P / 单曲 / UP 空间 / 合集 / 升级）",
        "- `weibo_video_fetch.py` —— 微博多视频帖抓取",
        "- `keep_dual_sources.py` —— 自录与小卡带双份保留",
        "",
    ]
    (AUD / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print("README 已更新:", AUD / "README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
