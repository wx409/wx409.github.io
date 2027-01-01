#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audio_gap_fill.py — 一到六巡音频缺口自动补全，R269候选。

兼容约定：
  RC 0: 核心审计及报告成功，可选步骤失败见 run_state。
  RC 2: 核心审计失败或覆盖状态不可相信。
  RC 3: 报告写入失败。

dry-run 保持历史语义：
  执行 scan/audit/report，跳过 fill/supplement/bump/notify。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path


ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
PY = sys.executable
WHOLE = ("全场", "整场", "上半场", "下半场", "完整", "全程")


class CoverageError(RuntimeError):
    pass


def run(script, *args):
    cmd = [PY, "-X", "utf8", str(ROOT / "project_b" / script), *args]
    print("  $", " ".join(cmd[2:]), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def optional_run(failures, script, *args):
    try:
        rc = run(script, *args)
    except OSError as exc:
        failures.append({
            "step": script,
            "rc": None,
            "error": str(exc),
        })
        print(f"[PARTIAL] {script} 启动失败: {exc}", flush=True)
        return False

    if rc != 0:
        failures.append({"step": script, "rc": rc})
        print(f"[PARTIAL] {script} RC={rc}", flush=True)
        return False

    return True


def file_version(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


def audit_coverage():
    path = DATA / "song_coverage_status.json"

    try:
        old_version = file_version(path)
        rc = run("song_coverage_audit.py")

        if rc != 0:
            raise CoverageError(f"覆盖审计失败，RC={rc}")

        current_version = file_version(path)

        if current_version is None:
            raise CoverageError("覆盖审计未生成状态文件")

        if current_version == old_version:
            raise CoverageError("覆盖审计返回成功，但状态文件未刷新")

        raw = path.read_text(encoding="utf-8-sig")

        if file_version(path) != current_version:
            raise CoverageError("覆盖状态文件在读取期间发生变化")

        cov = json.loads(raw)

    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CoverageError(f"覆盖审计结果读取失败: {exc}") from exc

    if not isinstance(cov, dict):
        raise CoverageError("覆盖审计JSON顶层不是对象")

    missing = cov.get("missing")
    count = cov.get("missing_count")
    suspect_count = cov.get("suspect_count")

    if not isinstance(missing, list):
        raise CoverageError("missing 缺失或不是数组")

    if type(count) is not int or count < 0:
        raise CoverageError("missing_count 缺失或无效")

    if count != len(missing):
        raise CoverageError("missing_count 与 missing 长度不一致")

    if type(suspect_count) is not int or suspect_count < 0:
        raise CoverageError("suspect_count 缺失或无效")

    for index, item in enumerate(missing):
        if not isinstance(item, dict):
            raise CoverageError(f"missing[{index}] 不是对象")

        for field in ("tour", "date", "city", "song"):
            value = item.get(field)
            if (
                value is None
                or isinstance(value, (dict, list, bool))
                or not str(value).strip()
            ):
                raise CoverageError(
                    f"missing[{index}].{field} 缺失或无效"
                )

    mtime = datetime.fromtimestamp(
        current_version[0] / 1_000_000_000
    ).astimezone().isoformat(timespec="seconds")

    return cov, mtime, current_version


def get_suspect_details(cov, failures):
    """兼容待确认的上游字段名，不从 missing 推算疑似项。"""
    count = cov["suspect_count"]

    candidates = [
        key for key in ("suspect", "suspects", "suspect_songs")
        if key in cov
    ]

    for key in candidates:
        rows = cov[key]
        if (
            isinstance(rows, list)
            and len(rows) == count
            and all(isinstance(row, dict) for row in rows)
        ):
            return rows, key

    if count == 0 and not candidates:
        return [], None

    failures.append({
        "step": "suspect_details",
        "rc": None,
        "error": "疑似明细字段缺失、结构异常或数量不一致",
    })
    print(
        "[PARTIAL] 疑似数量已保留，无法可靠取得完整明细",
        flush=True,
    )
    return None, None


def stage_bytes(path, content):
    """在目标目录暂存完整内容，不提前截断原文件。"""
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            tmp = Path(file.name)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        return tmp
    except BaseException:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def commit_reports(markdown, status, source_version):
    """分阶段写两份报告，第二次替换失败时回滚第一份。

    此处不承诺跨文件断电事务原子性。
    """
    md = DATA / "audio_gap_report.md"
    js = DATA / "audio_gap_status.json"
    source = DATA / "song_coverage_status.json"

    md_bytes = markdown.encode("utf-8")
    js_bytes = json.dumps(
        status, ensure_ascii=False, indent=1, allow_nan=False
    ).encode("utf-8")

    tmp_md = tmp_js = backup_md = None
    old_md_exists = md.exists()

    try:
        tmp_md = stage_bytes(md, md_bytes)
        tmp_js = stage_bytes(js, js_bytes)

        if old_md_exists:
            backup_md = stage_bytes(md, md.read_bytes())

        if file_version(source) != source_version:
            raise OSError("提交报告前覆盖审计文件再次变化")

        os.replace(tmp_md, md)
        tmp_md = None

        try:
            os.replace(tmp_js, js)
            tmp_js = None

        except OSError as commit_error:
            try:
                if old_md_exists:
                    os.replace(backup_md, md)
                    backup_md = None
                else:
                    md.unlink(missing_ok=True)
            except OSError as rollback_error:
                recovery_path = backup_md
                backup_md = None
                raise OSError(
                    "JSON提交失败且Markdown回滚失败；"
                    f"请核对两份报告。备份位置={recovery_path}，"
                    f"提交错误={commit_error}，"
                    f"回滚错误={rollback_error}"
                ) from rollback_error
            raise

    finally:
        for tmp in (tmp_md, tmp_js, backup_md):
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError as exc:
                    print(f"[WARN] 临时文件清理失败: {exc}", flush=True)


def md_value(value):
    return (
        str(value if value is not None else "待核")
        .replace("|", r"\|")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def main(argv=None):
    ap = argparse.ArgumentParser()

    ap.add_argument("--max-shows", type=int, default=10)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-scan", action="store_true")
    ap.add_argument(
        "--mode",
        default="auto",
        choices=["auto", "fill", "supplement"],
        help="auto=缺口多则补全、缺口少先做质量补充",
    )
    args = ap.parse_args(argv)

    failures = []
    run_id = uuid.uuid4().hex

    if not args.skip_scan:
        print("[1/5] 扫描 9 个 UP 的未收录视频（3 页）", flush=True)
        optional_run(
            failures,
            "bili_scan_missing.py",
            "--pages", "3",
        )

    print("[2/5] 逐曲核对覆盖", flush=True)

    try:
        cov, source_mtime, source_version = audit_coverage()
    except CoverageError as exc:
        print(f"[ERROR] {exc}；保留旧缺口报告", flush=True)
        return 2

    miss = cov["missing"]
    by_show = defaultdict(list)

    for m in miss:
        by_show[(m["tour"], m["date"], m["city"])].append(m["song"])

    print(
        f"      缺口场次 {len(by_show)}，缺口曲目 {len(miss)}",
        flush=True,
    )

    mode = args.mode
    if mode == "auto":
        mode = "fill" if len(miss) > 60 else "supplement"

    if miss:
        print(
            f"      模式判定：{mode}（缺口 {len(miss)} 首）",
            flush=True,
        )

        if args.dry_run:
            print("[3/5] dry-run：跳过实际补充", flush=True)

        elif mode == "fill":
            print(
                f"[3/5] 补全：60min+ 整场优先，"
                f"最多 {args.max_shows} 场",
                flush=True,
            )
            optional_run(
                failures,
                "bili_show_fill.py",
                "--from-gaps",
                "--limit", str(args.max_shows),
                "--top", "6",
            )

        else:
            print(
                f"[3/5] 质量补充：≥200kbps 未选中的音轨，"
                f"最多 {args.max_shows} 场",
                flush=True,
            )
            optional_run(
                failures,
                "bili_supplement.py",
                "--limit", str(args.max_shows),
                "--min-kbps", "200",
            )

        print("[5/5] 重新核对并写报告", flush=True)

        try:
            cov, source_mtime, source_version = audit_coverage()
        except CoverageError as exc:
            print(f"[ERROR] {exc}；保留旧缺口报告", flush=True)
            return 2

    else:
        print(
            "[3/5] 无明确缺口，无需补充；继续刷新报告",
            flush=True,
        )
        print("[5/5] 使用本次有效审计结果写报告", flush=True)

    miss2 = cov["missing"]
    suspect_count = cov["suspect_count"]
    suspects, suspect_field = get_suspect_details(cov, failures)

    by2 = defaultdict(int)
    for m in miss2:
        by2[f"{m['tour']} {m['date']} {m['city']}"] += 1

    now = datetime.now().astimezone()
    generated_at = now.strftime("%Y-%m-%d %H:%M")
    run_state = "partial" if failures else "ok"

    # 原四个字段保持原名、原类型、原计数口径。
    status = {
        "generated_at": generated_at,
        "missing_songs": len(miss2),
        "missing_shows": len(by2),
        "shows": dict(by2),
        "suspect_count": suspect_count,
        "suspect_details": suspects,
        "suspect_source_field": suspect_field,
        "coverage_file_mtime": source_mtime,
        "coverage_file_mtime_ns": source_version[0],
        "run_id": run_id,
        "run_at": now.isoformat(timespec="seconds"),
        "run_state": run_state,
        "failed_steps": failures,
        "dry_run": args.dry_run,
        "skip_scan": args.skip_scan,
        "requested_mode": args.mode,
        "selected_mode": mode if miss else None,
    }

    rep = [
        "# 一到六巡音频缺口报告",
        "",
        f"> {generated_at}｜缺口曲目 {len(miss2)} 首"
        f" / 场次 {len(by2)}",
        "",
        f"- 疑似待核：{suspect_count} 首（不计入明确缺口）",
        f"- 审计文件更新时间：{source_mtime}",
        f"- 执行状态：{run_state}",
        f"- 预演：{'是' if args.dry_run else '否'}",
        f"- 运行标识：{run_id}",
        "",
        "| 场次 | 缺口曲目 |",
        "|---|---|",
    ]

    for key, value in sorted(by2.items(), key=lambda kv: -kv[1]):
        rep.append(f"| {md_value(key)} | {value} |")

    if not miss2:
        rep.extend(["", "本次审计未发现明确缺口。"])

    if suspect_count:
        rep.extend(["", "## 疑似待核", ""])

        if suspects is None:
            rep.append("明细未能可靠读取，请核对覆盖审计原文件。")
        else:
            rep.extend([
                "| 巡次 | 日期 | 城市 | 曲目 |",
                "|---|---|---|---|",
            ])
            for row in suspects:
                values = [
                    md_value(row.get(key))
                    for key in ("tour", "date", "city", "song")
                ]
                rep.append("| " + " | ".join(values) + " |")

    if failures:
        rep.extend(["", "## 部分步骤异常", ""])
        for failure in failures:
            rep.append(
                f"- {failure['step']} RC={failure['rc']} "
                f"{md_value(failure.get('error', ''))}"
            )

    try:
        commit_reports("\n".join(rep), status, source_version)
    except (OSError, TypeError, ValueError) as exc:
        print(f"[ERROR] 缺口报告提交失败: {exc}", flush=True)
        return 3

    # 保留历史语义：首次没有缺口时不计数。
    if miss and not args.dry_run:
        try:
            sys.path.insert(0, str(ROOT / "project_b"))
            import gap_attempts
            gap_attempts.bump(
                [f"{t} {d} {c}" for (t, d, c) in by_show.keys()],
                limit=5,
            )
        except Exception as exc:
            print("尝试计数失败:", exc, flush=True)

    if miss2 and not args.dry_run:
        try:
            sys.path.insert(0, str(ROOT / "project_b"))
            import notify
            notify.record(
                "音频补全仍有缺口",
                f"一到六巡还剩 {len(miss2)} 首 / "
                f"{len(by2)} 场没有音频，"
                "详见 data/audio_gap_report.md",
                category="运维告警",
                source="audio_gap_fill",
            )
        except Exception as exc:
            print("通知失败:", exc, flush=True)

    print(
        f"[{run_state.upper()}] 明确缺口 {len(miss2)} 首"
        f" / {len(by2)} 场，疑似待核 {suspect_count} 首",
        flush=True,
    )

    # 兼容原 Windows && 任务链。
    # 可选步骤失败已进入日志及报告，不阻断后续任务。
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
