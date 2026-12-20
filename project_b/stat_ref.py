#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计事实统一读取入口（P4-1）。

所有页面/生成器/QA 引用同一组当前 p 值时从这里读取，禁止在模板里硬编码旧值。
原始数据源：data/archive_context_compare.json → data/statistical_claims.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAIMS = ROOT / "data" / "statistical_claims.json"
CLAIM_ID = "STATS-ARCHIVE-LOW-STABLE-001"


def load_claim() -> dict:
    d = json.loads(CLAIMS.read_text(encoding="utf-8"))
    for c in d.get("claims", []):
        if c.get("id") == CLAIM_ID:
            return c
    raise RuntimeError(f"统计主记录缺少 {CLAIM_ID}：{CLAIMS}")


def p_all(nd: int = 4) -> str:
    return f"{load_claim()['statistics']['p_all']:.{nd}f}"


def p_solo(nd: int = 4) -> str:
    return f"{load_claim()['statistics']['p_solo']:.{nd}f}"


def pair_text(nd: int = 4, sep: str = " / ") -> str:
    return f"{p_all(nd)}{sep}{p_solo(nd)}"


def short_pair() -> str:
    return f"p_all={p_all()}，p_solo={p_solo()}"


def boundary() -> str:
    return "不显著≠证明完全相同，且不等同于通过等效性检验"


def full_sentence() -> str:
    c = load_claim()
    return (
        f"当前收录素材：王晰主导录音室专辑 n={c['groups']['A_self']['n']}，他人主导素材 n={c['groups']['B_other']['n']}；"
        f"low_stable.midi 中位数 {c['metric']['self']} vs {c['metric']['other']}，"
        f"Mann–Whitney U 双侧检验全样本 p={p_all()}，剔除合唱的仅独唱敏感性 p={p_solo()}；"
        "仅描述当前收录素材的分布特征，两组素材条件不同，不做能力排名或单曲因果；"
        "不显著不等于证明完全相同，也不等同于通过等效性检验。"
    )
