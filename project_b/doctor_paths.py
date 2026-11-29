#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doctor_paths.py —— 存储与路径自检（消灭"静默失败"）

检查项：
  1 关键盘符是否在线（D: 仓库 / E: 素材 / F: 冷数据 / G: 备份）
  2 E: 上的 junction 是否指向存在的目标（htdemucs、视频源）
  3 关键目录是否可写（temp、data、最优音频）
  4 关键文件是否可读（歌单长表、最优音频清单、store）
  5 归档/临时目录是否异常增长（提示清理）

用法：
  python -X utf8 project_b/doctor_paths.py          # 只报告
  python -X utf8 project_b/doctor_paths.py --strict # 有 FAIL 则退出码 1（供定时任务告警）
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

import sys as _sys
_sys.path.insert(0, r"D:\wx409.github.io")
try:
    from lib import paths as LP
except Exception:  # 仓库结构变动时降级
    LP = None

DRIVES = {"D:": "仓库", "E:": "素材", "F:": "冷数据", "G:": "备份"}
CRIT_DIRS = [
    Path(r"D:\wx409.github.io"),
    Path(r"D:\wx409.github.io\project_b"),
    Path(r"D:\wx409.github.io\data"),
    Path(r"D:\wx409.github.io\temp"),
    Path(r"E:\wx\王晰巡演_最优音频"),
    Path(r"E:\wx\论文素材_王晰作传\音域分析"),
]
CRIT_FILES = [
    LP.SETLIST_XLSX if LP else Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"),
    Path(r"D:\wx409.github.io\data\最优音频清单.xlsx"),
    Path(r"D:\wx409.github.io\data\song_coverage_status.json"),
]


def is_junction(p: Path) -> bool:
    try:
        return bool(p.stat().st_file_attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    fails = 0

    print("== 盘符 ==")
    for d, label in DRIVES.items():
        p = Path(d + "\\")
        if p.exists():
            try:
                free = round(shutil.disk_usage(str(p)).free / (1024 ** 3), 1)
                print(f"  OK   {d} {label}  可用 {free} GB")
            except Exception as e:
                print(f"  WARN {d} {label}  无法读取容量: {e}")
        else:
            print(f"  FAIL {d} {label} 不在线")
            fails += 1

    print("== junction（E: → F:）==")
    for jp in (Path(r"E:\wx\王晰巡演_视频源"),):
        if not jp.exists():
            print(f"  FAIL {jp} 不存在（目标 F 盘可能离线）")
            fails += 1
        else:
            n = len(list(jp.glob("*")))
            print(f"  OK   {jp} 可读，{n} 个条目")
    hd = list(Path(r"E:\wx\论文素材_王晰作传\音域分析").rglob("htdemucs"))
    if hd:
        broken = [p for p in hd if not p.exists()]
        print(f"  {'OK  ' if not broken else 'FAIL'} htdemucs 联接 {len(hd)} 个，失效 {len(broken)} 个")
        fails += len(broken)

    print("== 关键目录 ==")
    for p in CRIT_DIRS:
        if not p.exists():
            print(f"  FAIL 缺失 {p}")
            fails += 1
            continue
        probe = p / ".doctor_probe"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            print(f"  OK   {p} 可写")
        except Exception as e:
            print(f"  WARN {p} 不可写: {e}")

    print("== 关键文件 ==")
    for p in CRIT_FILES:
        if p.exists():
            print(f"  OK   {p.name}  {round(p.stat().st_size/1024,1)} KB")
        else:
            print(f"  FAIL 缺失 {p}")
            fails += 1

    print("== 归档/临时 ==")
    for d, limit_gb in ((Path(r"E:\wx\王晰巡演_最优音频\_superseded"), 2),
                        (Path(r"D:\wx409.github.io\temp"), 20),
                        (Path(r"F:\wx_cold\_recycled"), 20)):
        if d.exists():
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / (1024 ** 3)
            flag = "WARN" if size > limit_gb else "OK  "
            print(f"  {flag} {d}  {size:.2f} GB（阈值 {limit_gb} GB）")

    print(f"\n结论：{'全部通过' if fails == 0 else f'{fails} 项失败'}")
    return 1 if (fails and args.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
