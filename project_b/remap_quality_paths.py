#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""remap_quality_paths.py —— 文件被移动后，修正音质测量数据里的路径

背景：quality_batch.jsonl / quality_studio.jsonl 记的是绝对路径；
      归位整理（resolve_unknown_dirs.py）把文件搬家后，旧路径失效，
      清洗层会把它们当成「文件已移出」而剔除，导致统计凭空变少。

做法：按「文件名」在全库建立 → 新路径 的映射；对失效路径逐条改写。
      只看文件名，不猜内容，找不到就保留原样（统计时会被剔除，属于真实缺失）。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
AUD = Path(r"E:\wx\王晰巡演_最优音频")


def main():
    # 文件名 -> 新路径（同名的取第一个，取不到再说）
    index = {}
    for p in AUD.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".flac", ".wav", ".m4a", ".mp3"):
            index.setdefault(p.name, str(p))
    fixed = missing = 0
    for name in ("quality_batch.jsonl", "quality_studio.jsonl"):
        path = DATA / name
        if not path.exists():
            continue
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            old = str(r.get("path") or "")
            if old and not Path(old).exists():
                new = index.get(Path(old).name)
                if new:
                    r["path"] = new
                    fixed += 1
                else:
                    missing += 1
            out.append(json.dumps(r, ensure_ascii=False))
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"修正路径 {fixed} 条；找不到对应文件 {missing} 条")


if __name__ == "__main__":
    raise SystemExit(main())
