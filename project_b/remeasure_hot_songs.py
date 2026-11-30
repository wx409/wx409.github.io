#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""remeasure_hot_songs.py —— 热门曲全域补测（把「每年都有点」这件事做实）

选歌依据（都要有数据）：
  1 QQ 收听指数：data/songs_meta.json 的 peak / mean30（有值才算）
  2 巡演唱得多：同文件的 show_count
  3 用户点名：让她降落、多听有益 必选
综合分 = 0.5*z(peak) + 0.3*z(mean30) + 0.2*z(show_count)

对每首入选曲：把库里**所有年份、所有来源**的该曲文件都找出来（每年最多 MAX_PER_YEAR 个），
对尚未测量的文件跑「90 秒中段 → demucs → Praat/YIN」，结果追加到 data/quality_batch.jsonl。

用法：
  python -X utf8 project_b/remeasure_hot_songs.py --dry-run
  python -X utf8 project_b/remeasure_hot_songs.py --top 12 --max-per-year 3
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "project_b"))

from audio_baseline_batch import measure, excerpt  # noqa: E402
from quality_filter import base_song  # noqa: E402

DATA = ROOT / "data"
AUD = Path(r"E:\wx\王晰巡演_最优音频")
OUT = DATA / "quality_batch.jsonl"
DONE = DATA / "quality_hot_done.jsonl"
MUST = ["让她降落", "多听有益"]


def norm(s: str) -> str:
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/？！!?_.]+", "", str(s or "")).lower()


def z(vals):
    xs = [v for v in vals if isinstance(v, (int, float))]
    if len(xs) < 2:
        return lambda v: 0.0
    m, sd = statistics.mean(xs), statistics.pstdev(xs) or 1.0
    return lambda v: ((v - m) / sd) if isinstance(v, (int, float)) else 0.0


def load_candidates(top: int):
    d = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8"))
    songs = d["songs"]
    rows = []
    for key, v in songs.items():
        name = v.get("name") or key
        peak = v.get("peak")
        mean30 = v.get("mean30")
        shows = v.get("show_count") or 0
        rows.append({"name": name, "peak": peak, "mean30": mean30, "shows": shows})
    zp = z([r["peak"] for r in rows])
    zm = z([r["mean30"] for r in rows])
    zs = z([r["shows"] for r in rows])
    for r in rows:
        r["score"] = 0.5 * zp(r["peak"]) + 0.3 * zm(r["mean30"]) + 0.2 * zs(r["shows"])
    rows.sort(key=lambda r: -r["score"])
    picked = [r for r in rows if r["name"] in MUST]
    for r in rows:
        if len(picked) >= top:
            break
        if r["name"] in {p["name"] for p in picked}:
            continue
        # 只收「他真唱过」的：场次 ≥5；指数为空的按场次排
        if (r["shows"] or 0) < 5:
            continue
        picked.append(r)
    return picked


INCLUDE_NONTOUR = False


def library_files(song: str):
    out = []
    for p in AUD.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".flac", ".wav", ".m4a", ".mp3"):
            continue
        if "未知" in str(p) or "未标注" in str(p):
            continue
        if not INCLUDE_NONTOUR and "_非巡演" in str(p):
            continue
        stem = re.sub(r"^\[[^\]]+\]", "", p.stem)
        stem = re.sub(r"^\d+[\.\s、_]*", "", stem)
        keys = {norm(song), norm(base_song(song))}
        stem_n = norm(stem)
        if any(k and k in stem_n for k in keys):
            out.append(p)
    return out


def place_of(p: Path):
    """从路径解析 (巡次, 日期8, 城市)。"""
    parts = p.parts
    tour = date8 = city = ""
    for x in parts:
        if x in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会"):
            tour = x
        if x == "_非巡演":
            tour = "非巡演"
        m = re.match(r"(20\d{2})(\d{2})(\d{2})_(.+)$", x)
        if m:
            date8 = m.group(0)[:8]
            city = m.group(4)
    return tour, date8, city


def year_of(p: Path) -> str:
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", str(p))
    return m.group(1) if m else ""


def main():
    global INCLUDE_NONTOUR
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--max-per-year", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--include-nontour", action="store_true")
    args = ap.parse_args()

    cand = load_candidates(args.top * 4)  # 先多取，再按「年份跨度」筛
    # 库内文件索引（一次扫描）
    lib = defaultdict(list)
    for p in AUD.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".flac", ".wav", ".m4a", ".mp3"):
            continue
        if "未知" in str(p) or "未标注" in str(p):
            continue
        if not INCLUDE_NONTOUR and "_非巡演" in str(p):
            continue
        stem = re.sub(r"^\[[^\]]+\]", "", p.stem)
        stem = re.sub(r"^\d+[\.\s、_]*", "", stem)
        lib[norm(base_song(stem))].append(p)

    scored = []
    for r in cand:
        files = lib.get(norm(base_song(r["name"])), [])
        years = sorted({year_of(p) for p in files if year_of(p)})
        r["files"] = files
        r["years"] = years
        r["breadth"] = len(years)
        scored.append(r)
    # 排序：年份跨度优先，其次场次
    scored.sort(key=lambda r: (-r["breadth"], -(r["shows"] or 0)))
    INCLUDE_NONTOUR = bool(args.include_nontour)
    picked = [r for r in scored if r["name"] in MUST]
    for r in scored:
        if len(picked) >= args.top:
            break
        if r["name"] in {x["name"] for x in picked}:
            continue
        if r["breadth"] < 3:
            continue
        picked.append(r)

    measured = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                measured.add(json.loads(line).get("path"))
            except Exception:
                pass
    done = set()
    if DONE.exists():
        for line in DONE.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["path"])
            except Exception:
                pass

    queue = []
    for r in picked:
        files = library_files(r["name"])
        by_year = defaultdict(list)
        for p in files:
            y = year_of(p) or "未知"
            by_year[y].append(p)
        picked_files = []
        for y, ps in sorted(by_year.items()):
            picked_files += sorted(ps)[: args.max_per_year]
        print(f"  {r['name'][:16]:18} 库内 {len(files)} 个文件，按年取 {len(picked_files)} 个"
              f"（年份 {sorted(by_year)}）")
        for p in picked_files:
            if str(p) in done or str(p) in measured:
                continue
            queue.append({"path": p, "song": r["name"]})

    if args.limit:
        queue = queue[: args.limit]
    print(f"\n待补测 {len(queue)} 个文件")
    if args.dry_run or not queue:
        return 0

    import torch
    import soundfile as sf
    from demucs.pretrained import get_model
    from demucs.apply import apply_model

    model = get_model("htdemucs"); model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    with tempfile.TemporaryDirectory(prefix="hot_") as td:
        tmp = Path(td)
        for i, q in enumerate(queue, 1):
            src = q["path"]
            ex = tmp / "ex.wav"
            if not excerpt(src, ex, 90):
                continue
            try:
                data, sr = sf.read(str(ex), dtype="float32", always_2d=True)
                wav = torch.from_numpy(data.T).to(device)
                with torch.no_grad():
                    stems = apply_model(model, wav[None], device=device, split=True, overlap=0.1)[0]
                voc = stems[model.sources.index("vocals")].cpu().numpy().T
                vp = tmp / "vocals.wav"
                sf.write(str(vp), voc, sr, subtype="PCM_16")
                m = measure(vp)
            except Exception as e:
                print(f"[{i}/{len(queue)}] 失败 {src.name[:30]}: {e}", flush=True)
                continue
            tour, d8, city = place_of(src)
            rec = {"path": str(src), "tour": tour, "date": d8,
                   "city": city, "song": q["song"], "tier": "S", "src": "热门曲补测", **m}
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with DONE.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"path": str(src)}, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(queue)}] {q['song'][:12]:14} {src.name[:34]:36} HNR {m.get('hnr_db')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())