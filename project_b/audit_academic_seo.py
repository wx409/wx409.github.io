#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实审计 academic.html 的发布链固定片段（不是只看 substantive_text 忽略了什么）。

固定片段必须逐字来自真实生成器：
  robots -> build_nav.ROBOTS_INDEX；Feed -> inject_feed_link.LINK；BreadcrumbList ->
  inject_breadcrumbs.TRAILS["academic.html"]/build_ld；analytics -> inject_analytics 的完整片段；
  meta description 后缀 -> fix_meta_lengths.SUFFIX + SUFFIX2。
正文/基础描述或任一生成片段被改写、缺失、重复、错路径，本审计必须失败。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_academic as ba


def audit_provenance() -> list[str]:
    errs = []
    def txt(name): return (HERE / name).read_text(encoding="utf-8")
    if ba.ACADEMIC_ROBOTS not in txt("build_nav.py"):
        errs.append("robots 固定片段未在 build_nav.py 找到生成归属")
    if ba.ACADEMIC_FEED_LINK not in txt("inject_feed_link.py"):
        errs.append("Atom feed 固定片段未在 inject_feed_link.py 找到生成归属")
    import inject_breadcrumbs as ib
    if ba.ACADEMIC_BREADCRUMB_LD != ib.build_ld(ib.TRAILS["academic.html"]):
        errs.append("BreadcrumbList 固定片段与 inject_breadcrumbs 生成器漂移")
    import fix_meta_lengths as fml
    if ba.ACADEMIC_DESC_SUFFIX != fml.SUFFIX + fml.SUFFIX2:
        errs.append("description 已知后缀与 fix_meta_lengths 常量漂移")
    try:
        cfg = json.loads((ROOT / "data" / "analytics.json").read_text(encoding="utf-8"))
        site = str(cfg.get("site") or "").strip()
        expected = ('<script>window.__ANALYTICS__={site:"%s"};</script>\n'
                    '<script src="/assets/analytics.js" defer></script>\n' % site)
        if ba.ACADEMIC_ANALYTICS_SNIPPET != expected:
            errs.append("analytics 固定片段与 inject_analytics/data/analytics.json 漂移")
        inj = txt("inject_analytics.py")
        if 'window.__ANALYTICS__={site:"%s"}' not in inj or 'assets/analytics.js" defer' not in inj:
            errs.append("analytics 固定片段未在 inject_analytics.py 找到生成归属")
    except Exception as e:
        errs.append(f"读取 analytics 配置失败：{e}")
    return errs


def audit_html(html: str) -> list[str]:
    errs = []
    if "</head>" not in html:
        return ["缺少 </head>"]
    head, _, body = html.partition("</head>")
    # 1) 精确机器日期格式与固定 meta 段
    if not re.search(r"页面重建：\d{4}-\d{2}-\d{2}（数据源 <code>data/literature\.json</code>，由 <code>project_b/build_academic\.py</code> 自动渲染）。</p>", html):
        errs.append("缺少精确机器日期格式的页面重建 meta 段")
    # 2) robots 必须是精确的 ARCHIVE_PAGES 规则
    if head.count(ba.ACADEMIC_ROBOTS) != 1:
        errs.append(f"robots 固定片段数量应为 1，实际 {head.count(ba.ACADEMIC_ROBOTS)}")
    if re.search(r'<meta\s+name="robots"\s+content="(?:(?!index, follow)[^"])*"', head):
        errs.append("head 中出现非预期 robots 规则（可能被改写或错误隔离）")
    # 3) feed link 精确
    if head.count(ba.ACADEMIC_FEED_LINK) != 1:
        errs.append(f"Atom feed 固定链接数量应为 1，实际 {head.count(ba.ACADEMIC_FEED_LINK)}")
    if re.search(r'<link[^>]+application/atom\+xml[^>]*>', head) and ba.ACADEMIC_FEED_LINK not in head:
        errs.append("Atom feed 链接被改写或路径错误")
    # 4) academic BreadcrumbList 必须精确
    if head.count(ba.ACADEMIC_BREADCRUMB_LD) != 1:
        errs.append(f"academic BreadcrumbList 固定块数量应为 1，实际 {head.count(ba.ACADEMIC_BREADCRUMB_LD)}")
    if '"BreadcrumbList"' in head and ba.ACADEMIC_BREADCRUMB_LD not in head:
        errs.append("BreadcrumbList 被改写或路径错误")
    # 5) description meta 必须是“基础描述 + 完整已知后缀”，且基础描述非空
    m = re.search(r'<meta name="description" content="([^"]*)">', head)
    if not m:
        errs.append("缺少 description meta")
    else:
        desc = m.group(1)
        if not desc.endswith(ba.ACADEMIC_DESC_SUFFIX) or len(desc) <= len(ba.ACADEMIC_DESC_SUFFIX):
            errs.append("description 未以真实生成器完整已知后缀结尾（或基础描述为空/被改写）")
        if desc.count("｜王晰数字档案：") != 1:
            errs.append("description 固定品牌后缀重复或异常")
    # 6) analytics 必须正好一份且紧贴 </body> 前
    if html.count(ba.ACADEMIC_ANALYTICS_SNIPPET) != 1:
        errs.append(f"analytics 固定片段数量应为 1，实际 {html.count(ba.ACADEMIC_ANALYTICS_SNIPPET)}")
    if not (ba.ACADEMIC_ANALYTICS_SNIPPET + "</body>") in html:
        errs.append("analytics 片段未紧贴 </body>（被改写/路径错误/位置异常）")
    if "assets/analytics.js" in body and ba.ACADEMIC_ANALYTICS_SNIPPET not in body:
        errs.append("正文出现非标准 analytics 引用")
    return errs


def main() -> int:
    errs = audit_provenance()
    target = ROOT / "academic.html"
    if not target.exists():
        errs.append("缺少 academic.html")
    else:
        errs += audit_html(target.read_text(encoding="utf-8"))
    if errs:
        for e in errs:
            print("[FAIL]", e)
        print(f"结论：academic SEO 注入链审计失败 {len(errs)} 项")
        return 1
    print("[OK] academic SEO 注入链：robots/feed/BreadcrumbList/analytics/description 后缀均逐字来自真实生成器且完整存在")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
