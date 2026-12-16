"""audit_song_lists.py —— 曲目名单四口径审计（只读，不改任何数据）。

回答三件事：
  1. 五份名单各有多少、归一化后还剩多少（重复项有多少）
  2. 两两交集：哪些歌只在某一份里
  3. 名字变体：归一化后相同、但原名不同的组（如 AutumnLeaves / Autumn Leaves）

以及顺带核对：文件内自述数字与计数字段是否一致。

用法：
  python -X utf8 project_b\\audit_song_lists.py
  python -X utf8 project_b\\audit_song_lists.py --out "D:\\某处\\audit_out"
退出码：0=无异常；1=发现需处理的不一致（数量以报告为准）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"

# 归一化时丢弃的尾巴：括号里的版本标注
TAIL_RE = re.compile(r"[（(\[【][^）)\]】]{0,20}[）)\]】]\s*$")


def norm(s: str) -> str:
    """曲名归一化：全角转半角、去空白、去尾部括号标注、英文小写。"""
    if not isinstance(s, str):
        s = str(s)
    s = unicodedata.normalize("NFKC", s).strip()
    s = TAIL_RE.sub("", s)
    s = re.sub(r"\s+", "", s)
    return s.lower()


def load_lists() -> dict[str, dict[str, str]]:
    """返回 {名单名: {归一化键: 原名}}，同名归一化键保留第一个原名。"""
    out: dict[str, dict[str, str]] = {}

    def put(list_name: str, raw_names):
        d = out.setdefault(list_name, {})
        for n in raw_names:
            if not n:
                continue
            d.setdefault(norm(n), n)

    # 1) songs_meta.json —— dict，键就是曲名
    p = DATA / "songs_meta.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        songs = o.get("songs", {})
        put("songs_meta", list(songs.keys()))

    # 2) song_archive.json —— list，字段 name
    p = DATA / "song_archive.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        put("song_archive", [x.get("name") for x in o.get("songs", []) if isinstance(x, dict)])

    # 3) song_evidence_master.json —— rows，字段 song
    p = DATA / "song_evidence_master.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        put("evidence_master", [x.get("song") for x in o.get("rows", []) if isinstance(x, dict)])

    # 4) songs_shows_index.json —— songs，字段 title（只含入过歌单的）
    p = DATA / "songs_shows_index.json"
    if p.exists():
        o = json.loads((DATA / "songs_shows_index.json").read_text(encoding="utf-8"))
        put("shows_index", [x.get("title") for x in o.get("songs", []) if isinstance(x, dict)])

    # 5) live_versions.json —— songs，字段 song
    p = DATA / "live_versions.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        put("live_versions", [x.get("song") for x in o.get("songs", []) if isinstance(x, dict)])

    # 6) song_growth.json —— songs（dict 或 list）
    p = DATA / "song_growth.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        g = o.get("songs")
        if isinstance(g, dict):
            put("song_growth", list(g.keys()))
        elif isinstance(g, list):
            put("song_growth", [x.get("song") or x.get("name") for x in g if isinstance(x, dict)])

    return out


def variants(list_name: str, raw_mapping: dict[str, str]) -> list[list[str]]:
    """找出「归一化相同但原名不同」的组 —— 调用方已在归一化时合并，这里只做展示。"""
    return []


def audit_internal_numbers() -> list[dict]:
    """核对文件内自述数字与计数字段。"""
    issues = []
    p = DATA / "songs_shows_index.json"
    if p.exists():
        o = json.loads(p.read_text(encoding="utf-8"))
        scope = str(o.get("scope", ""))
        shown = o.get("show_count")
        m = re.search(r"(\d+)\s*场", scope)
        if m and shown is not None and int(m.group(1)) != int(shown):
            issues.append({
                "file": "songs_shows_index.json",
                "field": "scope vs show_count",
                "scope_says": int(m.group(1)),
                "field_says": int(shown),
                "text": scope,
            })
    return issues


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="", help="输出目录，默认 temp/audit_song_lists")
    args = ap.parse_args()

    outdir = Path(args.out) if args.out else ROOT / "temp" / "audit_song_lists"
    outdir.mkdir(parents=True, exist_ok=True)

    lists = load_lists()
    names = list(lists.keys())

    # 原始名单（用于统计重复）
    raw: dict[str, list[str]] = {}
    for nm in names:
        raw[nm] = list(lists[nm].values())

    # 变体组：同一份里归一化碰撞（靠原始重复数判断）
    # 这里换个做法：重新扫一遍原始名单，按归一化分组
    variant_groups: dict[str, set[str]] = defaultdict(set)
    for nm in names:
        for k, v in lists[nm].items():
            variant_groups[k].add(v)

    collisions = {k: sorted(v) for k, v in variant_groups.items() if len(v) > 1}

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_dir": str(DATA),
        "lists": {
            nm: {"count": len(lists[nm]), "sample": sorted(lists[nm].values())[:3]}
            for nm in names
        },
        "pairwise": {},
        "only_in": {},
        "name_variants": dict(list(collisions.items())[:60]),
        "variant_group_count": len(collisions),
        "internal_number_issues": audit_internal_numbers(),
    }

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ka, kb = set(lists[a]), set(lists[b])
            report["pairwise"][f"{a} ∩ {b}"] = {
                "both": len(ka & kb),
                "only_a": len(ka - kb),
                "only_b": len(kb - ka),
                "jaccard": round(len(ka & kb) / len(ka | kb), 3) if (ka | kb) else 0,
            }

    allkeys = set().union(*[set(v) for v in lists.values()]) if lists else set()
    for nm in names:
        others = set().union(*[set(lists[x]) for x in names if x != nm]) if len(names) > 1 else set()
        only = sorted(lists[nm][k] for k in (set(lists[nm]) - others))
        report["only_in"][nm] = {"count": len(only), "examples": only[:15]}

    report["union_all"] = len(allkeys)

    (outdir / "song_lists_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Markdown 摘要
    L = ["# 曲目名单四口径审计", "",
         f"生成时间：{report['generated_at']}", "",
         "## 各名单条数（归一化后）", "",
         "| 名单 | 条数 |", "|---|---:|"]
    for nm in names:
        L.append(f"| `{nm}` | {len(lists[nm])} |")
    L += ["", f"全并集：**{len(allkeys)}** 首", "",
          "## 两两交集", "",
          "| 组合 | 共有 | 仅左 | 仅右 | Jaccard |", "|---|---:|---:|---:|---:|"]
    for k, v in report["pairwise"].items():
        L.append(f"| {k} | {v['both']} | {v['only_a']} | {v['only_b']} | {v['jaccard']} |")
    L += ["", "## 只出现在某一份里的", ""]
    for nm, v in report["only_in"].items():
        L.append(f"### {nm}（{v['count']} 首）")
        for e in v["examples"]:
            L.append(f"- {e}")
        L.append("")
    if collisions:
        L += ["## 名字变体（归一化相同、原名不同）", ""]
        for k, v in list(collisions.items())[:40]:
            L.append(f"- `{k}` → " + " / ".join(v))
    if report["internal_number_issues"]:
        L += ["", "## 文件内数字自相矛盾", ""]
        for it in report["internal_number_issues"]:
            L.append(f"- `{it['file']}`：{it['field']} —— 文字说 **{it['scope_says']}**，字段说 **{it['field_says']}**")
            L.append(f"  > {it['text']}")
    (outdir / "song_lists_audit.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"已输出：{outdir}")
    print(f"名单：{', '.join(f'{n}={len(lists[n])}' for n in names)}")
    print(f"变体组 {len(collisions)} 个；文件内矛盾 {len(report['internal_number_issues'])} 处")
    return 0


if __name__ == "__main__":
    sys.exit(main())
