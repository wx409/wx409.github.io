#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""separate_and_measure.py —— 新素材端到端：demucs 分离 → Praat 音质指标

用途：新收进「最优音频」的素材（S 级小卡带/自录/中控台）还没分离过，
      本脚本对指定文件跑 htdemucs（GPU），再对 vocals 轨算指标。

用法：
  python -X utf8 project_b/separate_and_measure.py --files "a.wav" "b.flac" --out data/quality_new.json
  python -X utf8 project_b/separate_and_measure.py --dir "E:\\...\\六巡\\20260823_广州" --limit 3
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "project_b"))
from vocal_quality import analyze  # noqa: E402

PY = sys.executable


def separate(src: Path, workdir: Path) -> Path | None:
    cmd = [PY, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs",
           "-o", str(workdir), str(src)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("  demucs 失败:", (r.stderr or "")[-200:], flush=True)
        return None
    stem = workdir / "htdemucs" / src.stem / "vocals.wav"
    return stem if stem.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--dir", default="")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "data" / "quality_new.json"))
    args = ap.parse_args()

    files = [Path(f) for f in args.files]
    if args.dir:
        d = Path(args.dir)
        files += sorted([p for p in d.glob("*") if p.suffix.lower() in (".flac", ".wav")])[: args.limit]
    if not files:
        print("没有输入"); return 1

    rows = []
    with tempfile.TemporaryDirectory(prefix="demucs_") as td:
        work = Path(td)
        for src in files:
            print(f"分离 {src.name[:50]} …", flush=True)
            stem = separate(src, work)
            if not stem:
                continue
            try:
                m = analyze(stem)
            except Exception as e:
                print("  指标失败", e); continue
            rows.append({"file": src.name, "src": str(src), "vocals": str(stem), **m})
            print(f"  HNR {m.get('hnr_db')} dB | F0 {m.get('f0_median')} | F1 {m.get('f1_med')} F2 {m.get('f2_med')}", flush=True)

    if rows:
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n写出 {args.out}（{len(rows)} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
