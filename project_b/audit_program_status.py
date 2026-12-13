# -*- coding: utf-8 -*-
"""audit_program_status.py —— 状态 vs 名称一致性（节目/歌曲）

规则：
  program_like = 含 (节目) / 第N期（且非现场Live）/ 睡前故事与酒 / 王晰请回答 / 小酒馆 / 城市漫行 / 疯读小说
  program_like 且 状态不含「播客」 → bug
  状态含「播客」但 program_like=False → review（可能是漏标/误标）
输出 data/graph/program_status_audit.json / .md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\wx409.github.io")
XLSX = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")
OUT = ROOT / "data" / "graph"


def is_program_like(name: str) -> bool:
    n = str(name or "")
    if "(节目)" in n or "（节目）" in n:
        return True
    if any(x in n for x in ("睡前故事与酒", "王晰，请回答", "王晰请回答", "小酒馆", "城市漫行", "疯读小说")):
        return True
    # 不再用泛化的「第N期」判定：真歌现场（云与海 第9期、黎明前的黑暗 第2期）会被误伤。
    return False


def main() -> int:
    df = pd.read_excel(XLSX, sheet_name=0)
    df["mid"] = df["ngrid_链接"].astype(str).str.extract(r"[?&]mid=([A-Za-z0-9]+)")[0]
    rows = []
    for i, r in df.iterrows():
        name = str(r["歌曲名称"]).strip()
        status = str(r["状态"]).strip()
        prog = is_program_like(name)
        is_pod = "播客" in status
        if prog != is_pod:
            rows.append({
                "excel_row": int(i) + 2, "name": name, "status": status,
                "mid": r["mid"], "program_like": prog,
                "severity": "bug" if prog and not is_pod else "review",
            })
    bugs = [x for x in rows if x["severity"] == "bug"]
    review = [x for x in rows if x["severity"] == "review"]
    prog_n = sum(1 for n in df["歌曲名称"] if is_program_like(n))
    pod_n = sum(1 for s in df["状态"] if "播客" in str(s))
    out = {"program_like": prog_n, "podcast_status": pod_n,
           "bugs": len(bugs), "review": len(review), "rows": rows}
    (OUT / "program_status_audit.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# 状态 vs 名称一致性", "",
          f"> program_like {prog_n}｜播客状态 {pod_n}｜bug {len(bugs)}｜review {len(review)}", "",
          "## bug（节目但状态不是播客）", ""]
    md += [f"- 行 {x['excel_row']}｜{x['name']}｜{x['status']}" for x in bugs] or ["- 无"]
    md += ["", "## review（播客状态但名称不像节目）", ""]
    md += [f"- 行 {x['excel_row']}｜{x['name']}｜{x['status']}" for x in review] or ["- 无"]
    (OUT / "program_status_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"program_like {prog_n}｜podcast {pod_n}｜bug {len(bugs)}｜review {len(review)}")
    for x in bugs:
        print("BUG", x["excel_row"], x["name"], x["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
