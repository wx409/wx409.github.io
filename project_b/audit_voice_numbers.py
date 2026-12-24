#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格声学口径与旧 voice 页隔离审计（替代旧 voice.html 数字核对）。

不再用旧 YIN 数字（72/43 曲、旧 B1/F5、跨度/稳定性/颤音聚合）当现行标准。
唯一现行口径：data/acoustic_usable_v1.json（v1.0 严格限用版，仅两项短时候选，不确认极值/稳定音）。
任何旧声学配额被回灌到现行入口页、隔离页含旧监视块/旧读数或被改成 index/follow，均 fail closed（exit 1）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402


def validate(root: Path = ROOT) -> list[str]:
    root = Path(root)
    bad: list[str] = []
    try:
        policy = json.loads((root / "data" / "acoustic_usable_v1.json").read_text(encoding="utf-8"))
    except Exception as e:
        return [f"严格口径源不可读: {e}"]
    if policy.get("version") != "1.0":
        bad.append(f"acoustic_usable_v1.version 非 1.0: {policy.get('version')}")
    claims = policy.get("allowed_claims") or []
    if [c.get("id") for c in claims] != ["V1-TOUCH-B1-DUOTING", "V1-CAND-HIGH-F5"]:
        bad.append("allowed_claims 必须且只能是现行两项短时候选（V1-TOUCH-B1-DUOTING / V1-CAND-HIGH-F5）")
    for c in claims:
        if c.get("stable") is not False or any(c.get(k) is True for k in ("confirmed_minimum", "confirmed_maximum", "confirmed")):
            bad.append(f"现行候选越权标成稳定/已确认极值: {c.get('id')}")
    pos = str(policy.get("positioning") or "")
    if not pos or "不确认最低音" not in pos or "不构成完整音域测定" not in pos:
        bad.append("positioning 缺严格限用边界（不确认极值/不构成完整音域测定）")
    av = root / "acoustic-v1.html"
    if not av.exists():
        bad.append("缺少 acoustic-v1.html 现行唯一推荐口径页")
    else:
        t = av.read_text(encoding="utf-8", errors="ignore")
        if pos not in t:
            bad.append("acoustic-v1.html 未完整渲染 positioning")
        if "C+" not in t or "多听有益" not in t or "61.5–61.9Hz" not in t or "B1区低音触达候选" not in t:
            bad.append("acoustic-v1.html 缺现行低音触达候选（多听有益 B1区 61.5–61.9Hz，不列稳定音）")
        if "C" not in t or "带着一颗好心去流浪" not in t or "703Hz" not in t or "F5区短时高音候选" not in t:
            bad.append("acoustic-v1.html 缺现行高音候选（带着一颗好心去流浪 F5区约703Hz，不列最高音/稳定音）")
        if "禁止使用于正式小传/社媒的表述" not in t:
            bad.append("acoustic-v1.html 缺禁止表述边界")
    # 所有旧声学隔离页必须严格等于 quarantine STUB（noindex + meta refresh + canonical acoustic-v1.html），
    # voice.html 绝不能再出现 VOICE_LIVE / voiceStatus / 最低音 Top10 / 旧 B1 读数或 index,follow。
    stub = legacy.STUB.format()
    for rel in legacy.PAGES:
        p = root / rel
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if txt != stub:
            bad.append(f"隔离旧声学页未保持严格 quarantine STUB（可能回灌旧读数/改 robots/注入监视块）: {rel}")
        if "VOICE_LIVE_START" in txt or "voiceLive" in txt or "最低音 Top10" in txt or "最低音达 B1" in txt:
            bad.append(f"隔离旧页出现旧 voice 监视块/旧最低音读数: {rel}")
    # 现行入口页/摘要不得把旧 forbidden_phrases 当现行能力表述（历史边界页 why.html/acoustic-v1.html 与隔离旧页除外）。
    forbidden = policy.get("forbidden_phrases") or []
    current_pages = [
        "index.html", "vnext/index.html", "vnext/works.html", "vnext/work-g007.html", "vnext/research.html",
        "vnext/search.html", "llms.txt", "works.html", "live.html", "history.html", "qa.html", "research.html",
    ]
    for rel in current_pages:
        p = root / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        for phrase in forbidden:
            if not phrase:
                continue
            start = 0
            while True:
                i = t.find(phrase, start)
                if i < 0:
                    break
                ctx = t[max(0, i - 140): i + len(phrase) + 120]
                negated = any(m in ctx for m in ("暂停现行引用", "已撤回", "不确认", "不列", "禁止", "旧版", "旧 YIN", "旧YIN", "不是现行", "非现行", "不得", "已停止"))
                if not negated:
                    bad.append(f"现行入口页 {rel} 出现禁止旧声学现行表述: {phrase}")
                    break
                start = i + len(phrase)
    return bad


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    bad = validate(ROOT)
    if bad:
        print(f"[FAIL] 严格声学口径/旧页隔离不一致 {len(bad)} 项（fail closed，不以旧数字判绿）")
        for x in bad:
            print("  -", x)
        return 1
    print("[OK] 严格声学口径 v1.0（仅两项短时候选、不确认极值/稳定音）与旧声学页 quarantine 隔离、robots=noindex 全部一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
