#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_consistency.py —— 汇总 vs 明细 一致性审计（防"未复核值被当结论"）。

为什么需要（第一性原理）：
  本项目有多个"汇总数字"分布在 4-5 个页面（stage / voice / vocal / llms.txt）。
  它们的口径是**最低音只取已复核读数**（未复核不作能力依据）——这是对的；
  但页面很容易**隐去"未复核里还有更低值"**，于是出现"汇总写 E2、明细里却有 B1"的
  前后矛盾（2026-09-16 实际发生过）。
  逐个页面人工核不可持续 → 由一个审计脚本从**单一数据源**（data/*.json）派生后核对。

判据（对每个汇总位点）：
  1. 若"全部读数的最低"比"已复核的最低"更低 → 该位点**必须披露**该更低值（页面有标记）
  2. 若数据源已标记 lowest_pending_under=True → 页面须出现披露文案
  3. llms.txt 不得把 未复核/待复核 读数写成结论句

退出码：0 通过；1 发现问题（部署链会把关）。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boundary_language import unqualified_capability_hits as _boundary_unqualified_hits  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
GOOD = ("谐波列复核通过", "双引擎一致", "人耳确认", "已取证", "✅", "🟡")
DISCLOSE = ("未复核中另有更低", "未过者最低")          # 页面披露文案
V1_REDIRECT_MARKERS = ("本页旧版声学数据已停止公开", "声学数据已迁移至", "两项短时音高候选事件")
V1_REDIRECT_OLD_TOKENS = ("最低稳定音 B1", "最高稳定音 F5", "61.5Hz（B1）", "706.0Hz", "2.23 个八度", "3.41 个八度", "5.12Hz")


def is_strict_v1_redirect(text: str) -> bool:
    """旧声学详情页已降级为严格跳转页：必须同时有停止公开声明、meta refresh、canonical、acoustic-v1 链接与 v1.0 边界，且不含旧读数主张。"""
    if not text:
        return False
    needed = [
        "本页旧版声学数据已停止公开",
        'http-equiv="refresh"',
        "url=/acoustic-v1.html",
        'rel="canonical" href="https://wx409.github.io/acoustic-v1.html"',
        'href="/acoustic-v1.html"',
        "v1.0 仅记录两项短时音高候选事件及完整证据边界",
        "不构成完整音域测定",
    ]
    return all(x in text for x in needed) and not any(x in text for x in V1_REDIRECT_OLD_TOKENS)


def unqualified_acoustic_hits(text: str, forbidden_phrases: list[str] | None = None) -> list[str]:
    """抓正向声学能力断言；只认紧邻同子句否定，不跨句读/HTML 豁免。"""
    return _boundary_unqualified_hits(text, forbidden_phrases)


def jl(name):
    p = DATA / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def page(name):
    p = ROOT / name
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def is_good(v) -> bool:
    return bool(v) and any(g in str(v) for g in GOOD)


def main() -> int:
    problems = []

    def note(pos, ok, detail=""):
        # 只在失败时打印 detail（成功时打 detail 会让人误以为有问题）
        print(f"  [{'OK  ' if ok else 'FAIL'}] {pos}" + (f" — {detail}" if (detail and not ok) else ""))
        if not ok:
            problems.append(f"{pos}：{detail}")

    print("-" * 74)
    print("汇总 vs 明细 一致性审计（源 data/*.json → 页面）")

    # ── 1) 现场层巡次汇总 ──
    t = jl("archive_stage_tour.json") or {}
    rows = t.get("rows") or []
    tpage = page("stage.html")
    for x in t.get("by_tour") or []:
        tour = x.get("tour")
        g = [r for r in rows if r.get("tour") == tour and r.get("low_hz")]
        lo_all = min(g, key=lambda r: r["low_hz"], default=None)
        lo_ok = min([r for r in g if is_good(r.get("a3_final_note"))],
                    key=lambda r: r["low_hz"], default=None)
        if not (lo_all and lo_ok):
            continue
        lower_exists = lo_all["low_hz"] < lo_ok["low_hz"] - 0.5
        flagged = bool(x.get("lowest_pending_under"))
        note(f"巡次汇总 {tour}：已复核 {lo_ok.get('low_note')}"
             + (f" / 未复核最低 {lo_all.get('low_note')}" if lower_exists else ""),
             (not lower_exists) or flagged,
             "" if (not lower_exists) or flagged else "数据源未标记 lowest_pending_under")
    # 页面须含披露文案（若任一巡次需要）
    need = any(x.get("lowest_pending_under") for x in (t.get("by_tour") or []))
    if need:
        if is_strict_v1_redirect(tpage):
            note("stage.html 旧披露（严格跳转隔离，不再要求旧声学披露）", True)
        else:
            note("stage.html 含披露文案", any(k in tpage for k in DISCLOSE),
                 "数据源有未复核更低值，但页面既未严格跳转也未披露文案")

    # ── 2) 对照层 / 录音室层 / 音域脉络 ──
    for name, src, pagefile in (("对照层摘要", "archive_stage.json", "stage.html"),
                                ("录音室汇总", "archive_vocal_albums.json", "voice.html")):
        d = jl(src) or {}
        s = d.get("summary") or {}
        if not s.get("lowest"):
            continue
        lo = s["lowest"]
        items = [x for x in (d.get("items") or d.get("songs") or []) if x.get("lowest_hz")]
        lower = [x for x in items if x["lowest_hz"] < (lo.get("hz") or 1e9) - 0.5]
        note(f"{name}（{src}）", not lower,
             (f"存在更低的未复核读数 {min(lower, key=lambda x: x['lowest_hz'])['lowest_note']}"
              if lower else ""))

    lin = jl("vocal_lineage.json") or {}
    items = lin.get("items") or []
    note("音域脉络逐条带状态", all(i.get("status") for i in items) if items else True,
         "有条目缺 status 字段")

    # ── 3) llms.txt 不得把未复核写成结论；新版严格 LLMS 只允许 v1.0 两项短候选 ──
    lp = ROOT / "llms.txt"
    if lp.exists():
        txt = lp.read_text(encoding="utf-8", errors="replace")
        strict = "LLMS-STRICT: v1.0" in txt
        if strict:
            policy_path = DATA / "acoustic_usable_v1.json"
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
            allowed = policy.get("allowed_claims") or []
            required = ["61.5–61.9Hz", "0.31–0.34 秒", "低音触达候选", "不列稳定音", "703Hz", "0.29 秒", "待复核", "不列为已确认最高音或最高稳定音", "data/acoustic_usable_v1.json", "acoustic-v1.html"]
            missing = [x for x in required if x not in txt]
            cand_lines = [ln for ln in txt.splitlines() if re.match(r"^\s*[1-9]\.\s+\*\*《", ln)]
            only_two = len(allowed) == 2 and len(cand_lines) == 2 and all(any(c.get("song", "") in ln for c in allowed) for ln in cand_lines)
            note("llms.txt 严格 v1.0：仅两项短候选且限定完整", not missing and only_two,
                 f"missing={missing} candidates={len(cand_lines)}")
            bad_unqualified = unqualified_acoustic_hits(txt, policy.get("forbidden_phrases") or [])
            note("llms.txt 未把旧读数/未限定声学能力写成结论", not bad_unqualified,
                 f"unqualified={bad_unqualified[:3]}")
            bad = []
            for ln in txt.splitlines():
                if re.search(r"未复核|待复核", ln) and re.search(r"最低音|最高音|能力|结论|跨度中位", ln):
                    if not re.search(r"不列为|不列|不宣称|不确认|不作为|不用于|不证明|不得|不要|勿|避免|不应|不是|并非|非现行|仅作|仅列为|仅列|候选|暂停|已撤回|已停止|不据此|不认定|未复核的.*(?:不|勿|禁止)", ln):
                        bad.append(ln.strip())
            note("llms.txt 未把未复核读数写成正结论（限定语/候选语境已区分）", not bad,
                 ("；".join(b[:80] for b in bad[:2]) if bad else ""))
        else:
            bad = re.findall(r"[^\n]*(?:未复核|待复核)[^\n]*", txt)
            # 允许出现在"待补/说明"句里，但不允许与"最低音/最高音/能力"同句
            bad = [b for b in bad if re.search(r"最低音|最高音|能力|结论|跨度中位", b)]
            note("llms.txt 未把未复核当结论", not bad,
                 ("；".join(b.strip()[:60] for b in bad[:2]) if bad else ""))

    print("-" * 74)
    if problems:
        print(f"结论：发现 {len(problems)} 处一致性风险 —— 必须修。")
        for p in problems:
            print("   -", p)
        return 1
    print("结论：汇总与明细一致（未复核读数均已披露、未被当结论）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
