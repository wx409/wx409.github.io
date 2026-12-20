#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-C1：事实注册表 + QA 引用 + 20 题三层映射审计。

输出/更新：data/ai_citation_map.json（20 题 -> 页面 / QA / KB）
用法：python -X utf8 project_b/audit_fact_registry.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "data" / "fact_registry.json"
SPEC = ROOT / "tests" / "ai_citation_20.json"
QA = ROOT / "data" / "qa_bank.json"
MAP = ROOT / "data" / "ai_citation_map.json"
REQUIRED = ("id", "question_id", "label", "value", "caliber", "sources", "evidence_level", "limitations", "updated_at")


def main() -> int:
    problems = []
    if not REG.exists():
        print("[FAIL] 缺少 data/fact_registry.json")
        return 1
    raw = REG.read_text(encoding="utf-8")
    if re.search(r"[A-Za-z]:\\", raw):
        problems.append("fact_registry.json 含本机绝对路径")
    reg = json.loads(raw)
    facts = reg.get("facts") or []
    if len(facts) != 20:
        problems.append(f"事实条数应为 20，实际 {len(facts)}")
    ids = [f.get("id") for f in facts]
    qids = [f.get("question_id") for f in facts]
    if len(set(ids)) != len(ids):
        problems.append("事实 ID 不唯一")
    if len(set(qids)) != len(qids):
        problems.append("question_id 不唯一")
    fmap = {}
    for f in facts:
        for k in REQUIRED:
            if not f.get(k):
                problems.append(f"{f.get('id')} 缺少字段 {k}")
        fmap[f.get("id")] = f
        for src in f.get("sources") or []:
            if src.get("type") == "page":
                url = str(src.get("url", ""))
                rel = url.replace("https://wx409.github.io/", "")
                if not (ROOT / rel).exists():
                    problems.append(f"{f.get('id')} 来源页面不存在：{url}")
            elif src.get("type") == "data":
                p = ROOT / str(src.get("path", ""))
                if not p.exists():
                    problems.append(f"{f.get('id')} 来源数据不存在：{src.get('path')}")
    # QA references
    qa = json.loads(QA.read_text(encoding="utf-8"))
    qa_items = qa.get("items") or []
    qa_by_id = {x.get("id"): x for x in qa_items if x.get("id")}
    for q in qa_items:
        for fid in q.get("fact_ids") or []:
            if fid not in fmap:
                problems.append(f"QA {q.get('id')} 引用未知 fact_id: {fid}")
        for c in q.get("citations") or []:
            url = str(c.get("url", ""))
            if url.startswith("https://wx409.github.io/"):
                rel = url.replace("https://wx409.github.io/", "")
                if not (ROOT / rel).exists() and not (ROOT / rel / "index.html").exists():
                    problems.append(f"QA {q.get('id')} 引用页面不存在：{url}")
    # 20-question test and three-layer map
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    qs = spec.get("questions") or []
    if len(qs) != 20:
        problems.append(f"20 题测试集条数：{len(qs)}")
    by_qid = {f.get("question_id"): f for f in facts}
    mapped = []
    for q in qs:
        qid = q.get("id")
        f = by_qid.get(qid)
        if not f:
            problems.append(f"测试题 {qid} 未映射事实 ID")
            continue
        qa_hits = [x.get("id") for x in qa_items if f.get("id") in (x.get("fact_ids") or [])]
        mapped.append({
            "question_id": qid, "question": q.get("question"), "fact_id": f.get("id"),
            "page_layer": {"pages": q.get("pages"), "citations": [a.get("url") for a in [f] for a in f.get("sources", []) if a.get("type") == "page"]},
            "qa_layer": {"entry_ids": qa_hits, "covered": bool(qa_hits)},
            "kb_layer": {"sources": f.get("sources"), "caliber": f.get("caliber"), "limitations": f.get("limitations")},
            "citations": q.get("sources"),
        })
    map_payload = {
        "schema": "ai_citation_map/v1", "generated_at": reg.get("generated_at"),
        "description": "20 题到页面 / QA / KB 三层映射；QA 只承担高频题，未要求全部 20 题进入 llms 或 QA。",
        "questions": mapped,
        "summary": {"questions": len(mapped), "qa_covered": sum(1 for m in mapped if m["qa_layer"]["covered"]), "kb_covered": len(mapped)},
    }
    MAP.write_text(json.dumps(map_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    if problems:
        for p in problems:
            print("[FAIL]", p)
        print(f"结论：{len(problems)} 项问题")
        return 1
    print(f"[OK] fact_registry {len(facts)} 条；QA 引用型 {sum(1 for x in qa_items if x.get('fact_ids'))} 条；20 题三层映射完成（QA 覆盖 {map_payload['summary']['qa_covered']}/20）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
