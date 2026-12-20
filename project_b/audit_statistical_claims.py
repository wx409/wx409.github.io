#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-1：统计事实主记录、历史版本、勘误状态与当前页面残留审计。"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
CLAIM = "STATS-ARCHIVE-LOW-STABLE-001"
OLD_TOKENS = ["0.1975", "0.1973", "0.1834", "0.2131", "0.9906", "0.9641", "0.2675", "0.2495"]
OLD_RE = re.compile(r"(?:p\s*=\s*|p_all\s*=\s*|p_solo\s*=\s*)0\.197(?!\d)")
KEY_CURRENT_FILES = ["index.html", "research.html", "why.html", "stage.html", "vocal.html", "voice.html", "ammo.html", "llms.txt", "data/share/cards/card_pair_54.json"]
EXCLUDE_PREFIX = ("analysis/", ".git/", "temp/", "node_modules/", "docs/", "data/research/")
EXCLUDE_FILES = {"data/statistical_value_history.json", "data/statistical_errata.json", "data/acoustic_index_cross.json", "dashboard/story.html", "data/ai_adversarial_audit.json", "assets/china.json", "assets/china_bound.json", "project_b/audit_statistical_claims.py", "project_b/audit_caliber.py", "AGENTS.md"}


def main() -> int:
    problems: list[str] = []
    claims_payload = json.loads((D / "statistical_claims.json").read_text(encoding="utf-8"))
    claim = next((c for c in claims_payload.get("claims", []) if c.get("id") == CLAIM), None)
    raw = json.loads((D / "archive_context_compare.json").read_text(encoding="utf-8"))
    lo = next(m for m in raw["metrics"] if m.get("key") == "low_stable.midi")
    so = next(m for m in raw["sensitivity_solo_only"] if m.get("key") == "low_stable.midi")
    if not claim:
        problems.append("缺少统计主记录 claim")
    else:
        if claim["statistics"]["p_all"] != so["p_all"] or claim["statistics"]["p_solo"] != so["p_solo"]:
            problems.append("当前主记录 p_all/p_solo 与原始 archive_context_compare.json 不一致")
        if claim["groups"]["A_self"]["n"] != raw["A_self"]["n"] or claim["groups"]["B_other"]["n"] != raw["B_other"]["n"]:
            problems.append("当前主记录样本量与原始数据不一致")
        if claim["metric"]["self"] != lo["self_median"] or claim["metric"]["other"] != lo["other_median"]:
            problems.append("当前主记录 metric 与原始数据不一致")
        if claim["source"]["generated_at"] != raw.get("generated_at"):
            problems.append("当前主记录 generated_at 与原始数据不一致")
        if claim.get("status") != "current":
            problems.append("当前主记录 status 必须为 current")
        if "Mann–Whitney" not in str(claim.get("method", {}).get("test", "")):
            problems.append("当前主记录缺少已核对的 Mann–Whitney U 双侧检验方法")
    # calibers consistency
    cal = {c["id"]: c for c in json.loads((D / "calibers.json").read_text(encoding="utf-8")).get("calibers", [])}
    if not claim or float(cal.get("pairing_p_full", {}).get("value", -1)) != round(float(claim["statistics"]["p_all"]), 4):
        problems.append("calibers pairing_p_full 与主记录不一致")
    if not claim or float(cal.get("pairing_p_solo_only", {}).get("value", -1)) != round(float(claim["statistics"]["p_solo"]), 4):
        problems.append("calibers pairing_p_solo_only 与主记录不一致")
    # history
    hist = json.loads((D / "statistical_value_history.json").read_text(encoding="utf-8"))
    hs = hist.get("history") or []
    cur = [h for h in hs if h.get("status") == "current"]
    if len(cur) != 1:
        problems.append("历史版本记录中 current 条目数应为 1")
    elif claim and (cur[0]["values"]["p_all"] != claim["statistics"]["p_all"] or cur[0]["values"]["p_solo"] != claim["statistics"]["p_solo"]):
        problems.append("历史记录的 current 值与主记录不一致")
    verified_commits = {"c895dc6e3", "f28db675b", "040f6cc19", "3a8b49af2"}
    found_commits = {h.get("commit") for h in hs if h.get("status") == "historical_verified"}
    if not verified_commits <= found_commits:
        problems.append(f"历史版本缺少 commit: {sorted(verified_commits - found_commits)}")
    # best-effort verify historical commits via git when available
    for h in hs:
        if h.get("status") == "historical_verified" and h.get("commit"):
            try:
                out = subprocess.check_output(["git", "show", f"{h['commit']}:data/archive_context_compare.json"], cwd=str(ROOT), stderr=subprocess.DEVNULL)
                d = json.loads(out.decode("utf-8", "replace"))
                s = next(x for x in d["sensitivity_solo_only"] if x.get("key") == "low_stable.midi")
                if s["p_all"] != h["values"]["p_all"] or s["p_solo"] != h["values"]["p_solo"]:
                    problems.append(f"历史版本 {h.get('version_id')} 与 git commit 值不一致")
                if d["A_self"]["n"] != h["sample_size"]["self"]:
                    problems.append(f"历史版本 {h.get('version_id')} 样本量与 git commit 不一致")
            except Exception:
                pass  # shallow copy/no git: static history still audited above
    # errata
    err = json.loads((D / "statistical_errata.json").read_text(encoding="utf-8"))
    recs = err.get("records") or []
    if len(recs) < 4:
        problems.append("勘误记录过少（应覆盖生成器/页面/卡片等）")
    if err.get("claim_id") != CLAIM:
        problems.append("errata claim_id 不一致")
    for r in recs:
        if r.get("claim_id") != CLAIM:
            problems.append(f"勘误记录 {r.get('errata_id')} claim_id 不一致")
        if r.get("status") not in ("resolved", "retained", "investigating"):
            problems.append(f"勘误记录 {r.get('errata_id')} status 非法")
        if r.get("classification") not in ("stale_current_claim", "verified_historical_value", "unresolved_value", "different_statistical_claim", "non_numeric_legacy_summary", "duplicate_generated_output"):
            problems.append(f"勘误记录 {r.get('errata_id')} classification 非法")
    if not any("040f6cc19" in str(r.get("detail", "")) for r in recs):
        problems.append("未登记 0.1973/0.1834 → 040f6cc19 的追踪结论")
    # scan for stale values in public/source content
    hits = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(EXCLUDE_PREFIX) or rel in EXCLUDE_FILES:
            continue
        if p.suffix.lower() not in (".html", ".py", ".json", ".md", ".txt", ".js"):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if any(tok in line for tok in OLD_TOKENS) or OLD_RE.search(line):
                hits.append(f"{rel}:{i}")
    if hits:
        problems.append("公开/生成器仍残留已知旧统计值：" + "，".join(hits[:12]))
    # current display files must show both current values
    if claim:
        pa, ps = f"{claim['statistics']['p_all']:.4f}", f"{claim['statistics']['p_solo']:.4f}"
        for rel in KEY_CURRENT_FILES:
            p = ROOT / rel
            if not p.exists():
                problems.append(f"关键对外文件不存在：{rel}")
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            if "本页旧版声学数据已停止公开" in t:
                # 2026-12-20：旧声学详情页已隔离为 v1.0 跳转页；统计主记录仍在
                # data/statistical_claims.json 与未隔离页面中校验，不再要求旧页渲染 p 值。
                continue
            if pa not in t or ps not in t:
                problems.append(f"{rel} 未同时显示当前 p_all={pa} 与 p_solo={ps}")
    if problems:
        for x in problems:
            print("[FAIL]", x)
        print(f"结论：{len(problems)} 项问题")
        return 1
    print(f"[OK] {CLAIM}: 当前主记录/历史 {len(hs)} 版本/勘误 {len(recs)} 条一致；公开内容无旧 p 值残留；关键文件同列 p_all/p_solo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
