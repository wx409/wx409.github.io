#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-3：Dashboard 首屏摘要与异步加载回归审计。"""
from __future__ import annotations

import hashlib
import os
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "dashboard"


def main() -> int:
    problems = []
    view_p, sum_p, html_p = D / "dashboard_view.json", D / "dashboard_summary.json", D / "index.html"
    for p in (view_p, sum_p, html_p, D / "dashboard_data.json"):
        if not p.exists():
            problems.append(f"缺少 {p.relative_to(ROOT)}")
    if problems:
        for x in problems:
            print("[FAIL]", x)
        return 1
    raw = view_p.read_bytes()
    view = json.loads(raw.decode("utf-8"))
    summ = json.loads(sum_p.read_text(encoding="utf-8"))
    fields = json.loads((ROOT / "data" / "dashboard_summary_fields.json").read_text(encoding="utf-8")).get("required_fields") or []
    if summ.get("schema_version") != "1.0":
        problems.append("summary schema_version 非 1.0")
    if (summ.get("source") or {}).get("sha256") != hashlib.sha256(raw).hexdigest():
        problems.append("summary source.sha256 与当前 dashboard_view.json 不一致（需重跑 build_dashboard_summary.py）")
    sm = summ.get("summary") or {}
    for k in fields:
        if k not in sm:
            problems.append(f"summary 缺少必需字段 {k}")
        elif sm.get(k) != view.get(k):
            problems.append(f"summary 字段 {k} 与完整数据不一致")
    extra = sorted(set(sm) - set(fields))
    if extra:
        problems.append(f"summary 含未声明字段：{extra}")
    if sum_p.stat().st_size >= view_p.stat().st_size * 0.25:
        problems.append(f"summary 体积未显著小于完整数据（{sum_p.stat().st_size} vs {view_p.stat().st_size}）")
    html = html_p.read_text(encoding="utf-8", errors="ignore")
    for marker in ['id="dash-data-loader"', "dashboardDataReady", "dashboardSummaryReady", "fetchJSONAsync('dashboard_summary.json'", "fetchJSONAsync('dashboard_view.json'", "fetchJSONAsync('dashboard_data.json'", 'data-after-dash="1"', "runDeferredScripts"]:
        if marker not in html:
            problems.append(f"dashboard/index.html 缺少异步数据入口标记：{marker}")
    if "xhr.open('GET', u, false)" in html or "XMLHttpRequest" in html:
        problems.append("dashboard/index.html 仍含同步 XHR / XMLHttpRequest")
    if re.search(r"fetchJSON\('dashboard_view\.json'\s*\+\s*ts\)", html):
        problems.append("dashboard/index.html 仍保留旧同步 fetchJSON 调用")
    if html.count('data-after-dash="1"') < 5:
        problems.append("dashboard/index.html 待延迟脚本标记数量异常")
    # 模板主文件/镜像一致性 + 生成器已接入 transform
    # Production always checks real E. Guarded offline replay checks its actual sandbox master.
    e = Path((os.environ.get("WX409_TEMPLATE_MASTER") if os.environ.get("WX409_OFFLINE_GUARD") == "1" else None)
             or r"E:\wx\QQ音乐大屏生成器_GEO优化版_源码.py")
    m = ROOT / "project_b" / "QQ音乐大屏生成器_GEO优化版_源码.py"
    if not m.exists():
        problems.append("缺少 project_b 生成器镜像")
    else:
        ms = m.read_text(encoding="utf-8", errors="ignore")
        for marker in ["import dashboard_transform", "_wx_dt.transform_html", "_wx_dt.build_summary"]:
            if marker not in ms:
                problems.append(f"生成器镜像未接入 {marker}")
        if e.exists() and e.read_bytes() != m.read_bytes():
            problems.append("生成器 E 盘母版与 project_b 镜像不一致")
    if problems:
        for x in problems:
            print("[FAIL]", x)
        print(f"结论：{len(problems)} 项问题")
        return 1
    ratio = sum_p.stat().st_size / view_p.stat().st_size * 100
    print(f"[OK] dashboard_summary.json {sum_p.stat().st_size} bytes（完整 {view_p.stat().st_size} bytes，{ratio:.1f}%）；字段 {len(fields)} 项与源一致；异步门/回退/延迟脚本标记齐全；生成器已接入且母版镜像一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
