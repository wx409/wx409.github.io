#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""声学数据刷新链（严格限用版）：仅刷新数据，不向旧声学页注入读数/监视块。

严格边界：
- `voice.html` 等已隔离旧声学页只能是 quarantine STUB（noindex + 跳转 acoustic-v1）；
- 本脚本不再生成/更新 VOICE_LIVE「最低音 Top10」、旧 B1 计数、voiceStatus 状态条或旧读数通知；
- 若发现已隔离页被旧生成器写回旧内容，立即调用 quarantine 守卫恢复严格 STUB（原文仅备份到 temp，不删除原始声学数据）。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def run(script: str) -> int:
    r = subprocess.run([PY, "-X", "utf8", str(ROOT / "project_b" / script)], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    tail = (r.stdout or "").strip().splitlines()[-3:]
    for t in tail:
        print("  " + t[:160])
    if r.returncode != 0:
        print("  [FAIL] " + (r.stderr or "")[-200:])
    return r.returncode


def main() -> int:
    print("1) 刷新声学汇总")
    r1 = run("build_vocal_longtable.py")
    print("2) 生成数据源状态")
    r2 = run("build_voice_status.py")
    print("3) 严格隔离守卫（不向 voice.html 注入旧读数/不改 robots）")
    import quarantine_legacy_acoustic_pages as legacy
    stub = legacy.STUB.format()
    voice = ROOT / "voice.html"
    cur = voice.read_text(encoding="utf-8") if voice.exists() else ""
    if cur != stub:
        legacy.main()
        print("  voice.html 已恢复严格 quarantine STUB（旧读数监视块/状态条不保留）")
    else:
        print("  voice.html 保持严格 quarantine STUB")
    return 0 if (r1 == 0 and r2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
