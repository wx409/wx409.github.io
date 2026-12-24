#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-1：统计事实主记录、历史版本、勘误状态与现行页面残留审计。

2026-12-24 架构语义修正：
  - 旧版最低稳定音分布比较的 p 值只作**历史统计档案**，不是现行声学能力依据；
  - 新版根首页/新版首页研究室/llms.txt **不展示 p 值**，只放可达的历史统计档案链接与非现行边界；
  - why.html 是历史统计说明页，须精确显示当前主记录 p_all/p_solo，并明确历史、非现行能力、未作等效性检验；
  - 历史统计的原始主记录、版本历史、勘误、旧值残留、样本与 Mann–Whitney 方法一致性仍严格审计，不放松。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boundary_language import unqualified_capability_hits as _boundary_unqualified_hits  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
CLAIM = "STATS-ARCHIVE-LOW-STABLE-001"
OLD_TOKENS = ["0.1975", "0.1973", "0.1834", "0.2131", "0.9906", "0.9641", "0.2675", "0.2495"]
OLD_RE = re.compile(r"(?:p\s*=\s*|p_all\s*=\s*|p_solo\s*=\s*)0\.197(?!\d)")
# 不展示历史 p 值的新版入口/现行摘要；why.html 是允许展示的历史说明页；research.html 若保留历史表须带边界。
NO_P_DISPLAY_FILES = ["index.html", "llms.txt", "vnext/index.html", "vnext/research.html"]
HISTORY_PAGE = "why.html"
HISTORY_ANCHOR = "historical-statistics"
HISTORY_JSONS = [
    "data/statistical_claims.json",
    "data/statistical_value_history.json",
    "data/statistical_errata.json",
    "data/archive_context_compare.json",
]
HOMEPAGE_POINTERS = ["index.html", "vnext/index.html"]
EXCLUDE_PREFIX = ("analysis/", ".git/", "temp/", "node_modules/", "docs/", "data/research/")
EXCLUDE_FILES = {
    "data/statistical_value_history.json", "data/statistical_errata.json", "data/acoustic_index_cross.json",
    "dashboard/story.html", "data/ai_adversarial_audit.json", "assets/china.json", "assets/china_bound.json",
    "project_b/audit_statistical_claims.py", "project_b/audit_caliber.py", "AGENTS.md",
}


def parse_local_href(href: str, page_rel: str):
    """把公开页上的站内链接解析为 (仓库相对路径, fragment)；外链/纯锚返回 None。"""
    href = (href or "").strip()
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return None
    sp = urlsplit(href)
    if sp.scheme in ("http", "https"):
        if sp.netloc not in ("wx409.github.io", "www.wx409.github.io"):
            return None
        path = sp.path.lstrip("/")
    elif sp.scheme:
        return None
    else:
        if not sp.path:
            path = page_rel
        elif sp.path.startswith("/"):
            path = sp.path.lstrip("/")
        else:
            base = (ROOT / page_rel).parent
            path = str((base / sp.path).resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    return (path.rstrip("/") or "index.html", sp.fragment)


def anchors_in(text: str):
    return re.findall(r'<a\b[^>]*\bhref=["\']([^"\']+)["\']', text, re.I)


def element_with_id(text: str, eid: str) -> str:
    m = re.search(r'<(\w+)[^>]*\bid=["\']' + re.escape(eid) + r'["\'][^>]*>', text, re.I)
    if not m:
        return ""
    # 返回该起始标签到最近闭合的段落/容器片段（足够检查链接与边界）
    tail = text[m.start():]
    end = tail.find("</p>")
    return tail[: end + 4] if end >= 0 else tail[:1200]


def has_anchor_id(text: str, aid: str) -> bool:
    return bool(re.search(r'\bid=["\']' + re.escape(aid) + r'["\']', text, re.I))


def unqualified_capability_hits(text: str, forbidden: list[str]) -> list[str]:
    return _boundary_unqualified_hits(text, forbidden)


def history_section(text: str) -> str:
    """取 id=historical-statistics 标题起到下一个标题前的历史统计区块（不靠全页碰巧出现）。"""
    m = re.search(r'<h[1-6]\b[^>]*\bid=["\']' + re.escape(HISTORY_ANCHOR) + r'["\'][^>]*>', text, re.I)
    if not m:
        return ""
    tail = text[m.end():]
    nxt = re.search(r'<h[1-6]\b', tail, re.I)
    return text[m.start(): m.end() + (nxt.start() if nxt else len(tail))]


def labelled_p_problems(page: str, text: str, pa: str, ps: str, *, require_labels: bool = False) -> list[str]:
    """标签感知核对 p_all/p_solo：交换标签值、改错、额外冲突声明都要失败。"""
    out: list[str] = []
    for label, expected in (("p_all", pa), ("p_solo", ps)):
        vals = re.findall(label + r"\s*[=＝]\s*([0-9]+\.[0-9]+)", text)
        if require_labels and expected not in vals:
            out.append(f"{page} 未精确显示 {label}={expected}")
        for v in vals:
            if v != expected:
                out.append(f"{page} {label} 与主记录失配：{v}（应为 {expected}）")
    # 未带标签的 p= 数值仅允许是主记录这两个值之一；不允许第三个/冲突值
    for v in re.findall(r"(?<![A-Za-z_])p\s*[=＝]\s*([0-9]+\.[0-9]+)", text):
        if v not in (pa, ps):
            out.append(f"{page} 出现与主记录冲突的 p 值：{v}")
    return out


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
        lim = " ".join(str(x) for x in claim.get("limitations", []))
        if "不显著不等于" not in lim or "未进行等效性检验" not in lim:
            problems.append("当前主记录的局限声明缺少不显著边界或未作等效性检验")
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

    if not claim:
        for x in problems:
            print("[FAIL]", x)
        print(f"结论：{len(problems)} 项问题")
        return 1
    pa, ps = f"{claim['statistics']['p_all']:.4f}", f"{claim['statistics']['p_solo']:.4f}"
    acoustic = json.loads((D / "acoustic_usable_v1.json").read_text(encoding="utf-8"))
    forbidden = acoustic.get("forbidden_phrases") or []

    # 1) 历史说明页 why.html：精确历史数字 + 明确历史/非现行/未作等效性检验 + 可达档案指针
    why_path = ROOT / HISTORY_PAGE
    why_txt = ""
    if not why_path.exists():
        problems.append(f"历史统计说明页不存在：{HISTORY_PAGE}")
    else:
        why_txt = why_path.read_text(encoding="utf-8", errors="ignore")
        if "WHY-STRICT-HISTORY" not in why_txt:
            problems.append(f"{HISTORY_PAGE} 缺少历史统计/现行声学分离标记 WHY-STRICT-HISTORY")
        if not has_anchor_id(why_txt, HISTORY_ANCHOR):
            problems.append(f"{HISTORY_PAGE} 缺少历史统计锚点 id={HISTORY_ANCHOR}")
        sec = history_section(why_txt)
        if not sec:
            problems.append(f"{HISTORY_PAGE} 历史统计区块不可定位（需 id={HISTORY_ANCHOR} 标题）")
        else:
            pair_ok = any(
                a == pa and b == ps
                for a, b in re.findall(r"p_all\s*[=＝]\s*([0-9]+\.[0-9]+)[^<\n]{0,40}?p_solo\s*[=＝]\s*([0-9]+\.[0-9]+)", sec)
            )
            if not pair_ok:
                problems.append(f"{HISTORY_PAGE} 历史统计区块未在同一说明中成对精确显示 p_all={pa}、p_solo={ps}")
        problems.extend(labelled_p_problems(HISTORY_PAGE, why_txt, pa, ps, require_labels=True))
        required_terms = ["历史统计档案", "历史分布比较", "未进行等效性检验", "不显著不等于", "完全相同", "非现行"]
        missing_terms = [t for t in required_terms if t not in why_txt]
        if "不是现行声学能力依据" not in why_txt and "非现行声学能力依据" not in why_txt:
            missing_terms.append("非现行声学能力依据")
        if missing_terms:
            problems.append(f"{HISTORY_PAGE} 历史统计边界不完整：缺 {missing_terms}")
        why_hrefs = anchors_in(why_txt)
        for target in HISTORY_JSONS:
            ok = any((parse_local_href(h, HISTORY_PAGE) or ("", ""))[0] == target for h in why_hrefs) and (ROOT / target).is_file()
            if not ok:
                problems.append(f"{HISTORY_PAGE} 未链接到真实历史档案：{target}")
        cap_hits = unqualified_capability_hits(why_txt, forbidden)
        if cap_hits:
            problems.append(f"{HISTORY_PAGE} 出现未限定声学能力表述：{cap_hits[:4]}")

    # 2) 新版首页/首页研究室只放可达指针与非现行边界，不显示 p 值；llms 不显示 p 值
    for rel in NO_P_DISPLAY_FILES:
        p = ROOT / rel
        if p.exists():
            t = p.read_text(encoding="utf-8", errors="ignore")
            if pa in t or ps in t or re.search(r"p_(?:all|solo)\s*[=＝]", t):
                problems.append(f"{rel} 不应展示历史统计 p 值（只保留历史档案链接与非现行边界）")
    for rel in HOMEPAGE_POINTERS:
        p = ROOT / rel
        if not p.exists():
            problems.append(f"新版首页文件不存在：{rel}")
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        box = element_with_id(t, "historical-statistics-entry")
        if not box:
            problems.append(f"{rel} 缺少新版首页研究区历史统计档案入口 id=historical-statistics-entry")
            continue
        refs = anchors_in(box)
        for h in refs:
            parsed = parse_local_href(h, rel)
            if parsed is None:
                problems.append(f"{rel} 历史统计入口含非站内链接：{h}")
                continue
            target, frag = parsed
            tp = ROOT / target
            if not tp.is_file():
                problems.append(f"{rel} 历史统计指针指向不存在的文件：{h} -> {target}")
            elif frag and tp.suffix.lower() == ".html" and not has_anchor_id(tp.read_text(encoding="utf-8", errors="ignore"), frag):
                problems.append(f"{rel} 历史统计指针锚点不存在：{h}")
        linked = {(parse_local_href(h, rel) or ("", ""))[0] for h in refs}
        for target in HISTORY_JSONS[:3]:
            if target not in linked:
                problems.append(f"{rel} 研究区缺少可达历史统计档案链接：{target}")
        why_linked = any((parse_local_href(h, rel) or ("", ""))[0] == HISTORY_PAGE and (parse_local_href(h, rel) or ("", ""))[1] == HISTORY_ANCHOR for h in refs)
        if not why_linked:
            problems.append(f"{rel} 研究区缺少历史统计说明页锚点链接：{HISTORY_PAGE}#{HISTORY_ANCHOR}")
        for term in ["历史统计档案", "非现行", "等效性检验"]:
            if term not in box:
                problems.append(f"{rel} 研究区历史统计入口缺少边界措辞：{term}")
        cap_hits = unqualified_capability_hits(t, forbidden)
        if cap_hits:
            problems.append(f"{rel} 出现未限定声学能力表述：{cap_hits[:4]}")

    llms_path = ROOT / "llms.txt"
    if llms_path.exists():
        lt = llms_path.read_text(encoding="utf-8", errors="ignore")
        lines = [ln for ln in lt.splitlines() if "历史统计" in ln]
        if not lines:
            problems.append("llms.txt 缺少历史统计档案入口说明")
        else:
            ctx = "\n".join(lines)
            for term in ["历史存档", "非现行声学能力依据", "等效性检验", "不显著不等于"]:
                if term not in ctx:
                    problems.append(f"llms.txt 历史统计指针缺少边界措辞：{term}")
            refs = re.findall(r"https://wx409\.github\.io/[^\s)）>]+", ctx)
            # markdown links and bare URLs
            refs += re.findall(r'\]\((https://wx409\.github\.io/[^)]+)\)', ctx)
            seen = set()
            for h in refs:
                if h in seen:
                    continue
                seen.add(h)
                parsed = parse_local_href(h, "llms.txt")
                if not parsed:
                    continue
                target, frag = parsed
                if not target or not (ROOT / target).is_file():
                    problems.append(f"llms.txt 历史统计指针指向不存在的文件：{h}")
                elif frag and target.endswith(".html") and not has_anchor_id((ROOT / target).read_text(encoding="utf-8", errors="ignore"), frag):
                    problems.append(f"llms.txt 历史统计指针锚点不存在：{h}")
            linked = {(parse_local_href(h, "llms.txt") or ("", ""))[0] for h in seen if parse_local_href(h, "llms.txt")}
            for target in ["data/statistical_claims.json", "data/statistical_value_history.json", "data/statistical_errata.json"]:
                if target not in linked:
                    problems.append(f"llms.txt 缺少可达历史统计档案链接：{target}")
            if not any((parse_local_href(h, "llms.txt") or ("", ""))[0] == HISTORY_PAGE and (parse_local_href(h, "llms.txt") or ("", ""))[1] == HISTORY_ANCHOR for h in seen):
                problems.append(f"llms.txt 缺少历史统计说明页锚点链接：{HISTORY_PAGE}#{HISTORY_ANCHOR}")
        cap_hits = unqualified_capability_hits(lt, forbidden)
        if cap_hits:
            problems.append(f"llms.txt 出现未限定声学能力表述：{cap_hits[:4]}")

    # 3) 旧研究页若仍展示历史 p 值：必须精确且带历史/非现行边界；可选不展示
    rp = ROOT / "research.html"
    if rp.exists():
        rt = rp.read_text(encoding="utf-8", errors="ignore")
        vals = re.findall(r"p(?:_all|_solo)?\s*[=＝]\s*([0-9]+\.[0-9]+)", rt)
        if vals:
            problems.extend(labelled_p_problems("research.html", rt, pa, ps, require_labels=False))
            for term in ["历史统计", "非现行", "等效性检验"]:
                if term not in rt:
                    problems.append(f"research.html 展示历史 p 值但缺少边界措辞：{term}")
            if not any((parse_local_href(h, "research.html") or ("", ""))[0] == HISTORY_PAGE for h in anchors_in(rt)):
                problems.append("research.html 展示历史 p 值但未链接历史统计说明页 why.html")

    if problems:
        for x in problems:
            print("[FAIL]", x)
        print(f"结论：{len(problems)} 项问题")
        return 1
    print(f"[OK] {CLAIM}: 主记录/历史 {len(hs)} 版本/勘误 {len(recs)} 条与原始数据一致；无旧 p 值残留；why.html 精确标注历史/非现行边界；首页/LLMS 仅可达指针且不展示 p 值")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
