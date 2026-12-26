# -*- coding: utf-8 -*-
"""audit_base_names.py —— 校验「歌曲名称.1（基名）」是否等于「歌曲名称去尾部括号」

只读，不改 xlsx。输出：
  data/graph/base_name_audit.json
  data/graph/base_name_audit.md

分类：
  bug     基名不在原名里 / 基名是演唱者但原名不是「基名+括号副标题」
  review  尾部括号差异、组合曲、节目名等，需要人工看
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
XLSX = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")
OUT = ROOT / "data" / "graph"
TAIL = re.compile(r"\s*[（(\[【][^）)\]】]{0,40}[）)\]】]\s*$")


def strip_tail(s: str) -> str:
    # 去掉**所有**尾部括号组，而不是只去一层：
    # 「因为爱情 (CCTV现场) (Live)」应得「因为爱情」，不是「因为爱情 (CCTV现场)」
    out = str(s or "").strip()
    prev = None
    while prev != out:
        prev = out
        out = TAIL.sub("", out).strip()
    return out


def main() -> int:
    df = pd.read_excel(XLSX, sheet_name=0)
    df["mid"] = df["ngrid_链接"].astype(str).str.extract(r"[?&]mid=([A-Za-z0-9]+)")[0]
    rows = []
    for i, r in df.iterrows():
        name = str(r["歌曲名称"]).strip()
        base = str(r["歌曲名称.1"]).strip()
        status = str(r["状态"]).strip()
        performer = str(r["演唱者"]).strip()
        if "播客" in status or "宣传物料" in status:
            continue  # 节目名/物料名单独处理
        expected = strip_tail(name)
        if base == expected:
            continue
        reasons = []
        program_like = ("(节目)" in name or "（节目）" in name or
                        bool(re.search(r"第\s*\d+\s*集", name)) or "疯读小说" in name)
        if program_like:
            reasons.append("program_like")
        if base and base not in name:
            reasons.append("base_not_in_name")
        if base == performer:
            reasons.append("base_is_performer")
        if len(base) <= 1:
            reasons.append("base_too_short")
        if "+" in name or "＋" in name:
            reasons.append("medley")
        if not reasons:
            reasons.append("suffix_diff")
        severity = "bug" if (not program_like and
                            ("base_not_in_name" in reasons or
                             ("base_is_performer" in reasons and base not in name))) else "review"
        rows.append({
            "excel_row": int(i) + 2,
            "name": name,
            "base_name": base,
            "expected_base": expected,
            "performer": performer,
            "status": status,
            "mid": r["mid"],
            "reasons": reasons,
            "severity": severity,
        })

    bugs = [x for x in rows if x["severity"] == "bug"]
    review = [x for x in rows if x["severity"] == "review"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "base_name_audit.json").write_text(
        json.dumps({"count": len(rows), "bugs": len(bugs), "review": len(review),
                    "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# 基名一致性校验", "",
          f"> 源：`{XLSX.name}`｜行数 {len(df)}｜不一致 {len(rows)}（bug {len(bugs)} / review {len(review)}）", "",
          "## bug（基名不在原名里 / 把演唱者当基名）", "",
          "| Excel 行 | 歌曲名称 | 基名 | 期望 | mid | 原因 |",
          "|---:|---|---|---|---|---|"]
    for x in bugs:
        md.append(f"| {x['excel_row']} | {x['name']} | {x['base_name']} | {x['expected_base']} | `{x['mid']}` | {','.join(x['reasons'])} |")
    md += ["", "## review（尾部括号/组合曲/单字等，人工看）", "",
           "| Excel 行 | 歌曲名称 | 基名 | 期望 | mid | 原因 |",
           "|---:|---|---|---|---|---|"]
    for x in review[:120]:
        md.append(f"| {x['excel_row']} | {x['name']} | {x['base_name']} | {x['expected_base']} | `{x['mid']}` | {','.join(x['reasons'])} |")
    (OUT / "base_name_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"不一致 {len(rows)}｜bug {len(bugs)}｜review {len(review)}")
    for x in bugs:
        print("BUG", x["excel_row"], x["name"], "->", x["base_name"], x["reasons"])
    print("输出 data/graph/base_name_audit.{{json,md}}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
