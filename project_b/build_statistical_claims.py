#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-1：从原始统计输出构建唯一对外统计事实主记录。

原始数据：data/archive_context_compare.json（由 音域分析/对比情境分析.py 生成）
输出：data/statistical_claims.json
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "statistical_claims.json"
CLAIM_ID = "STATS-ARCHIVE-LOW-STABLE-001"


def main() -> int:
    raw = json.loads((DATA / "archive_context_compare.json").read_text(encoding="utf-8"))
    lo = next(m for m in raw["metrics"] if m.get("key") == "low_stable.midi")
    so = next(m for m in raw["sensitivity_solo_only"] if m.get("key") == "low_stable.midi")
    claim = {
        "id": CLAIM_ID,
        "title": "录音室与他人主导素材的最低稳定音分布比较",
        "status": "current",
        "current_version": "2026-11-19",
        "source": {"path": "data/archive_context_compare.json", "generated_at": raw.get("generated_at")},
        "groups": {
            "A_self": {"description": raw["A_self"].get("label"), "n": raw["A_self"].get("n")},
            "B_other": {
                "description": raw["B_other"].get("label"), "n": raw["B_other"].get("n"),
                "composition": raw["B_other"].get("cats", {}),
            },
        },
        "metric": {"name": "low_stable.midi", "label": lo.get("label"), "self": lo.get("self_median"), "other": lo.get("other_median"), "delta": lo.get("delta")},
        "statistics": {
            "p_all": so.get("p_all"),
            "p_solo": so.get("p_solo"),
            "p_metric": lo.get("p"),
            "robust": so.get("robust"),
            "display_precision": 4,
            "display": {"p_all": round(float(so["p_all"]), 4), "p_solo": round(float(so["p_solo"]), 4)},
        },
        "method": {
            "test": "Mann–Whitney U 检验（双侧）",
            "test_en": "two-sided Mann-Whitney U",
            "effect_size": "秩二列相关 r = 1 - 2U/(n1*n2)",
            "sensitivity_analysis": "剔除合唱后的 solo-only 比较",
            "generator": "音域分析/对比情境分析.py（本地研究脚本，未入库；统计值由当前 archive_context_compare.json 读取）",
            "generator_recorded": True,
            "parameters_recorded": "检验名/备择假设/效应量公式已从原始脚本核对；原始 JSON 未保存 U 统计量与自由度，未反推补造",
        },
        "limitations": [
            "仅比较当前收录素材的分布特征",
            "两组素材来源与录制条件不同（录音室 vs 现场/电视等）",
            "已剔除合唱进行 only-solo 敏感性比较",
            "不用于演唱能力排名",
            "不用于推断单曲层面的因果关系",
            "不显著不等于证明两组完全相同",
            "未进行等效性检验，不能表述为通过等效性检验",
        ],
        "updated_at": date.today().isoformat(),
    }
    payload = {"schema_version": "1.0", "generated_at": date.today().isoformat(), "claims": [claim]}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[stats-claims] {CLAIM_ID}: p_all={so.get('p_all'):.6f}, p_solo={so.get('p_solo'):.6f} -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
