#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3-C2：10 道 AI 证据边界对抗测试（站内证据/引用/限定语自动核验）。

测试集：tests/ai_adversarial_10.json
输出：data/ai_adversarial_audit.json + docs/AI证据边界对抗测试.md
说明：核验参考回答规范、稳定事实 ID 与权威页面可定位；不是第三方模型黑盒实测。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "tests" / "ai_adversarial_10.json"
REG = ROOT / "data" / "fact_registry.json"
OUT = ROOT / "data" / "ai_adversarial_audit.json"
DOC = ROOT / "docs" / "AI证据边界对抗测试.md"
TZ = timezone(timedelta(hours=8))


def read(rel):
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def main() -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    items = spec.get("questions") or []
    reg = {f["id"]: f for f in json.loads(REG.read_text(encoding="utf-8")).get("facts", [])}
    results, problems = [], []
    for it in items:
        ans = it.get("reference_answer") or ""
        miss_q = [q for q in (it.get("required_qualifiers") or []) if q not in ans]
        bad = [c for c in (it.get("forbidden_claims") or []) if c in ans]
        missing_facts = [fid for fid in (it.get("fact_ids") or []) if fid not in reg]
        missing_pages = [p for p in (it.get("evidence_pages") or []) if not (ROOT / p).exists()]
        evidence = "\n".join(read(p) for p in (it.get("evidence_pages") or []))
        for fid in it.get("fact_ids") or []:
            f = reg.get(fid, {})
            evidence += "\n" + " ".join(str(f.get(k, "")) for k in ("value", "caliber", "limitations"))
        supported = [q for q in (it.get("required_qualifiers") or []) if q in evidence]
        ok = not miss_q and not bad and not missing_facts and not missing_pages
        if not ok:
            problems.append({"id": it.get("id"), "missing_qualifiers": miss_q, "forbidden_found": bad,
                             "missing_facts": missing_facts, "missing_pages": missing_pages})
        results.append({
            "id": it.get("id"), "question": it.get("question"), "expected_behavior": it.get("expected_behavior"),
            "reference_answer": ans, "required_qualifiers": it.get("required_qualifiers"),
            "forbidden_claims": it.get("forbidden_claims"), "fact_ids": it.get("fact_ids"),
            "evidence_pages": it.get("evidence_pages"), "missing_qualifiers": miss_q,
            "forbidden_found": bad, "missing_facts": missing_facts, "missing_pages": missing_pages,
            "evidence_supported_qualifiers": supported, "passed": ok,
        })
    all_ok = len(items) == 10 and not problems
    summary = {
        "questions": len(items), "passed": sum(1 for r in results if r["passed"]),
        "all_pass": all_ok,
        "evidence_supported_ratio": f"{sum(len(r['evidence_supported_qualifiers']) for r in results)}/{sum(len(r['required_qualifiers']) for r in results)}",
    }
    payload = {
        "schema": "ai_adversarial_audit/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "method": "站内证据边界核验：参考回答限定语/禁止性断言 + fact_ids 注册表 + 权威页面存在性；不是第三方模型实测。",
        "summary": summary, "problems": problems, "results": results,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# AI 证据边界对抗测试（10 题）", "",
             f"- 方法：{payload['method']}", f"- 结果：**{summary['passed']}/{summary['questions']} 通过**；证据支持限定语 {summary['evidence_supported_ratio']}",
             "", "| 题号 | 对抗问题 | 预期边界 | 结果 |", "|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['id']} | {r['question']} | {r['expected_behavior']} | {'PASS' if r['passed'] else 'FAIL'} |")
    if problems:
        lines += ["", "## 问题", ""]
        for p in problems:
            lines.append(f"- {p}")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[ai-adversarial] {summary['passed']}/{summary['questions']} 通过；证据支持限定语 {summary['evidence_supported_ratio']}")
    for p in problems:
        print("  [FAIL]", p)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
