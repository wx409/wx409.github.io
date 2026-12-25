#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""声学边界措辞的紧邻否定作用域判定（2026-12-24 round2）。

只允许紧邻、同一子句、无 HTML 标签/句读/转折切断的明确否定修饰（如
“不列为已确认最高音”“未确认最高稳定音 F5”“并非最高稳定音 F5”）；
不把前 22/24 个字符里任意出现的 不/未/非/无 当作豁免，也绝不跨句号、逗号、
分号、换行或 HTML 标签。用于 audit_statistical_claims / audit_consistency 共用。
"""
from __future__ import annotations

import re

# 子句/句读/转折边界：任何否定都不得越过这些边界修饰后面的能力断言或旧读数短语
_BREAK_RE = re.compile(r"[。！？!?；;\n，,、：:）)】\]]|但是|然而|不过|却|可是|但")
_CUE_RE = re.compile(
    r"并非|不是|不属于|不算|不得|不可|不能|不应|不宜|不要|勿|别|禁止|严禁|否认|无法|无从|没有|未经|尚未|"
    r"不据此|不列为|不列|不确认|不宣称|不认定|不证明|不等同|不等于|不代表|不构成|不用于|不作为|不做|不提供|不支持|不意味|不表明|不说明|不主张|"
    r"不|未|非|无|没"
)
_NON_NEG_PREFIX = {
    "不": ("论", "管", "仅", "只", "止", "断", "少", "错", "同", "久", "但", "过", "妨", "如", "光", "然", "乏", "反"),
    "未": ("来", "必", "知"),
    "非": ("常", "法"),
    "无": ("论", "疑", "比", "数", "穷", "尽", "形", "限", "锡", "需", "关"),
}
_TRIM_RE = re.compile(r"[\s\*_`\"'“”‘’·—\-]+")
_FORBIDDEN_CAP_PATTERNS = [
    r"(?:已确认|已证实|证明了|已证明)[^。<>\n]{0,22}(?:最高音|最低音|最高稳定音|最低稳定音|音域能力|现场能力)",
    r"(?:F5|B1)[^。<>\n]{0,12}(?:就是|是|为)[^。<>\n]{0,12}(?:最高稳定音|最高音|最低稳定音|最低音)",
    r"(?:最高稳定音|最低稳定音)\s*(?:为|是|达|达到|已达)\s*[A-Ga-g][#♯b♭]?\d",
]


def clause_prefix(text: str, start: int) -> str:
    """取断言前、同一子句/同一文本节点内的紧邻前缀；遇 HTML 标签/未闭合标签即截断为空。"""
    pre = text[:start]
    last_gt = pre.rfind(">")
    seg = pre[last_gt + 1:] if last_gt >= 0 else pre
    # 断言前若紧邻未闭合标签（或标签属性中的“不”），不允许作为否定作用域
    if "<" in seg or ">" in seg:
        return ""
    last = 0
    for m in _BREAK_RE.finditer(seg):
        last = m.end()
    return seg[last:]


def has_adjacent_negation(text: str, start: int) -> bool:
    ctx = clause_prefix(text, start)
    if not ctx:
        return False
    for m in _CUE_RE.finditer(ctx):
        cue = m.group(0)
        after = ctx[m.end():]
        if "<" in after or ">" in after:
            continue
        nxt = after[:3]
        if cue in _NON_NEG_PREFIX and nxt.startswith(_NON_NEG_PREFIX[cue]):
            continue
        if len(_TRIM_RE.sub("", after)) <= 8:
            return True
    return False


def unqualified_capability_hits(text: str, forbidden_phrases: list[str] | None = None) -> list[str]:
    hits: list[str] = []
    for pat in _FORBIDDEN_CAP_PATTERNS:
        for m in re.finditer(pat, text):
            if not has_adjacent_negation(text, m.start()):
                hits.append(m.group(0)[:80])
    for phrase in (forbidden_phrases or []):
        if not phrase:
            continue
        for m in re.finditer(re.escape(phrase), text):
            if not has_adjacent_negation(text, m.start()):
                hits.append(phrase)
    return sorted(set(hits))
