# -*- coding: utf-8 -*-
"""auto_update.py —— 王晰数字档案全链路编排器（无感更新）

流程（每步失败不阻塞后续，日志落 logs/）：
  1. watch（可选 --watch）：新歌/小酒馆 diff（只读，输出清单）
  2. 增量抓取：新 mid 的歌词+班底（fetch_credits_lyrics 增量模式）
  3. 构建：deploy_all.py（12 步，幂等）
  4. diff 检查：无变化则跳过发布
  5. 发布：git commit → push（本机凭据）→ IndexNow
  6. 日志：logs/auto_update_YYYYMMDD.log

用法：
  python project_b/auto_update.py --machine laptop|desktop --watch --no-push
  （--no-push 用于调试；默认全链路）
"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from core_runtime import single, timed, require_clean
from publish_lock import publish_lock, PublishLockBusy
from publish_guard import (
    PublishGuardError,
    dirty_dashboard_paths,
    ensure_remote_main,
    remote_main_sha,
    validate_dashboard_fast_forward,
)
ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"


def log(msg):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    line = "[%s] %s" % (ts, msg)
    print(line)
    LOGS.mkdir(exist_ok=True)
    with open(LOGS / ("auto_update_%s.log" % datetime.date.today().strftime("%Y%m%d")),
              "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot():
    """关键数据文件快照（用于 diff 判断）"""
    files = ["data/dashboard_data.json", "data/songs_meta.json", "data/albums.json",
             "data/tavern_audio.json", "data/live_repos.json", "data/cities.json",
             "data/timeline.json", "data/site_search_index.json"]
    return {f: sha256_file(ROOT / f) for f in files if (ROOT / f).exists()}


def run(cmd, cwd=None):
    r = timed(cmd, cwd=cwd or ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        log("!! %s 失败: %s" % (cmd[0], (r.stderr or r.stdout)[-300:]))
    return r.returncode == 0


def run_watchdog():
    """漏批巡检 + 自愈（2026-09-09 更新重启导致整夜停摆后新增）。

    watchdog_batches.py 退出码 1 = 存在漏批（属预期结果，不是脚本失败）。
    """
    log("-- watchdog_batches（漏批巡检 + 自愈）--")
    try:
        r = timed([sys.executable, str(ROOT / "project_b" / "watchdog_batches.py"),
                            "--no-catchup"],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=45 * 60,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except Exception as e:
        log("   [watchdog] 调用失败: %s" % e)
        return 2
    for ln in [x for x in (r.stdout or "").splitlines() if x.strip()][-8:]:
        log("   " + ln)
    if r.returncode == 1:
        log("   [watchdog] 存在漏批（已尝试自愈，详见 logs/watchdog_*.log 与站内通知）")
    elif r.returncode != 0:
        log("   [watchdog] 异常退出 %s: %s" % (r.returncode, (r.stderr or "")[-200:]))
    return r.returncode


def run_refresh_index():
    """指数长表 + 基线 每日刷新（2026-09-10 补缺口）。

    背景：deploy_all 的步骤里没有 00_build_matrix.py / compute_baseline_v1.py，
    日档案更新后站点基线不会自动跟着变。此步由 refresh_index_baseline.py 承担：
      · 每天只真跑一次（内部节流），受限会话写不了 E:\\ 时干净跳过
      · **非致命**：失败也继续后面的构建/发布，只记日志
    """
    log("-- refresh_index_baseline（指数长表 + 基线刷新）--")
    try:
        r = timed([sys.executable, "-X", "utf8",
                            str(ROOT / "project_b" / "refresh_index_baseline.py")],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=60 * 60,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except Exception as e:
        log("   [refresh] 调用失败（非致命）: %s" % e)
        return 2
    for ln in [x for x in (r.stdout or "").splitlines() if x.strip()][-8:]:
        log("   " + ln)
    if r.returncode != 0:
        log("   [refresh] 返回 %s（非致命，继续后续流程）" % r.returncode)
    return r.returncode


def run_dashboard_freshness():
    """大屏新鲜度哨兵（2026-10-14 增加，C 项 b）。

    大屏 daemon（计划任务 QQMusicDashboardAutoStart）若静默退出，页面会无声过期。
    此步**非致命**：过期则先尝试自动补建，仍过期就写站内通知（走既有 notify 通道）。
    """
    log("-- dashboard_freshness（大屏新鲜度哨兵 + 自动补建）--")
    try:
        r = timed([sys.executable, "-X", "utf8",
                            str(ROOT / "project_b" / "dashboard_freshness.py"), "--ensure"],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=60 * 40,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except Exception as e:
        log("   [freshness] 调用失败（非致命）: %s" % e)
        return 2
    for ln in [x for x in (r.stdout or "").splitlines() if x.strip()][-6:]:
        log("   " + ln)
    if r.returncode != 0:
        log("   [freshness] 仍过期（已写站内通知，非致命）")
    return r.returncode


def notify(title, msg):
    try:
        sys.path.insert(0, str(ROOT / "project_b"))
        import notify as nf
        nf.send(title or "📡 王晰数字档案", msg)
    except Exception as e:
        log("notify 失败: %s" % e)


ALARM = ROOT / "temp" / "链路告警.txt"


def alarm_on_failure(where: str, detail: str) -> None:
    """Local alarm only. Never publish on failure."""
    try:
        ALARM.write_text(
            f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}｜{where}\n{detail}\n"
            f"（本文件由 auto_update.py 失败分支写入；DSH 每次会话开头会查它，修好后可删）\n",
            encoding="utf-8")
    except Exception as e:
        log("写告警文件失败: %s" % e)


def _record(category, title, content, source="", url=""):
    """只写本地通知表，供 notifications.html 做细粒度聚合展示。"""
    try:
        sys.path.insert(0, str(ROOT / "project_b"))
        import notify as nf
        nf.record(title, content, category=category, source=source, url=url)
    except Exception as e:
        log("本地通知记录失败: %s" % e)


def notify_digest():
    """把 watch 结果按来源/条目写入本地通知表，供网页端聚合展示。

    不再受 Server酱条数限制，因此可以记录到更细的粒度：
    - QQ 新歌
    - 网易云新歌
    - Bing/全网动态
    """
    releases = json.loads((ROOT / "data" / "pending_releases.json").read_text(encoding="utf-8")) \
        if (ROOT / "data" / "pending_releases.json").exists() else {}
    netease = json.loads((ROOT / "data" / "pending_netease.json").read_text(encoding="utf-8")) \
        if (ROOT / "data" / "pending_netease.json").exists() else {}
    web = json.loads((ROOT / "data" / "pending_web.json").read_text(encoding="utf-8")) \
        if (ROOT / "data" / "pending_web.json").exists() else {}

    # QQ 新歌
    qq = releases.get("releases", []) or []
    for f in qq[:50]:
        name = f.get("name") or ""
        album = f.get("album") or "单曲"
        url = f.get("url") or ""
        _record("QQ新歌", "🎵 QQ新歌 · %s" % name,
                "专辑/单曲：%s\n已写入候选清单，后续自动补歌词/班底。" % album,
                source="QQ音乐", url=url)

    # 网易云新歌
    ne = netease.get("fresh", []) or []
    for f in ne[:50]:
        name = f.get("name") or ""
        album = f.get("album") or "单曲"
        url = f.get("url") or ""
        _record("网易云新歌", "🎵 网易云新歌 · %s" % name,
                "专辑/单曲：%s\n已写入候选清单，后续自动补歌词/班底。" % album,
                source="网易云", url=url)

    # Bing/全网动态
    wnew = web.get("new", []) or []
    for r in wnew[:100]:
        title = r.get("title") or "全网动态"
        url = r.get("url") or ""
        snippet = (r.get("snippet") or r.get("summary") or "")[:200]
        _record("全网动态", "📣 %s" % title,
                snippet + ("\n链接：%s" % url if url else ""),
                source="Bing聚合", url=url)

    total = len(qq) + len(ne) + len(wnew)
    if total:
        _record("汇总", "自动更新聚合完成",
                "本轮新增：QQ %d 首 / 网易云 %d 首 / 全网动态 %d 条" % (len(qq), len(ne), len(wnew)),
                source="auto_update")
    else:
        log("本轮无新增，不写本地通知明细。")


def check_constraints():
    # Fail before collection or bulk regeneration. Keep the post-build audit.
    timed([sys.executable, str(ROOT / "project_b" / "audit_claim_constraints.py"), "--check-only"],
          cwd=ROOT, check=True, timeout=90)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", choices=["laptop", "desktop"], default="laptop",
                    help="机器标签（仅日志用）；不再做双机错峰，笔记本每天都执行")
    ap.add_argument("--watch", action="store_true", help="先跑 watch_releases/watch_tavern（只读）")
    ap.add_argument("--no-push", action="store_true", help="仅运行离线终检，不采集、不提交、不推送（调试）")
    ap.add_argument("--no-watchdog", action="store_true", help="跳过漏批看门狗（调试）")
    ap.add_argument("--no-index-refresh", action="store_true", help="跳过指数长表+基线刷新（调试）")
    args = ap.parse_args()
    check_constraints()
    if args.no_push or os.environ.get("WX409_NO_PUSH")=="1":
        from release_guard import verify
        verify()
        print("Offline checks only. No collection, notifications or publication.")
        return
    snapshot = ROOT/"project_b"/"build_snapshot_from_official.py"
    if snapshot.is_file():
        if not run([sys.executable,"-B",str(snapshot),"--stage","retry","--publish"]):
            log("QQ snapshot still pending; see private attempts")
    wait = float(os.environ.get("WX409_CORE_PUBLISH_LOCK_WAIT", "180"))
    try:
        with publish_lock("core:auto_update", wait=wait):
            return _main_locked(args)
    except PublishLockBusy as e:
        alarm_on_failure("publish_lock", str(e))
        raise SystemExit(f"Publish lock not acquired: {e}")


def _main_locked(args):
    require_clean()
    os.environ['WX_CORE_PARENT'] = str(os.getpid())
    if timed(['git','rev-parse','--abbrev-ref','HEAD'],cwd=ROOT,capture_output=True,check=True).stdout.strip()!=b'main':
        raise SystemExit('Expected main')
    base = timed(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,check=True).stdout.decode('ascii').strip()
    try:
        ensure_remote_main(ROOT, {base})
    except PublishGuardError as e:
        alarm_on_failure("remote_start", str(e))
        raise SystemExit(f"Local and remote main differ: {e}")
    initial_dirty_dashboard = dirty_dashboard_paths(ROOT)

    # 说明：已取消双机错峰（此前 laptop 周末/desktop 工作日互相跳过）。
    # 现在统一由笔记本每天自动更新 + push + IndexNow，无需换班。
    log("=== 开始自动更新（%s，每天执行）===" % args.machine)
    check_constraints()
    before = snapshot()

    # 0. 指数长表 + 基线刷新（每日一次；失败非致命）
    # ⚠️ 必须排在看门狗**之前**：看门狗会检查「长表新鲜度」，而刷新在 00:04:46 才跑完。
    # 2026-09-12/13/14 连续三天 00:03 的「指数长表滞后 2 天」告警就是这条竞态造成的假告警
    # （看门狗先跑，看到的是刷新前的旧长表）。顺序调换后看门狗看到的是当日新鲜状态。
    if not args.no_index_refresh:
        run_refresh_index()

    # 0b. 看门狗：漏批巡检 + 自愈（2026-09-09 更新重启停摆事故后新增）
    if not args.no_watchdog:
        run_watchdog()

    # 0c. 大屏新鲜度哨兵（2026-10-14 新增；daemon 静默死掉时当日补建并告警）
    if not args.no_watchdog:
        run_dashboard_freshness()

    # 1. watch（新歌自动入库；小酒馆节目已结束，不再监测/推送）
    if args.watch:
        log("-- watch_releases (--apply 自动入库QQ新歌) --")
        run([sys.executable, str(ROOT / "project_b" / "watch_releases.py"), "--apply", "--no-notify"])
        log("-- watch_netease (--apply 自动入库网易云新歌) --")
        run([sys.executable, str(ROOT / "project_b" / "watch_netease.py"), "--apply", "--no-notify"])
        log("-- watch_web (Bing site: 聚合，只读) --")
        run([sys.executable, str(ROOT / "project_b" / "watch_web.py"), "--no-notify"])
        log("-- 汇总推送（歌曲类 + 消息类）--")
        notify_digest()

    # 1.85 巡演号增量抓取（非致命）
    log("-- fetch_tour_weibo（巡演号增量，最近 3 页）--")
    run([sys.executable, str(ROOT / "project_b" / "fetch_tour_weibo.py"), "3"])

    # 1.88 新歌自动入库（采集清单 / 发行表 / 时间轴；幂等，失败不阻断）
    log("-- auto_song_intake（新歌自动入各环节）--")
    run([sys.executable, str(ROOT / "project_b" / "auto_song_intake.py")])

    # 1.9 官宣扫描 → 候选箱（只收集，不自动入库；失败不阻断）
    log("-- scan_intake（官宣扫描，写候选箱）--")
    run([sys.executable, str(ROOT / "project_b" / "scan_intake.py"), "--days", "7"])

    # 1.5 GEO：问答自动生长（幂等；新素材/新金句/新实测会自动变成 Q&A）
    for _qa in ("build_qa_from_tavern.py", "build_qa_from_stage.py", "build_qa_from_claims.py"):
        _p = ROOT / "project_b" / _qa
        if _p.exists():
            log(f"-- {_qa} --")
            run([sys.executable, str(_p)])

    # 2. 构建（deploy_all 自带敏感文件扫描；内部已含 commit）
    check_constraints()
    log("-- deploy_all --")
    current = timed(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,check=True).stdout.decode('ascii').strip()
    accepted_head = base
    if current != base:
        try:
            accepted = validate_dashboard_fast_forward(
                ROOT, base, current, initial_dirty_paths=initial_dirty_dashboard)
            ensure_remote_main(ROOT, {base, current})
        except PublishGuardError as e:
            alarm_on_failure("concurrent_commit", str(e))
            raise SystemExit(f"Concurrent commit during collection: {e}")
        accepted_head = current
        log("-- 已接受合法 dashboard 白名单快进: %s..%s（%d commits）--" % (
            base[:9], current[:9], len(accepted.get("commits") or [])))
    else:
        try:
            ensure_remote_main(ROOT, {base})
        except PublishGuardError as e:
            alarm_on_failure("remote_changed", str(e))
            raise SystemExit(f"Remote main changed during collection: {e}")
    ok = run([sys.executable, str(ROOT / "project_b" / "deploy_all.py"), "--no-push", "--no-notify"])
    if not ok:
        log("deploy_all 失败，终止发布")
        notify("⚠️ 自动更新失败：deploy_all 出错", "详情见 logs/ 目录")
        alarm_on_failure("deploy_all", "deploy_all 非零退出，详见 temp/deploy_run.log")
        raise SystemExit(2)

    # 3. 检查是否有未推送的 commit（deploy_all 内部已 commit，
    #    工作区恒为空，不能用 git status 判断，改用 rev-list 对比远端）
    require_clean()
    head = timed(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,check=True).stdout.decode('ascii').strip()
    if head == accepted_head:
        if accepted_head == base:
            return
        # CORE had no new tracked changes, but a validated dashboard fast-forward
        # happened during collection. Publish it only if the remote is still the
        # original base or already that exact commit; never overwrite other remote work.
        try:
            remote_now = ensure_remote_main(ROOT, {base, accepted_head})
        except PublishGuardError as e:
            alarm_on_failure("remote_changed", str(e))
            raise SystemExit(f"Remote main changed during collection: {e}")
        if remote_now == base:
            log("-- git push（仅合法 dashboard 快进）--")
            from publish_guard import push_checked, DASHBOARD_ALLOWLIST
            push_checked(ROOT, remote_now, head, DASHBOARD_ALLOWLIST)
        return
    if timed(['git','rev-parse','HEAD^'],cwd=ROOT,capture_output=True,check=True).stdout.decode('ascii').strip() != accepted_head:
        raise SystemExit('Unexpected history')
    from release_guard import verify
    verify()

    # 4. 发布
    try:
        remote_before_push = ensure_remote_main(ROOT, {base, accepted_head})
    except PublishGuardError as e:
        alarm_on_failure("remote_changed", str(e))
        raise SystemExit(f"Remote main changed during collection: {e}")
    log("-- git push --")
    from publish_guard import push_checked, DASHBOARD_ALLOWLIST, core_allowlist, _commit_changed_paths
    allowed = core_allowlist(ROOT)
    if any(path not in allowed for _,path in _commit_changed_paths(ROOT,head)):
        raise SystemExit("unreviewed core output")
    try:
        push_checked(ROOT,remote_before_push,head,allowed | DASHBOARD_ALLOWLIST)
    except Exception as exc:
        log("push verification failed: "+str(exc))
        alarm_on_failure("push_guard",type(exc).__name__)
        raise SystemExit(3)
    log("-- IndexNow 通知 --")
    run([sys.executable, str(ROOT / "project_b" / "deploy_all.py"), "--notify-only"])
    # IndexNow 通知搜索引擎保留；但不再向 Server酱(微信)推送"更新完成"，
    # 以免占用 Server酱 免费推送名额（每日仅 5 条）。
    log("=== 完成 ===")


if __name__ == "__main__":
    with single("auto_update"):
        main()
