#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audio_baseline_batch.py —— 全量音质基线批处理（现场素材，两套引擎）

设计要点：
  1 **截取 90 秒中段**再分离：F0/HNR/共振峰是统计量，90 秒足够，成本降到 1/3–1/4
  2 demucs 模型**只加载一次**（离线缓存），逐条分离，避免每条重启加载
  3 同时算两套 F0：YIN（现有权威口径）+ Praat 自相关（复核），并算 HNR/jitter/shimmer/F1-F3
  4 断点续跑：已完成条目记在 data/quality_batch_done.jsonl，重跑自动跳过
  5 队列默认 S 级（小卡带/自录/中控台），可加 --include-b站

用法：
  python -X utf8 project_b/audio_baseline_batch.py --limit 40            # 试跑
  python -X utf8 project_b/audio_baseline_batch.py --limit 0 --tiers S   # 全量 S 级
  python -X utf8 project_b/audio_baseline_batch.py --limit 0 --tiers S,B # S + B站
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import numpy as np  # noqa: E402

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "project_b"))

try:
    from lib import paths as LP
except Exception:
    LP = None

FFMPEG = LP.FFMPEG if LP else Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe")
XLSX = LP.BEST_XLSX if LP else ROOT / "data" / "最优音频清单.xlsx"
DONE = ROOT / "data" / "quality_batch_done.jsonl"
OUT = ROOT / "data" / "quality_batch.jsonl"

import importlib.util  # noqa: E402


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


VM = load_mod("vocal_metrics", r"E:\wx\论文素材_王晰作传\音域分析\vocal_metrics.py")
import parselmouth  # noqa: E402
from parselmouth.praat import call  # noqa: E402


def tier_of(src: str, level: str) -> str:
    s = str(src or "")
    if s.startswith("小卡带"):
        return "S"
    if s.startswith("自录") or "中控" in s:
        return "S"
    if "官方直传" in s:
        return "C"
    if s.startswith("B站") or s.startswith("微博"):
        return "B"
    return "B"


def build_queue(tiers: set[str], dedupe_by_song: bool):
    from openpyxl import load_workbook
    wb = load_workbook(XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    best = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        note = str(r[idx["备注"]] or "") if "备注" in idx else ""
        if "已删除" in note:
            continue
        p = Path(str(r[idx["目标路径"]] or ""))
        if not p.exists():
            continue
        t = tier_of(str(r[idx["来源"]] or ""), str(r[idx["级别"]] or ""))
        if t not in tiers:
            continue
        song = re.sub(r"^\[[^\]]+\]", "", p.stem)
        key = (str(r[idx["日期"]] or ""), str(r[idx["城市"]] or ""), song) if dedupe_by_song else str(p)
        rank = {"S": 3, "B": 2, "C": 1}.get(t, 0)
        if key not in best or rank > best[key]["rank"]:
            best[key] = {"path": p, "tour": str(r[idx["巡次"]] or ""),
                         "date": str(r[idx["日期"]] or ""), "city": str(r[idx["城市"]] or ""),
                         "song": song, "tier": t, "rank": rank,
                         "src": str(r[idx["来源"]] or "")}
    return sorted(best.values(), key=lambda x: (x["date"], x["song"]))


def done_set():
    s = set()
    if DONE.exists():
        for line in DONE.read_text(encoding="utf-8").splitlines():
            try:
                s.add(json.loads(line)["path"])
            except Exception:
                pass
    return s


def excerpt(src: Path, dst: Path, seconds=90):
    """取中段 90 秒，转 44.1k 立体声 wav。"""
    import subprocess as sp
    probe = sp.run([str(LP.FFPROBE if LP else r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffprobe.exe"),
                    "-v", "quiet", "-show_format", "-of", "json", str(src)],
                   capture_output=True, text=True)
    try:
        dur = float(json.loads(probe.stdout or "{}")["format"]["duration"])
    except Exception:
        dur = 0.0
    start = max(0.0, dur / 2 - seconds / 2)
    r = sp.run([str(FFMPEG), "-y", "-loglevel", "error", "-ss", f"{start:.1f}", "-t", str(seconds),
                "-i", str(src), "-vn", "-ar", "44100", "-ac", "2", str(dst)], capture_output=True)
    return r.returncode == 0


def measure(vocals: Path) -> dict:
    snd = parselmouth.Sound(str(vocals))
    rec = {"dur_s": round(snd.duration, 1)}
    p = snd.to_pitch(time_step=0.01, pitch_floor=55, pitch_ceiling=500)
    f0 = p.selected_array["frequency"]
    f0 = f0[f0 > 0]
    if f0.size:
        rec["praat_f0_median"] = round(float(np.median(f0)), 1)
        rec["praat_f0_p2"] = round(float(np.percentile(f0, 2)), 1)
    try:
        h = snd.to_harmonicity_cc(minimum_pitch=55.0, time_step=0.01)
        v = h.values[h.values > -200]
        rec["hnr_db"] = round(float(np.median(v)), 2) if v.size else None
    except Exception:
        rec["hnr_db"] = None
    try:
        pp = call(snd, "To PointProcess (periodic, cc)", 55, 500)
        rec["jitter_local"] = round(float(call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3)), 5)
        rec["shimmer_local"] = round(float(call([snd, pp], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6)), 5)
    except Exception:
        rec["jitter_local"] = rec["shimmer_local"] = None
    try:
        fm = snd.to_formant_burg(max_number_of_formants=5, maximum_formant=5000, time_step=0.01)
        vals = {1: [], 2: [], 3: []}
        for t in np.arange(0.1, snd.duration - 0.1, 0.05):
            for k in vals:
                x = fm.get_value_at_time(k, t)
                if x and x == x:
                    vals[k].append(x)
        for k, key in ((1, "f1"), (2, "f2"), (3, "f3")):
            rec[f"{key}_med"] = round(float(np.median(vals[k])), 1) if vals[k] else None
    except Exception:
        rec.update(f1_med=None, f2_med=None, f3_med=None)
    try:
        y = VM.load_audio(str(vocals), sr=22050)
        yin = VM.yin_f0(y[0], y[1], fmin=55.0, fmax=1100.0, frame=2048, hop=512)
        yf = np.asarray(yin["f0"]) if isinstance(yin, dict) else np.asarray(yin)
        yf = yf[np.isfinite(yf) & (yf > 0)]
        if yf.size:
            rec["yin_f0_median"] = round(float(np.median(yf)), 1)
            rec["yin_f0_p2"] = round(float(np.percentile(yf, 2)), 1)
    except Exception:
        pass
    x = snd.values
    x = x.mean(axis=0) if x.ndim > 1 else x
    rms = float(np.sqrt(np.mean(np.square(x)))) if x.size else 0.0
    rec["rms_dbfs"] = round(20 * np.log10(rms + 1e-12), 2)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--tiers", default="S")
    ap.add_argument("--seconds", type=int, default=90)
    args = ap.parse_args()
    tiers = {x.strip().upper() for x in args.tiers.split(",") if x.strip()}

    queue = build_queue(tiers, dedupe_by_song=True)
    done = done_set()
    todo = [q for q in queue if str(q["path"]) not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"队列 {len(queue)}，已完成 {len(done)}，本轮 {len(todo)}", flush=True)
    if not todo:
        return 0

    import torch
    import soundfile as sf
    from demucs.pretrained import get_model
    from demucs.apply import apply_model

    model = get_model("htdemucs")
    model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    print(f"demucs 已加载（{device}）", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="baseline_") as td:
        tmp = Path(td)
        for i, q in enumerate(todo, 1):
            src = Path(q["path"])
            ex = tmp / "ex.wav"
            if not excerpt(src, ex, args.seconds):
                print(f"[{i}/{len(todo)}] 截取失败 {src.name[:40]}", flush=True)
                continue
            try:
                data, sr = sf.read(str(ex), dtype="float32", always_2d=True)
                wav = torch.from_numpy(data.T).to(device)
                with torch.no_grad():
                    stems = apply_model(model, wav[None], device=device, split=True, overlap=0.1)[0]
                names = model.sources
                voc = stems[names.index("vocals")].cpu()
                out = tmp / "vocals.wav"
                sf.write(str(out), voc.numpy().T, sr, subtype="PCM_16")
                m = measure(out)
            except Exception as e:
                print(f"[{i}/{len(todo)}] 失败 {src.name[:30]}: {e}", flush=True)
                continue
            rec = {"path": str(src), "tour": q["tour"], "date": q["date"], "city": q["city"],
                   "song": q["song"], "tier": q["tier"], "src": q["src"], **m}
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with DONE.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"path": str(src)}, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(todo)}] {q['date'][:8]} {q['city']} {q['song'][:12]:14} "
                  f"HNR {m.get('hnr_db')} dB  F0 {m.get('praat_f0_median')} (YIN {m.get('yin_f0_median')})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
