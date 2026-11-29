#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""studio_baseline_batch.py —— 录音室 OST/单曲补测（313 条）

与现场批次同一口径（90 秒中段 → demucs → Praat + YIN），但：
  - 若该曲已有分离轨（分离_专辑/<曲>/htdemucs/input_ascii/vocals.wav），**直接测 stems，不再分离**
  - 否则截取中段分离

队列来源：
  E:\\...\\音域分析\\专辑音频\\**        （242）
  E:\\...\\音域分析\\网易云补_单曲\\**   （63）
  E:\\...\\音域分析\\qqmusic下载\\**     （8）

输出：data/quality_studio.jsonl（断点续跑用 data/quality_studio_done.jsonl）
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np  # noqa: E402

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "project_b"))

try:
    from lib import paths as LP
    FFMPEG, FFPROBE = LP.FFMPEG, LP.FFPROBE
    ANALYSIS = LP.ANALYSIS
except Exception:
    FFMPEG = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe")
    FFPROBE = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffprobe.exe")
    ANALYSIS = Path(r"E:\wx\论文素材_王晰作传\音域分析")

DATA = ROOT / "data"
OUT = DATA / "quality_studio.jsonl"
DONE = DATA / "quality_studio_done.jsonl"

from audio_baseline_batch import measure, excerpt, VM  # noqa: E402

SRC_DIRS = [ANALYSIS / "专辑音频", ANALYSIS / "网易云补_单曲", ANALYSIS / "qqmusic下载"]


def norm(s):
    return re.sub(r"[\s_\-，,。、（）()【】\[\]]+", "", str(s)).lower()


def stem_index():
    idx = {}
    for p in ANALYSIS.rglob("vocals.wav"):
        rel = p.relative_to(ANALYSIS)
        if len(rel.parts) >= 4:
            idx.setdefault(norm(rel.parts[-4]), p)
    return idx


def build_queue():
    q = []
    for d in SRC_DIRS:
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() in (".flac", ".wav", ".mp3", ".m4a"):
                q.append(p)
    return sorted(q)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    stems = stem_index()
    queue = build_queue()
    done = set()
    if DONE.exists():
        for line in DONE.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["path"])
            except Exception:
                pass
    todo = [p for p in queue if str(p) not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"录音室队列 {len(queue)}，已完成 {len(done)}，本轮 {len(todo)}", flush=True)
    if not todo:
        return 0

    import torch
    import soundfile as sf
    from demucs.pretrained import get_model
    from demucs.apply import apply_model

    model = get_model("htdemucs"); model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    with tempfile.TemporaryDirectory(prefix="studio_") as td:
        tmp = Path(td)
        for i, src in enumerate(todo, 1):
            voc = stems.get(norm(src.stem))
            try:
                if voc and voc.exists():
                    m = measure(voc)
                    used = "stem"
                else:
                    ex = tmp / "ex.wav"
                    if not excerpt(src, ex, 90):
                        continue
                    data, sr = sf.read(str(ex), dtype="float32", always_2d=True)
                    wav = torch.from_numpy(data.T).to(device)
                    with torch.no_grad():
                        stems_out = apply_model(model, wav[None], device=device, split=True, overlap=0.1)[0]
                    names = model.sources
                    v = stems_out[names.index("vocals")].cpu().numpy().T
                    vpath = tmp / "vocals.wav"
                    sf.write(str(vpath), v, sr, subtype="PCM_16")
                    m = measure(vpath)
                    used = "separated"
            except Exception as e:
                print(f"[{i}/{len(todo)}] 失败 {src.name[:30]}: {e}", flush=True)
                continue
            rec = {"path": str(src), "song": src.stem, "tier": "studio", "used": used, **m}
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with DONE.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"path": str(src)}, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(todo)}] {src.stem[:26]:28} {used:9} HNR {m.get('hnr_db')} dB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
