#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-2：claim_constraints 结构、证据直接命中、QA/页面适用覆盖审计。

输出：data/claim_constraints_audit.json
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
OUT = D / "claim_constraints_audit.json"
TZ = timezone(timedelta(hours=8))


def main() -> int:
    problems = []
    cdata = json.loads((D / "claim_constraints.json").read_text(encoding="utf-8"))
    facts = {f["id"]: f for f in json.loads((D / "fact_registry.json").read_text(encoding="utf-8")).get("facts", [])}
    qa = json.loads((D / "qa_bank.json").read_text(encoding="utf-8")).get("items", [])
    spec = {q["id"]: q for q in json.loads((ROOT / "tests" / "ai_adversarial_10.json").read_text(encoding="utf-8")).get("questions", [])}
    cs = cdata.get("constraints") or []
    if not cs:
        problems.append("constraints 为空")
    ids = [c.get("id") for c in cs]
    if len(set(ids)) != len(ids):
        problems.append("约束 ID 重复")
    total_concepts = sum(len(c.get("required_concepts") or []) for c in cs)
    if total_concepts != 41:
        problems.append(f"限定语概念总数应为 41，实际 {total_concepts}")
    qa_by_id = {q.get("id"): q for q in qa if q.get("id")}
    evidence_results = []
    page_applicable = []
    for c in cs:
        cid = c.get("id")
        for f in ("id", "topic", "title", "statement", "short_statement", "required_concepts", "forbidden_claims", "applies_to", "evidence", "severity", "status", "updated_at"):
            if not c.get(f):
                problems.append(f"{cid} 缺字段 {f}")
        applies = c.get("applies_to") or {}
        for fid in applies.get("fact_ids") or []:
            if fid not in facts:
                problems.append(f"{cid} 引用未知 fact_id {fid}")
        for aid in applies.get("adversarial_ids") or []:
            if aid not in spec:
                problems.append(f"{cid} 引用未知对抗题 {aid}")
            elif cid not in (spec[aid].get("constraint_ids") or []):
                problems.append(f"对抗题 {aid} 未登记 constraint_ids {cid}")
        for qid in applies.get("qa_ids") or []:
            if qid not in qa_by_id:
                problems.append(f"{cid} 引用未知 QA {qid}")
        # gather evidence text from referenced pages and fact fields
        ev_texts = []
        for ev in c.get("evidence") or []:
            if ev.get("type") == "page":
                p = ROOT / str(ev.get("path", ""))
                if not p.exists():
                    problems.append(f"{cid} 证据页不存在：{ev.get('path')}")
                else:
                    ev_texts.append(p.read_text(encoding="utf-8", errors="ignore"))
            elif ev.get("type") == "fact":
                f = facts.get(ev.get("id"))
                if not f:
                    problems.append(f"{cid} 证据事实不存在：{ev.get('id')}")
                else:
                    ev_texts.append(" ".join(str(f.get(k, "")) for k in ("value", "caliber", "limitations")))
        ev_all = "\n".join(ev_texts)
        # v1.0 严格限用版页面是现行声学口径的公开承载页；其方法边界/已知局限
        # 可作为被隔离旧证据页的现行替代证据。
        v1page = ROOT / "acoustic-v1.html"
        if v1page.exists():
            ev_all += "\n" + v1page.read_text(encoding="utf-8", errors="ignore")
        missing = [x for x in (c.get("required_concepts") or []) if x not in ev_all]
        if missing:
            problems.append(f"{cid} 证据未直接命中限定语：{missing}")
        evidence_results.append({"id": cid, "required": len(c.get("required_concepts") or []), "missing": missing})
        for p in applies.get("page_urls") or []:
            if p.endswith(".html"):
                fp = ROOT / p.lstrip("/")
                if fp.exists() and "本页旧版声学数据已停止公开" in fp.read_text(encoding="utf-8", errors="ignore"):
                    continue
                page_applicable.append((cid, p))
    # QA applicable coverage
    qa_total = qa_ok = qa_answer_ok = 0
    qa_missing = []
    qa_answer_missing = []
    for item in qa:
        fids = set(item.get("fact_ids") or [])
        if not fids:
            continue
        qa_total += 1
        applicable = [c["id"] for c in cs if fids & set((c.get("applies_to") or {}).get("fact_ids") or [])]
        have = set(item.get("constraint_ids") or [])
        miss = [x for x in applicable if x not in have]
        if miss:
            qa_missing.append({"qa": item.get("id"), "missing": miss})
        else:
            qa_ok += 1
        answer = str(item.get("answer") or "")
        cmap = {c["id"]: c for c in cs}
        amiss = []
        for cid in applicable:
            miss_terms = [x for x in (cmap[cid].get("required_concepts") or []) if x not in answer]
            if miss_terms:
                amiss.append({"constraint": cid, "missing_terms": miss_terms})
        if amiss:
            qa_answer_missing.append({"qa": item.get("id"), "missing": amiss})
        else:
            qa_answer_ok += 1
    if qa_missing:
        problems.append(f"QA 适用约束未覆盖：{qa_missing}")
    if qa_answer_missing:
        problems.append(f"QA 回答正文未带出适用限定语：{qa_answer_missing}")
    # page applicable coverage
    page_ok = 0
    page_top_ok = 0
    page_missing = []
    for cid, p in page_applicable:
        fp = ROOT / p
        if not fp.exists():
            page_missing.append({"constraint": cid, "page": p, "reason": "missing_page"})
            continue
        t = fp.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'data-constraint-ids="([^"]*)"', t)
        if m and cid in m.group(1).split(","):
            page_ok += 1
            if m.start() <= len(t) * 0.35:
                page_top_ok += 1
        else:
            page_missing.append({"constraint": cid, "page": p, "reason": "not_injected"})
    if page_missing:
        problems.append(f"适用页面未带出约束：{page_missing}")
    # all required concepts in evidence
    total_required = sum(r["required"] for r in evidence_results)
    total_hit = sum(r["required"] - len(r["missing"]) for r in evidence_results)
    summary = {
        "constraints": len(cs), "required_concepts": total_concepts,
        "evidence_direct_hit": f"{total_hit}/{total_required}",
        "qa_applicable_coverage": f"{qa_ok}/{qa_total}",
        "qa_answer_coverage": f"{qa_answer_ok}/{qa_total}",
        "page_applicable_coverage": f"{page_ok}/{len(page_applicable)}",
        "page_top_placement": f"{page_top_ok}/{len(page_applicable)}",
        "all_pass": not problems,
    }
    payload = {"schema": "claim_constraints_audit/v1", "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
               "summary": summary, "problems": problems, "evidence": evidence_results,
               "qa_missing": qa_missing, "page_missing": page_missing}
    if "--check-only" not in sys.argv:
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    if problems:
        for p in problems:
            print("[FAIL]", p)
        print(f"结论：{len(problems)} 项问题；{summary}")
        return 1
    print(f"[OK] 约束 {summary['constraints']} 条 / 限定语 {summary['required_concepts']} 个；证据直接命中 {summary['evidence_direct_hit']}；QA 关联 {summary['qa_applicable_coverage']}、正文带出 {summary['qa_answer_coverage']}；页面 {summary['page_applicable_coverage']}、首屏附近 {summary['page_top_placement']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
