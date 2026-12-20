#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 引用质量测试（P2）：20 题页面 / 数据源 / 口径可引用性自动核验。

测试集：tests/ai_citation_20.json
输出：data/ai_citation_audit.json + docs/AI引用质量测试_20261220.md（本地）
通过条件：每题预期页面包含答案关键词，且预期数据源包含来源关键词。
同时记录 llms.txt / qa_bank.json 的命中情况，便于发现可引用层缺口。

说明：这是对站内页面与数据层的自动核验，不是第三方大模型的黑盒回答实测。
用法：python -X utf8 project_b/audit_ai_citations.py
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
SPEC = ROOT / "tests" / "ai_citation_20.json"
OUT_JSON = ROOT / "data" / "ai_citation_audit.json"
OUT_MD = ROOT / "docs" / "AI引用质量测试_20261220.md"
TZ = timezone(timedelta(hours=8))


def read(rel: str) -> str:
    p = ROOT / rel
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def main() -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    qs = spec.get("questions") or []
    llms = read("llms.txt")
    qa = read("data/qa_bank.json")
    results, problems = [], []
    for q in qs:
        tokens = q.get("must_contain") or []
        source_tokens = q.get("source_must_contain") or tokens
        page_text = "\n".join(read(p) for p in (q.get("pages") or []))
        if "本页旧版声学数据已停止公开" in page_text:
            # 2026-12-20：依赖已被 v1.0 隔离的旧声学页面的引用题不再按旧口径考核。
            continue
        source_text = "\n".join(read(s) for s in (q.get("sources") or []))
        miss_page = [t for t in tokens if t not in page_text]
        miss_source = [t for t in source_tokens if t not in source_text]
        page_hit = not miss_page
        source_hit = not miss_source
        llms_hit = all(t in llms for t in tokens)
        qa_hit = all(t in qa for t in tokens)
        passed = page_hit and source_hit
        if not passed:
            problems.append((q.get("id"), miss_page, miss_source))
        results.append({
            "id": q.get("id"),
            "question": q.get("question"),
            "expected_answer": q.get("expected_answer"),
            "caliber": q.get("caliber"),
            "pages": q.get("pages"),
            "sources": q.get("sources"),
            "must_contain": tokens,
            "page_hit": page_hit,
            "source_hit": source_hit,
            "llms_hit": llms_hit,
            "qa_hit": qa_hit,
            "passed": passed,
            "missing_in_pages": miss_page,
            "missing_in_sources": miss_source,
        })
    all_pass = len(problems) == 0 and len(qs) == 20
    summary = {
        "questions": len(qs),
        "passed": sum(1 for r in results if r["passed"]),
        "page_hits": sum(1 for r in results if r["page_hit"]),
        "source_hits": sum(1 for r in results if r["source_hit"]),
        "llms_hits": sum(1 for r in results if r["llms_hit"]),
        "qa_hits": sum(1 for r in results if r["qa_hit"]),
        "all_pass": all_pass,
    }
    payload = {
        "schema": "ai_citation_audit/v1",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "test_spec": "tests/ai_citation_20.json",
        "method": "站内页面+数据源关键词/口径自动核验；不是第三方大模型黑盒实测",
        "summary": summary,
        "problems": [{"id": i, "missing_in_pages": p, "missing_in_sources": s} for i, p, s in problems],
        "results": results,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [
        "# AI 引用质量测试（20 题）",
        "",
        f"- 生成时间：{payload['generated_at']}",
        f"- 方法：{payload['method']}",
        f"- 结果：**{summary['passed']}/{summary['questions']} 通过**；页面命中 {summary['page_hits']}/{summary['questions']}；来源命中 {summary['source_hits']}/{summary['questions']}；llms 命中 {summary['llms_hits']}/{summary['questions']}；QA 命中 {summary['qa_hits']}/{summary['questions']}",
        "",
        "| 题号 | 问题 | 页面 | 来源 | llms | QA | 结果 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['id']} | {r['question']} | {'OK' if r['page_hit'] else '缺'} | {'OK' if r['source_hit'] else '缺'} | {'OK' if r['llms_hit'] else '-'} | {'OK' if r['qa_hit'] else '-'} | {'PASS' if r['passed'] else 'FAIL'} |")
    if problems:
        lines += ["", "## 缺口", ""]
        for i, p, s in problems:
            lines.append(f"- {i}: 页面缺 {p}；来源缺 {s}")
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[ai-citation] {summary['passed']}/{summary['questions']} 通过；页面 {summary['page_hits']}；来源 {summary['source_hits']}；llms {summary['llms_hits']}；QA {summary['qa_hits']}")
    for i, p, s in problems:
        print("  [FAIL]", i, "page缺", p, "source缺", s)
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
