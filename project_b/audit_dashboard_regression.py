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
import ast
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
# Isolated full-chain check compares the real sandbox master used by template_patches.
# Production still requires exact equality with the actual E drive master.
MASTER = Path((os.environ.get("WX409_TEMPLATE_MASTER") if os.environ.get("WX409_OFFLINE_GUARD") == "1" else None)
              or r"E:\wx\QQ音乐大屏生成器_GEO优化版_源码.py")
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

    # 3) 母版 / 仓库快照 / 自动部署保护：检查真实白名单保护行为，不绑定旧字面量
    for label, p in (("母版", MASTER), ("project_b 快照", SNAPSHOT)):
        if not p.exists():
            fail(f"缺少大屏生成器{label}：{p}")
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        for marker in ('id="overviewMerged"', 'id="qqOverviewPart"', 'id="platformCoveragePart"',
                       'id="pdCoverage"', 'id="platformDataSection"', 'id="pdBody"', 'id="pdChanges"',
                       'DASHBOARD_DEPLOY_FILES = ("dashboard_data.json", "dashboard_lite.json", "dashboard_summary.json", "dashboard_view.json", "index.html", "llms.txt", "echarts.min.js", "search_engine.js")'):
            check(marker in t, f"{label}缺少/丢失：{marker}")
        for err in audit_auto_deploy_behavior(t, p):
            fail(f"{label}自动部署保护行为不合格：{err}")
    if MASTER.exists() and SNAPSHOT.exists():
        check(MASTER.read_bytes()==SNAPSHOT.read_bytes(),"E盘母版与 project_b 快照字节不一致（先同步再发布）")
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


def audit_auto_deploy_behavior(source: str, src_path: Path) -> list[str]:
    """真实检查 auto_deploy 只写显式 owned 白名单且绝不覆盖 analysis-board.html。

    - 静态 AST：DASHBOARD_DEPLOY_FILES 必须精确等于既有 8 个 owned 文件；auto_deploy 必须用
      `owned` / `paths`、`--only` 提交，不得把 analysis-board.html 纳入 deploy 列表或提交路径。
    - 动态隔离仓：在临时本地 git 仓库（本地 bare remote，不联网）真实调用从生成器 AST 提取的
      auto_deploy，验证 `dashboard/analysis-board.html` 哨兵字节不变、提交清单仅 owned、
      其他未暂存/已暂存 WIP 不被覆盖或夹带；临时目录与 bare remote 用完销毁，不触碰生产/E/daemon。
    """
    errs: list[str] = []
    expected = {"dashboard_data.json", "dashboard_lite.json", "dashboard_summary.json",
                "dashboard_view.json", "index.html", "llms.txt", "echarts.min.js", "search_engine.js"}
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return [f"生成器语法错误：{e}"]
    deploy_files = None
    auto_node = None
    keep_nodes = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "DASHBOARD_DEPLOY_FILES":
                    try:
                        deploy_files = ast.literal_eval(node.value)
                    except Exception:
                        deploy_files = None
                    keep_nodes.append(node)
                elif isinstance(tgt, ast.Name) and tgt.id == "PUBLISH_LOCK_RELATIVE":
                    keep_nodes.append(node)
        elif isinstance(node, ast.FunctionDef):
            if node.name in ("auto_deploy", "_copy_with_retry", "_staged_has", "_try_publish_lock", "_release_publish_lock", "_publish_lock_path"):
                keep_nodes.append(node)
                if node.name == "auto_deploy":
                    auto_node = node
    if not isinstance(deploy_files, (tuple, list)) or set(deploy_files) != expected or len(deploy_files) != len(expected):
        errs.append(f"DASHBOARD_DEPLOY_FILES 白名单漂移/含非 owned 文件：{deploy_files!r}")
    if auto_node is None:
        return errs + ["缺少 auto_deploy 函数"]
    fn_src = ast.get_source_segment(source, auto_node) or ""
    if "protected = {\"analysis-board.html\"}" in fn_src:
        errs.append("auto_deploy 仍包含已过时的 protected 字面量逻辑")
    for bad in ('"analysis-board.html"', "'analysis-board.html'", "analysis-board"):
        if bad in fn_src:
            errs.append(f"auto_deploy 内出现受保护展板引用/写入：{bad}")
    if 'owned = ["dashboard/" + name for name in DASHBOARD_DEPLOY_FILES]' not in fn_src and "owned = ['dashboard/' + name for name in DASHBOARD_DEPLOY_FILES]" not in fn_src:
        errs.append("auto_deploy 的 owned 未从 DASHBOARD_DEPLOY_FILES 派生")
    if 'git("commit", "--only"' not in fn_src and "git('commit', '--only'" not in fn_src:
        errs.append("auto_deploy commit 未显式使用 --only 限定路径")
    if "git(\"add\"" in fn_src or "git('add'" in fn_src:
        errs.append("auto_deploy 不得 git add 其它 WIP")
    if '"--", *paths' not in fn_src and "'--', *paths" not in fn_src:
        errs.append("auto_deploy 未将 paths 作为提交 pathspec")
    if "_try_publish_lock" in source:
        if "_try_publish_lock(" not in fn_src or "_release_publish_lock(" not in fn_src:
            errs.append("auto_deploy 使用发布锁但未在 try/finally 中成对获取/释放")
        if "自动部署延迟" not in fn_src:
            errs.append("auto_deploy 缺少锁忙延迟日志/分支")
    if errs:
        return errs

    # 动态行为隔离仓
    class _Log:
        def __init__(self): self.lines = []
        def info(self, msg, *a): self.lines.append(("info", msg % a if a else msg))
        def warning(self, msg, *a): self.lines.append(("warn", msg % a if a else msg))

    def git(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")

    with tempfile.TemporaryDirectory(prefix="audit_qq_autodeploy_") as td:
        tmp = Path(td)
        bare = tmp / "remote.git"
        repo = tmp / "work"
        src_dash = tmp / "generated_dashboard"
        src_dash.mkdir(parents=True)
        r = git(tmp, "init", "--bare", "-b", "main", str(bare))
        if r.returncode != 0: return [f"临时 bare 仓库创建失败：{r.stderr}"]
        r = git(tmp, "init", "-b", "main", str(repo))
        if r.returncode != 0: return [f"临时工作仓库创建失败：{r.stderr}"]
        for k, v in (("user.email", "audit@local"), ("user.name", "audit")):
            git(repo, "config", k, v)
        (repo / "dashboard").mkdir(); (repo / "project_b").mkdir()
        sentinel = "<!doctype html><!-- SENTINEL analysis-board: must never be overwritten --><h1>保护展板</h1>\n"
        other_sentinel = "other WIP sentinel untouched\n"
        (repo / "dashboard" / "analysis-board.html").write_text(sentinel, encoding="utf-8")
        (repo / "dashboard" / "other-wip.html").write_text(other_sentinel, encoding="utf-8")
        source_rel = "project_b/" + src_path.name
        (repo / source_rel).write_bytes(src_path.read_bytes())
        # Private synthetic approval/receipt for the real projection code; never use production approval here.
        for module in ("operational_raw.py","public_song_display.py"):
            shutil.copy2(ROOT/"project_b"/module, repo/"project_b"/module)
        import hashlib
        def fp(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        synthetic_work={"work_id":"fixture:private","kind":"material"}
        synthetic_version={"mid":"fixture-private-id","name":"fixture private item","work_id":"fixture:private","is_material":True}
        receipt=tmp/"receipt.json";receipt.write_text(json.dumps([{"work":synthetic_work,"version":synthetic_version}]),encoding="utf8")
        approval=tmp/"approval.json";approval.write_text(json.dumps({"schema":1,"private_originals":str(receipt),"material_records":[{"mid":synthetic_version["mid"],"work_id":synthetic_work["work_id"],"work_sha256":fp(synthetic_work),"version_sha256":fp(synthetic_version)}]}),encoding="utf8")
        private_root=tmp/"private_raw";private_root.mkdir()
        old_full={"timestamp":"old","total_songs":2,"song_index":[{"uid":"L:fixture-private-id","name":"fixture private item","latest":0},{"uid":"L:fixture-public-id","name":"fixture public song","latest":12}]}
        new_full=dict(old_full,timestamp="new")
        (private_root/"dashboard_data.json").write_text(json.dumps(old_full),encoding="utf8")
        for name in deploy_files:
            if name.endswith(".json"):
                old=old_full if name=="dashboard_data.json" else {"fixture":"old","name":name}
                new=new_full if name=="dashboard_data.json" else {"fixture":"new","name":name}
                (repo/"dashboard"/name).write_text(json.dumps(old),encoding="utf8")
                (src_dash/name).write_text(json.dumps(new),encoding="utf8")
            else:
                (repo / "dashboard" / name).write_text(f"old {name}\n", encoding="utf-8")
                (src_dash / name).write_text(f"new generated {name} {os.getpid()}\n", encoding="utf-8")
        if git(repo, "add", "--", source_rel, "dashboard/other-wip.html", "dashboard/analysis-board.html", *["dashboard/"+n for n in deploy_files]).returncode != 0 or git(repo, "commit", "-m", "init").returncode != 0:
            return ["临时仓库初始化提交失败"]
        git(repo, "remote", "add", "origin", str(bare))
        if git(repo, "push", "-u", "origin", "main").returncode != 0:
            return ["临时仓库推送到本地 bare remote 失败"]
        # 1) 预暂存无关 WIP：必须直接跳过、不复制、不提交
        (repo / "dashboard" / "other-wip.html").write_text("staged other WIP\n", encoding="utf-8")
        git(repo, "add", "dashboard/other-wip.html")
        ns = {"__file__": str(src_path), "__name__": "audit_extracted_generator", "os": os, "re": re, "sys": sys,
              "shutil": shutil, "subprocess": subprocess, "datetime": datetime, "time": __import__("time"),
              "json": json, "logger": _Log(), "WEBSITE_REPO": str(repo),
              "PUBLISH_LOCK_RELATIVE": os.path.join("temp", "publish.lock")}
        mod = ast.Module(body=keep_nodes, type_ignores=[])
        ast.fix_missing_locations(mod)
        try:
            exec(compile(mod, str(src_path), "exec"), ns)
            def call(review):
                saved={k:os.environ.get(k) for k in ("WX409_REGISTRY_REVIEW","WX409_OPERATIONAL_RAW_ROOT")}
                try:
                    os.environ["WX409_REGISTRY_REVIEW"]=str(review)
                    os.environ["WX409_OPERATIONAL_RAW_ROOT"]=str(private_root)
                    return ns["auto_deploy"](str(src_dash))
                finally:
                    for k,v in saved.items():
                        if v is None:os.environ.pop(k,None)
                        else:os.environ[k]=v
            call(approval)
        except Exception as e:
            return [f"提取 auto_deploy 执行异常：{type(e).__name__}: {e}"]
        if git(repo, "diff", "--cached", "--name-only").stdout.strip() != "dashboard/other-wip.html":
            errs.append("预暂存无关 WIP 时 auto_deploy 改变了暂存区")
        if (repo / "dashboard" / "index.html").read_text(encoding="utf-8").startswith("new generated"):
            errs.append("存在预暂存无关 WIP 时 auto_deploy 仍复制了生成文件（应中止）")
        git(repo,"commit","-qm","fixture: reviewed sentinel","--","dashboard/other-wip.html")
        git(repo,"push","origin","main")
        # Deployment must never include generator source.
        (repo / "dashboard" / "other-wip.html").write_text("unstaged other WIP untouched\n", encoding="utf-8")
        before_head = git(repo, "rev-parse", "HEAD").stdout.strip()
        before_owned={n:(repo/"dashboard"/n).read_bytes() for n in deploy_files}
        old_private=(private_root/"dashboard_data.json").read_bytes()
        call(tmp/"missing-review.json")
        if git(repo,"rev-parse","HEAD").stdout.strip()!=before_head or any((repo/"dashboard"/n).read_bytes()!=b for n,b in before_owned.items()) or (private_root/"dashboard_data.json").read_bytes()!=old_private:
            errs.append("缺少私有审批时 dashboard owner 未失败关闭")
        call(approval)
        after_head = git(repo, "rev-parse", "HEAD").stdout.strip()
        public=json.loads((repo/"dashboard/dashboard_data.json").read_bytes())
        if public["song_index"] != new_full["song_index"][1:] or public["total_songs"]!=new_full["total_songs"]:
            errs.append("公开 dashboard 投影改变非目标指标或未移出审核条目")
        if (private_root/"dashboard_data.json").read_bytes()!=(src_dash/"dashboard_data.json").read_bytes():
            errs.append("大屏私有原始未完整保留")
        if any((repo/"dashboard"/n).read_bytes()!=(src_dash/n).read_bytes() for n in deploy_files if n!="dashboard_data.json"):
            errs.append("大屏其它白名单文件未按原字节发布")
        if before_head == after_head:
            errs.append("正常路径 auto_deploy 未产生白名单提交")
        if (repo / "dashboard" / "analysis-board.html").read_text(encoding="utf-8") != sentinel:
            errs.append("auto_deploy 覆盖/修改了 dashboard/analysis-board.html")
        if git(repo, "show", "HEAD:dashboard/analysis-board.html").stdout != sentinel:
            errs.append("auto_deploy 提交了受保护的 dashboard/analysis-board.html")
        if (repo / "dashboard" / "other-wip.html").read_text(encoding="utf-8") != "unstaged other WIP untouched\n":
            errs.append("auto_deploy 覆盖了未暂存的其它 WIP")
        committed = set(git(repo, "-c", "core.quotepath=false", "show", "--name-only", "--pretty=format:", "HEAD").stdout.splitlines()) - {""}
        want = {"dashboard/" + n for n in deploy_files}
        if committed != want:
            errs.append(f"auto_deploy 提交清单不等于 owned：多={sorted(committed-want)} 少={sorted(want-committed)}")
        if any("analysis-board" in x for x in committed):
            errs.append("auto_deploy 提交清单包含 analysis-board.html")
        # 本地 remote 确实收到该提交
        if git(bare, "rev-parse", "refs/heads/main").stdout.strip() != after_head:
            errs.append("auto_deploy 未推送到本地测试 remote")
    return errs


if __name__ == "__main__":
    raise SystemExit(main())
