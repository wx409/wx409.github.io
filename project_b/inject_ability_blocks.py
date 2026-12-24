#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""已废弃旧能力主线注入器（严格限用版 P0 守卫）。

旧版曾向 voice.html / live.html 注入 YIN 旧聚合「能力主线」区块（含旧读数/旧稳定音表述）。
严格声学 v1.0 上线后：
- 所有 legacy 声学页（voice/vocal/stage/skill/acoustic-report/...）必须是 quarantine STUB，绝不注入旧读数；
- live.html 若残留旧 `<!-- ABILITY_START -->…<!-- ABILITY_END -->` 区块，主动移除，不再重建；
- 不再写入任何旧声学能力数字（不删除原始数据，原文仅由 quarantine 备份额外保留）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402

BLOCK_RE = re.compile(r"\s*<!-- ABILITY_START -->.*?<!-- ABILITY_END -->\s*", re.S)


def main() -> int:
    # 先确保所有隔离旧声学页是严格 STUB；已被写回旧内容的会备份并恢复 STUB。
    legacy.main()
    live = ROOT / "live.html"
    if live.exists():
        old = live.read_text(encoding="utf-8")
        new = BLOCK_RE.sub("\n", old)
        if new != old:
            live.write_text(new, encoding="utf-8")
            print("已移除 live.html 旧 ABILITY_START/END 旧声学能力区块；不再注入")
        else:
            print("live.html 无旧 ABILITY 区块；不注入旧声学能力数字")
    print("inject_ability_blocks: 旧声学能力块注入已废弃；严格 quarantine/只读边界保持")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
