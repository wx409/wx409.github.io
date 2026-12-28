#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_nightly_report.py —— 夜间运行记录（公开不再输出历史音高读数）。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from legacy_nightly_boundary import mark_nightly, verify_nightly, CURRENT_PAGE

ROOT = Path(__file__).resolve().parent.parent
LOG = Path(os.environ.get("WX409_NIGHTLY_LOG", r"E:\wx\论文素材_王晰作传\音域分析\轨迹\每晚增量日志.txt"))
OUT = Path(os.environ.get("WX409_NIGHTLY_PRIVATE_MD", r"E:\wx\论文素材_王晰作传\音域分析\轨迹\每晚增量报告_合集.md"))
PUB = ROOT / "data" / "vocal_nightly_history.json"


def parse_runs(raw):
    """Preserve raw legacy reading in private intermediate only (old and new log labels)."""
    blocks, cur = [], []
    for line in raw.splitlines():
        if re.match(r"\[\d{4}-\d{2}-\d{2} .*\] =+$", line):
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur:
            cur.append(line)
    if cur:
        blocks.append(cur)
    runs = []
    for b in blocks:
        text = "\n".join(b)
        if "现场层：素材" not in text:
            continue
        mt = re.search(r"\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}):", b[0])
        if not mt:
            continue
        songs = re.findall(r"\[[^\]]+\]\s+·\s+(.+?)｜(BV\w+)｜", text)
        cand = re.search(r"候选 (\d+) 条｜本次处理 (\d+) 条", text)
        total = re.search(r"现场层：素材 (\d+) 条", text)
        lowest = re.search(r"现场层：素材 \d+ 条｜(?:历史旧管线读数（非现行）|最低稳定音) ([^（(\r\n]+)", text)
        runs.append({"date": mt.group(1), "time": mt.group(2),
                     "candidates": int(cand.group(1)) if cand else None,
                     "processed": int(cand.group(2)) if cand else 0,
                     "songs": [{"song": s, "bv": bv} for s, bv in songs],
                     "materials": int(total.group(1)) if total else None,
                     "lowest": lowest.group(1).strip() if lowest else ""})
    return runs


def private_markdown(runs):
    lines = ["# 王晰 · 每晚声学增量合集（内部历史研究归档）", "",
             "> 旧管线读数仅留档，停止现行引用；不能作为音域极值、稳定最低/最高音或演唱能力依据。",
             "> 来源：`每晚增量.py` 原始日志，未经改写。",
             f"> 现行入口：https://wx409.github.io/{CURRENT_PAGE}", ""]
    for r in runs[-60:][::-1]:
        lines += ["## %s %s" % (r["date"], r["time"]), ""]
        lines.append("- 候选 %s 条；本次处理 **%s** 条" % (r["candidates"] if r["candidates"] is not None else "—", r["processed"]))
        if r["songs"]:
            lines.append("- 曲目：" + "、".join(("《%s》（误关联留档，不作此曲证据）" if (x.get("song"),x.get("bv")) == ("你","BV1wvJP6eE5M") else "《%s》") % x["song"] for x in r["songs"]))
        if r["materials"] is not None:
            lines.append("- 现场层累计：**%d** 条素材" % r["materials"])
        if r["lowest"]:
            # Never attach a song from today's archive to a different historical run.
            lines.append("- 历史旧管线读数（非现行、不可作结论）：%s" % r["lowest"])
        lines.append("")
    return "\n".join(lines)


def public_payload(runs, generated_at):
    doc = mark_nightly({"generated_at": generated_at, "runs": runs[-30:][::-1]})
    from material_identity_roles import annotate_nightly
    doc = annotate_nightly(doc)
    verify_nightly(doc)
    return doc


def main(log_path=LOG, out_path=OUT, pub_path=PUB):
    if not log_path.exists():
        print("no log")
        return
    runs = parse_runs(log_path.read_text(encoding="utf-8", errors="ignore"))
    public = public_payload(runs, datetime.now().strftime("%Y-%m-%d %H:%M"))
    out_path.write_text(private_markdown(runs), encoding="utf-8")
    pub_path.write_bytes(json.dumps(public, ensure_ascii=False, indent=1).encode("utf-8"))
    print("runs", len(runs), "->", out_path)


if __name__ == "__main__":
    main()
