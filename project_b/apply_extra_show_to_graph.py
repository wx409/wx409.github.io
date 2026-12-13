# -*- coding: utf-8 -*-
"""apply_extra_show_to_graph.py —— 把 extra_setlists 的场次补进 entity_index / KB（幂等）

为什么单独做：
  `build_entity_index.py` 的现场关系来自巡演长表，不认识 `data/extra_setlists.json`；
  `build_kb_graph.py` 本次重跑会把 KB 回退到旧版（已从 HEAD 恢复，暂不重跑）。
  所以这里做**定点补录**：只加 2019-04-14 这一场，不重算整库。

用法：
  python -X utf8 project_b/apply_extra_show_to_graph.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
EXTRA = DATA / "extra_setlists.json"
ENTITY_INDEX = ROOT / "entity_index.json"
KB = DATA / "kb"


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p: Path, obj, indent: int = 2) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=indent), encoding="utf-8")


def main() -> int:
    extra = load(EXTRA, {}).get("shows") or {}
    if not extra:
        print("extra_setlists 为空")
        return 0

    # ---------- entity_index ----------
    ei = load(ENTITY_INDEX, {})
    songs = ei.get("songs") or {}
    added_live = 0
    for date, rec in extra.items():
        city = rec.get("city") or ""
        venue = rec.get("venue") or ""
        tour = rec.get("tour") or "其他"
        scene = rec.get("scene") or city
        for s in rec.get("songs") or []:
            node = songs.get(str(s.get("title") or "").strip())
            if not isinstance(node, dict):
                continue
            live = node.setdefault("live", [])
            if any(x.get("date") == date for x in live):
                continue
            live.append({
                "date": date,
                "city": city,
                "venue": venue,
                "tour": tour,
                "name": scene,
                "url": None,
            })
            live.sort(key=lambda x: x.get("date") or "")
            added_live += 1
    if added_live:
        save(ENTITY_INDEX, ei)
    print(f"entity_index: 补 live 关系 {added_live} 条")

    # ---------- KB ----------
    ents = load(KB / "entities.json", {})
    rels = load(KB / "relations.json", [])
    man = load(KB / "manifest.json", {})
    if not isinstance(ents, dict) or not isinstance(rels, list):
        print("KB 结构异常，跳过")
        return 1

    added_ent = added_rel = 0
    for date, rec in extra.items():
        city = rec.get("city") or ""
        sid = f"show:{date}-{city}"
        if sid not in ents.get("entities", {}):
            ents.setdefault("entities", {})[sid] = {
                "type": "show",
                "name": f"{date} {city} {rec.get('scene') or ''}".strip(),
                "aliases": [],
                "attrs": {
                    "venue": rec.get("venue") or "",
                    "tour": rec.get("tour") or "其他",
                    "theme": rec.get("theme") or "",
                },
            }
            added_ent += 1
        if not any(r.get("source") == sid and r.get("type") == "in_city" for r in rels):
            rels.append({
                "source": sid,
                "type": "in_city",
                "target": f"city:{city}",
                "context": "show",
                "source_ref": "data/extra_setlists.json",
            })
            added_rel += 1
        if not any(r.get("type") == "has_show" and r.get("target") == sid for r in rels):
            rels.append({
                "source": "person:wangxi",
                "type": "has_show",
                "target": sid,
                "context": "show",
                "source_ref": "data/extra_setlists.json",
            })
            added_rel += 1

    if added_ent:
        ents["entity_count"] = len(ents.get("entities", {}))
    if added_rel:
        man["relations"] = len(rels)
    if added_ent:
        by = man.get("entities_by_type") or {}
        by["show"] = int(by.get("show") or 0) + added_ent
        man["entities_by_type"] = by
        man["generated_at"] = "2026-12-13 10:35"
    if added_ent or added_rel:
        save(KB / "entities.json", ents, indent=1)
        save(KB / "relations.json", rels, indent=1)
        save(KB / "manifest.json", man, indent=1)
    else:
        print("KB: 无变化，不写")
    print(f"KB: 新增 show 实体 {added_ent} / in_city 关系 {added_rel}；"
          f"entities={ents.get('entity_count')} relations={len(rels)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
