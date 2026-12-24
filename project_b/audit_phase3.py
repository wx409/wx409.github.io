# -*- coding: utf-8 -*-
"""第三阶段 3A 残留自动审计：禁止旧声学现行表述、旧三条听赏线索回流；核对现行10条L1 / 0独立复听。"""
from pathlib import Path
import argparse
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
FILES = ["index.html", "works.html", "why.html", "llms.txt", "listen-gesong.html"]
BANNED = {
    "低音主区待重算": "why旧推论", "整体低于男低音参考音 E2": "why旧推论",
    "单曲跨度中位待重算": "why占位", "最大跨度待重算": "why占位",
    "音符内稳定性中位 | 7 音分": "llms旧聚合", "现场复现": "旧分类",
    "二之二、正式单曲": "works旧表", "83 首已测": "works旧表",
    "待重算Hz": "残缺占位", "61.5Hz（B1）": "works旧逐曲表",
    "最高稳定音为 F5": "旧极值现行表述",
}
STALE_THREE = ("三条编辑听赏线索", "已发布 3 条听赏线索", "已发布 3 条编辑线索", "（3 条线索）", "3 条线索")


def _read(root: Path, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""


def validate(root: Path = ROOT) -> list[str]:
    root = Path(root)
    bad: list[str] = []
    texts = {f: _read(root, f) for f in FILES}
    for f, t in texts.items():
        for k, why in BANNED.items():
            if k in t:
                bad.append(f"{f}: {why} -> {k}")
    if "待重算" in texts["llms.txt"]:
        bad.append("llms.txt: 仍有待重算占位")
    w = texts["why.html"]
    if "全站 66 场 = 六轮巡演 59 场 + 唱会 5 场</b>" in w or "全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场</b>" in w or "全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场，" in w or "全站 66 场 = 巡演 59 + 签唱会 5。" in w:
        bad.append("why.html: 66场口径缺其他2场")
    g = texts["listen-gesong.html"]
    if "7XLm" not in g:
        bad.append("listen-gesong.html: 缺少正确央视链接7XLm")
    if "非独立复听结论" not in g:
        bad.append("listen-gesong.html: 缺非独立复听声明")

    # 现行听赏口径：10 条已发布编辑线索，全部 L1；本站独立复听 0。
    pub = json.loads(_read(root, "data/listen_public.json") or "{}")
    stats = pub.get("stats") or {}
    items = pub.get("items") or []
    n = stats.get("published_editorial_guides")
    ind = stats.get("independent_reviews")
    if n != 10 or len(items) != 10 or [x.get("id") for x in items] != [f"G{i:03d}" for i in range(1, 11)]:
        bad.append(f"listen_public.json: 现行应为10条编辑线索(G001-G010)，实际 n={n} items={len(items)}")
    if ind != 0:
        bad.append(f"listen_public.json: 独立复听必须为0，实际 {ind}")
    if any(x.get("level") != "L1" for x in items):
        bad.append("listen_public.json: 全部听赏线索必须为 L1 编辑线索")
    if "playback_verified" not in _read(root, "data/listen_public.json"):
        bad.append("listen_public.json: 缺 playBack/source 验证分离字段")

    phrase_n = f"已发布 {n} 条编辑线索"
    phrase_ind = f"独立复听 {ind} 条"
    gi, gl, gg, glh = texts["index.html"], _read(root, "listen.html"), g, _read(root, "legacy-home.html")
    if phrase_n not in gl or phrase_ind not in gl or "listen-g004.html" not in gl or "listen-g010.html" not in gl:
        bad.append("listen.html: 现行10条编辑线索/L1/0独立复听/入口不一致")
    if phrase_n not in gg or phrase_ind not in gg:
        bad.append("listen-gesong.html: 详情页统计未与现行10条编辑线索/0独立复听同步")
    if phrase_n not in glh or phrase_ind not in glh or "listen-g004.html" not in glh or "listen-g010.html" not in glh:
        bad.append("legacy-home.html: 旧版首页听赏区块仍非现行10条编辑线索/0独立复听")
    # 根 index.html 现为新版资料馆入口：不再要求旧版三条线索块；须保留听赏/作品入口与 0 独立复听边界。
    if "独立复听 0" not in gi or ("vnext/works.html" not in gi and "work-g007.html" not in gi and "vnext/index.html" not in gi):
        bad.append("index.html: 新版入口缺听赏/作品入口或独立复听 0 边界")
    for rel, t in [("index.html", gi), ("listen.html", gl), ("listen-gesong.html", gg), ("legacy-home.html", glh)]:
        for stale in STALE_THREE:
            if stale in t:
                bad.append(f"{rel}: 旧三条听赏线索文案回流 -> {stale}")

    # G003 不得预设“轻轻收住”听感；搜索页不能单独算播放已核。
    c3 = _read(root, "listen-come-to-me.html")
    if "轻轻收住" in c3:
        bad.append("listen-come-to-me.html: 仍预设轻轻收住听感")
    for f in ("listen-shi-ni.html", "listen-come-to-me.html"):
        t = _read(root, f)
        if "播放已核" in t or "播放已验证" in t:
            bad.append(f"{f}: 不得把搜索页说成已核播放")

    # G004-G010 必须保持 metadata_only，不得标已核全文/摘录/已授权。
    for it in items:
        if it.get("id", "").startswith(("G004", "G005", "G006", "G007", "G008", "G009", "G010")):
            if it.get("source_scope") != "metadata_only" or it.get("fulltext_verified") or it.get("excerpt_verified") or it.get("authorization_status") in ("已授权", "已获授权"):
                bad.append(f"{it.get('id')}: 元数据线索越权标注")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description="第三阶段3A/G001-G010 自动审计")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    bad = validate(Path(args.root).resolve())
    print(("FAIL " + str(len(bad))) if bad else "OK 第三阶段3A/G001-G010自动审计通过（10条L1编辑线索 / 0独立复听）")
    for x in bad:
        print(" -", x)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
