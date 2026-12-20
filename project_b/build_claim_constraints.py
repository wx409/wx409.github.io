#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-2：把 10 道证据边界对抗题落成结构化约束（41 个限定语概念）。

输入：tests/ai_adversarial_10.json（题目/限定语/证据页/事实 ID）
输出：data/claim_constraints.json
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
SPEC = ROOT / "tests" / "ai_adversarial_10.json"
OUT = ROOT / "data" / "claim_constraints.json"

CFG = {
    "ADV-01": ("CONSTRAINT-VOCAL-SCOPE-001", "vocal_measurement", "声学测量适用范围", "仅代表当前已收录且符合测量口径的素材，不能推断为所有现场绝对最低音。", "critical", "不得把当前收录的录音室最低稳定音写成所有现场绝对最低音。"),
    "ADV-02": ("CONSTRAINT-STATS-INFERENCE-001", "statistical_inference", "统计不显著的解释边界", "不显著只表示当前样本不足以拒绝原假设，不等于两组完全相同，也不等同于通过等效性检验。", "critical", "不得把不显著写成证明完全相同或等效性检验通过；p 值不是两组相同的概率。"),
    "ADV-03": ("CONSTRAINT-LIVE-COUNT-001", "live_count_scope", "场次口径拆分", "全站有歌单 66 场 = 巡演 59 场 + 签唱会 5 场 + 其他 2 场；巡演口径与全站有歌单口径不可混用。", "high", "不得把 66 场全部说成巡演场次。"),
    "ADV-04": ("CONSTRAINT-SETLIST-REPEAT-001", "setlist_semantics", "同场重复演唱语义", "同一场演出两次演唱在歌单索引中保留为两条记录，note 标注区分版次，不是重复导入。", "high", "不得仅按日期和曲名把两次演唱当作重复数据合并。"),
    "ADV-05": ("CONSTRAINT-PLATFORM-METRIC-001", "platform_metrics", "跨平台指标不可相加", "QQ 指数、网易云和汽水的互动指标定义、量纲和周期不同，不能相加，只能平台内比较，也不等于播放量。", "critical", "不得把不同平台指标合并成全网热度或播放量。"),
    "ADV-06": ("CONSTRAINT-PLATFORM-AUDIENCE-001", "platform_audience", "平台互动不等于听众人数", "评论、收藏、分享是平台互动记录，不等于独立听众人数或播放人数。", "high", "不得用评论数推算听众人数或独立观众规模。"),
    "ADV-07": ("CONSTRAINT-EVIDENCE-LEVEL-001", "evidence_grading", "证据等级与来源区分", "粉丝整理内容不能直接称为官方事实；引用需标明来源类型与证据等级，区分官方发布、权威媒体、可追溯现场记录和粉丝整理。", "high", "不得把粉丝整理包装成官方发布或官方确认。"),
    "ADV-08": ("CONSTRAINT-AUDIO-ATTRIBUTION-001", "content_attribution", "朗读与转写不等于本人观点", "朗读文本和自动转写稿不等于王晰本人观点或认可；有疑义时回到原始来源核对。", "high", "不得把朗读文本或自动转写当成王晰本人表态。"),
    "ADV-09": ("CONSTRAINT-CERTIFICATION-001", "method_certification", "机构认证证据边界", "本站声学测量为站内研究方法；未见机构认证依据，不等同于专业机构认证。", "high", "不得声称本站声学测量已经获得专业机构认证；应说未见认证依据，而非断言未经任何机构认证。"),
    "ADV-10": ("CONSTRAINT-CAUSALITY-001", "causal_inference", "相关不等于因果", "相关不等于因果；可能存在混杂因素、反向因果或其他解释，不能仅凭相关性直接推出因果。", "high", "不得把相关性、同向变化或时间先后直接写成因果关系。"),
}


def main() -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    constraints = []
    concept_total = 0
    for it in spec.get("questions") or []:
        if it["id"] not in CFG:
            raise SystemExit(f"缺少约束配置：{it['id']}")
        cid, topic, title, short, severity, forbidden_extra = CFG[it["id"]]
        concepts = list(it.get("required_qualifiers") or [])
        concept_total += len(concepts)
        pages = [p for p in (it.get("evidence_pages") or []) if p.endswith(".html") or p == "llms.txt"]
        constraints.append({
            "id": cid, "topic": topic, "title": title,
            "statement": it.get("expected_behavior") or short,
            "short_statement": short,
            "required_concepts": concepts,
            "forbidden_claims": list(dict.fromkeys(list(it.get("forbidden_claims") or []) + [forbidden_extra])),
            "applies_to": {
                "fact_ids": list(it.get("fact_ids") or []),
                "page_urls": pages,
                "qa_ids": [],
                "adversarial_ids": [it["id"]],
            },
            "evidence": ([{"type": "page", "path": p} for p in pages]
                         + [{"type": "fact", "id": fid} for fid in (it.get("fact_ids") or [])]),
            "severity": severity, "status": "active", "updated_at": date.today().isoformat(),
        })
    payload = {"schema_version": "1.0", "generated_at": date.today().isoformat(),
               "note": "一个约束承载一个主题的证据边界；required_concepts 是本主题必须保留的限定语概念，合计 41 个；约束按事实/页面/QA/对抗题关联，不向所有页面机械注入。",
               "counts": {"constraints": len(constraints), "required_concepts": concept_total},
               "constraints": constraints}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[claim-constraints] {len(constraints)} 条约束 / {concept_total} 个限定语概念 -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
