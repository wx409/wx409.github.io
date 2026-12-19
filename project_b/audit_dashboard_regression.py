#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大屏 / 数据展板结构回归审计（2026-12-19）。

防止以下已确认结构被后续生成器/自动部署写回旧版：
  · 大屏 #overviewMerged 的 A/B/C 三层顺序；
  · 平台数据区拆成 B 曲库覆盖（#pdCoverage）与 C 平台互动（#pdBody）；
  · 数据展板 analysis-board.html 的合并快照 #heatBox、多城市曲线 #cityCurvesBox；
  · 自动部署不得覆盖 analysis-board.html；
  · 公开页/数据不得重新出现已删除的旧口径文字。

退出码：0=通过，1=发现回退。
用法：python -X utf8 project_b\audit_dashboard_regression.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
MASTER = Path(r"E:\wx\QQ音乐大屏生成器_GEO优化版_源码.py")
SNAPSHOT = ROOT / "project_b" / "QQ音乐大屏生成器_GEO优化版_源码.py"
PRESET = Path(r"D:\DSH\_presets-bundle\cordis.patch.yml")
DASH = ROOT / "dashboard" / "index.html"
BOARD = ROOT / "dashboard" / "analysis-board.html"

errors = []
warnings = []


def fail(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def check(ok, msg):
    if not ok:
        fail(msg)


def ordered(text, labels):
    pos = [text.find(x) for x in labels]
    if any(p < 0 for p in pos):
        fail("缺少结构锚点：" + " / ".join(x for x, p in zip(labels, pos) if p < 0))
        return False
    if pos != sorted(pos):
        fail("结构顺序错误：" + " → ".join(labels))
        return False
    return True


def main() -> int:
    # 1) 大屏当前产物
    if not DASH.exists():
        fail("缺少 dashboard/index.html")
        dash = ""
    else:
        dash = DASH.read_text(encoding="utf-8", errors="replace")
        for label in ('id="overviewMerged"', 'id="qqOverviewPart"', 'id="platformCoveragePart"',
                      'id="pdCoverage"', 'id="platformDataSection"', 'id="pdBody"', 'id="pdChanges"',
                      'id="listenPulseBar"', 'id="monthlyCard"', 'id="microTrendBox"'):
            check(label in dash, f"大屏缺少 {label}")
        ordered(dash, ['id="overviewMerged"', 'id="qqOverviewPart"', 'id="platformCoveragePart"',
                       'id="platformDataSection"', 'id="microTrendBox"'])
        for label in ("一、QQ音乐 · 收听态势与当月榜单", "二、多平台曲库覆盖", "三、平台互动快照"):
            check(label in dash, f"大屏缺少层级标题：{label}")
        check("最近有效日收听态势" in dash, "大屏缺少“最近有效日收听态势”")
        # 旧口径文字只允许存在于 JS 注释中；检查可见文本时剔除注释与脚本
        import re as _re
        visible = _re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", dash, flags=_re.S | _re.I)
        for bad in ("两个半八度", "霍圆元", "声音化妆", "抒情花腔"):
            check(bad not in visible, f"大屏可见正文重新出现旧口径：{bad}")

    # 2) 数据展板（静态页）
    if not BOARD.exists():
        fail("缺少 dashboard/analysis-board.html")
        board = ""
    else:
        board = BOARD.read_text(encoding="utf-8", errors="replace")
        for label in ('id="heatBox"', 'id="snapshot-table"', 'id="platformSnap"',
                      'id="cityCurvesBox"', 'id="cityCurves"'):
            check(label in board, f"展板缺少 {label}")
        for bad_id in ('id="snapBox"', 'id="platformSnapBox"', 'id="c_gz"'):
            check(bad_id not in board, f"展板重新出现已合并/移除的旧块：{bad_id}")
        visible = _re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", board, flags=_re.S | _re.I)
        for bad in ("两个半八度", "霍圆元", "声音化妆", "抒情花腔"):
            check(bad not in visible, f"展板可见正文重新出现旧口径：{bad}")

    # 3) 母版 / 仓库快照 / 自动部署保护
    for label, p in (("母版", MASTER), ("project_b 快照", SNAPSHOT)):
        if not p.exists():
            fail(f"缺少大屏生成器{label}：{p}")
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        for marker in ('id="overviewMerged"', 'id="qqOverviewPart"', 'id="platformCoveragePart"',
                       'id="pdCoverage"', 'id="platformDataSection"', 'id="pdBody"', 'id="pdChanges"',
                       'protected = {"analysis-board.html"}'):
            check(marker in t, f"{label}缺少/丢失：{marker}")
    if MASTER.exists() and SNAPSHOT.exists():
        check(MASTER.read_bytes() == SNAPSHOT.read_bytes(),
              "E盘母版与 project_b 快照字节不一致（先同步再发布）")

    # 4) 平台脚本 / 公开数据 / 本地全量档案
    for name in ("collect_platform_catalog.py", "collect_platform_metrics.py",
                 "build_platform_metrics_changes.py", "daily_platform_metrics.py", "monthly_platform_refresh.py",
                 "platform_event_effects.py"):
        check((ROOT / "project_b" / name).exists(), f"缺少平台脚本 project_b/{name}")
    for name in ("platform_catalog.json", "platform_metrics_latest.json",
                 "platform_metrics_changes.json", "platform_event_effects.json"):
        check((ROOT / "data" / name).exists(), f"缺少平台数据 data/{name}")
    try:
        latest = json.loads((ROOT / "data" / "platform_metrics_latest.json").read_text(encoding="utf-8"))
        date = latest.get("date")
        archive = Path(r"E:\wx\index_records\平台数据档案\daily") / f"{date}.json"
        if archive.exists():
            arch = json.loads(archive.read_text(encoding="utf-8"))
            check(len(arch.get("rows") or []) == len(latest.get("rows") or []),
                  "本地全量档案行数与公开 latest 不一致")
            check(len(latest.get("rows") or []) > 10, "公开 latest 被截断为 Top10")
        else:
            warn(f"本地全量档案不存在（{archive}）")
    except Exception as e:
        fail(f"读取平台快照/全量档案失败：{e}")

    # 5) 预设与路径速查
    if PRESET.exists():
        ps = PRESET.read_text(encoding="utf-8", errors="replace")
        check(ps.count("平台数据 / 看板 / 本地留存路径速查（2026-12-19，必读）") >= 2,
              "预设缺少路径速查块（应在 md-wx409 与 wx409-maintainer 各一处）")
        for bad in ("两个半八度", "霍圆元", "声音化妆", "抒情花腔"):
            check(bad not in ps, f"预设重新出现旧口径：{bad}")
    else:
        warn("未找到生效预设文件（本机外环境可忽略）")
    doc = ROOT / "docs" / "平台数据与看板_路径速查_20261219.md"
    if not doc.exists():
        warn("docs 路径速查（本地 docs/ 被 gitignore）不存在")

    # 6) deploy_all 必须挂回归审计
    dep = ROOT / "project_b" / "deploy_all.py"
    if dep.exists():
        dt = dep.read_text(encoding="utf-8", errors="replace")
        check("audit_dashboard_regression.py" in dt, "deploy_all.py 未挂载大屏回归审计")

    for w in warnings:
        print("[WARN]", w)
    if errors:
        for e in errors:
            print("[FAIL]", e)
        print(f"结论：发现 {len(errors)} 项回退/不一致")
        return 1
    print("[OK] 大屏 A/B/C 三层、平台区拆分、展板合并快照、多城市曲线、生成器保护、预设速查均一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
