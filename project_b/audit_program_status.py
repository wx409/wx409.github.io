# -*- coding: utf-8 -*-
"""audit_program_status.py —— 状态 vs 名称一致性（节目/宣传物料/歌曲）

规则：
  program_like  = 含 (节目) / 系列标记（睡前故事与酒/王晰请回答/小酒馆/城市漫行/疯读小说）
  material_like = 已知宣传物料（原声/预告/拍摄/报道/扫楼/拾穗/回信/分享会/邀你/疑似/精选）
  节目但状态不是播客 → bug
  物料但状态不是宣传物料 → bug
  状态是播客/宣传物料但名称不像 → review
输出 data/graph/program_status_audit.json / .md
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
XLSX = Path(r"E:\wx\收听人数（2026.7.24）.xlsx")
OUT = ROOT / "data" / "graph"

MATERIAL_EXACT = {
    "@王晰创作的原声", "@行走的巨蟹创作的原声",
    "EllE拍摄#声入人心 蔡程昱  阿云嘎Musical  # 郑云龙王晰",
    "《酷狗TOP500热门精选》第五十一期", "《重游往昔》音乐分享会",
    "乐见大牌·前线君EP276：王晰 欢迎观看《男人三十》系列报道",
    "王晰x火箭少女101吴宣仪《偏执》15s预告", "王晰《不说》邀你听",
    "王晰拾穗计划",
    "王晰的回信｜有些经历一定是可以感同身受的",
    '神仙低音王晰惊喜扫楼！限定”独宠”Q音的你',
}
MATERIAL_KEYS = ("预告", "拍摄", "报道", "扫楼", "拾穗", "回信", "分享会", "邀你", "疑似")


def is_program_like(name: str) -> bool:
    n = str(name or "")
    if "(节目)" in n or "（节目）" in n:
        return True
    return any(x in n for x in ("睡前故事与酒", "王晰，请回答", "王晰请回答", "小酒馆", "城市漫行", "疯读小说"))


def is_material_like(name: str) -> bool:
    n = str(name or "").strip()
    if n in MATERIAL_EXACT:
        return True
    return any(x in n for x in MATERIAL_KEYS)


def main() -> int:
    df = pd.read_excel(XLSX, sheet_name=0)
    df["mid"] = df["ngrid_链接"].astype(str).str.extract(r"[?&]mid=([A-Za-z0-9]+)")[0]
    rows = []
    for i, r in df.iterrows():
        name = str(r["歌曲名称"]).strip()
        status = str(r["状态"]).strip()
        prog = is_program_like(name)
        mat = is_material_like(name)
        is_pod = "播客" in status
        is_mat = "宣传物料" in status
        # 节目优先：节目名里也可能带“预告”，不能按物料判
        if prog:
            if not is_pod:
                rows.append({"kind": "program", "excel_row": int(i) + 2, "name": name,
                             "status": status, "mid": r["mid"], "severity": "bug"})
        elif mat:
            if not is_mat:
                rows.append({"kind": "material", "excel_row": int(i) + 2, "name": name,
                             "status": status, "mid": r["mid"], "severity": "bug"})
        elif is_pod:
            rows.append({"kind": "podcast", "excel_row": int(i) + 2, "name": name,
                         "status": status, "mid": r["mid"], "severity": "review"})
        elif is_mat:
            rows.append({"kind": "material", "excel_row": int(i) + 2, "name": name,
                         "status": status, "mid": r["mid"], "severity": "review"})

    bugs = [x for x in rows if x["severity"] == "bug"]
    review = [x for x in rows if x["severity"] == "review"]
    prog_n = sum(1 for n in df["歌曲名称"] if is_program_like(n))
    mat_n = sum(1 for n in df["歌曲名称"] if is_material_like(n) and not is_program_like(n))
    pod_n = sum(1 for s in df["状态"] if "播客" in str(s))
    mat_st_n = sum(1 for s in df["状态"] if "宣传物料" in str(s))
    out = {"program_like": prog_n, "podcast_status": pod_n,
           "material_like": mat_n, "material_status": mat_st_n,
           "bugs": len(bugs), "review": len(review), "rows": rows}
    from public_song_display import read_review
    from operational_raw import audit_projection
    audit_projection(out, read_review(ROOT))
    (OUT / "program_status_audit.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# 状态 vs 名称一致性", "",
          f"> program_like {prog_n}｜podcast {pod_n}｜material_like {mat_n}｜material_status {mat_st_n}"
          f"｜bug {len(bugs)}｜review {len(review)}", "",
          "## bug（节目/物料但状态不对）", ""]
    md += [f"- {x['kind']}｜行 {x['excel_row']}｜{x['name']}｜{x['status']}" for x in bugs] or ["- 无"]
    md += ["", "## review（状态是播客/物料但名称不像）", ""]
    md += [f"- {x['kind']}｜行 {x['excel_row']}｜{x['name']}｜{x['status']}" for x in review] or ["- 无"]
    (OUT / "program_status_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"program_like {prog_n}｜podcast {pod_n}｜material_like {mat_n}｜material {mat_st_n}"
          f"｜bug {len(bugs)}｜review {len(review)}")
    for x in bugs:
        print("BUG", x)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
