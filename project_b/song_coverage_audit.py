#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""song_coverage_audit.py —— 按「歌曲」核对一到六巡的音频覆盖

判定顺序（每一步都为真才跳过后面）：
  1 单曲命中：文件名/标题包含该曲目名（含去括号、大小写不敏感）
  2 串烧/组曲：歌单里用 + ＋ & 、 / 连接的，同一文件命中 ≥1 个分曲即算
     （用户口径：Westway+Wellerman、云一定知道+如果云知道 这类是连着唱的）
  3 只写「串烧」的投稿：该场存在含「串烧/组曲」的文件即算
  4 整场覆盖：该场存在**时长 ≥40 分钟**的文件（只认时长，不认名字）
  5 半场覆盖：该场最长文件在 20–40 分钟之间
  6 都不满足 → 缺口

嘉宾曲目（备注含「嘉宾」）不计入。

输出：data/song_coverage_status.json
"""
from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
XLSX = Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx")
AUD_DIRS = [Path(r"E:\wx\王晰巡演_最优音频"),
            Path(r"E:\wx\论文素材_王晰作传\现场录音-小卡带"),
            Path(r"E:\wx\论文素材_王晰作传\音域分析\场次音频")]
TOURS = ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会")
FULL_WORDS = ("全场", "整场", "完整", "全程")
MEDLEY_WORDS = ("串烧", "组曲", "串烧版", "medley")
DUR_CACHE = ROOT / "temp" / "audio_dur_cache.json"
FFPROBE = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffprobe.exe")


def norm(s: str) -> str:
    return re.sub(r"[\s，,。、··\-—_（）()《》「」【】+＋&/？！!?]+", "", str(s or "")).lower()


def no_paren(s: str) -> str:
    return norm(re.sub(r"[（(].*?[)）]", "", str(s or "")))


def components(song: str):
    parts = [x for x in re.split(r"[+＋&、/｜|]", str(song or "")) if x.strip()]
    out = []
    for p in parts:
        out.append(no_paren(p))
        out.append(norm(p))
    return [x for x in dict.fromkeys(out) if x]


def dur_of(path) -> float:
    key = str(path)
    try:
        size = Path(path).stat().st_size
    except Exception:
        return 0.0
    try:
        cache = json.loads(DUR_CACHE.read_text(encoding="utf-8")) if DUR_CACHE.exists() else {}
    except Exception:
        cache = {}
    rec = cache.get(key)
    if isinstance(rec, dict) and rec.get("size") == size and (rec.get("dur") or 0) > 0:
        return float(rec["dur"])
    d = 0.0
    try:
        r = subprocess.run([str(FFPROBE), "-v", "quiet", "-show_format", "-of", "json", key],
                           capture_output=True, text=True, timeout=120)
        d = float((json.loads(r.stdout or "{}").get("format") or {}).get("duration") or 0)
    except Exception:
        d = 0.0
    cache[key] = {"dur": round(d, 1), "size": size}
    try:
        DUR_CACHE.parent.mkdir(parents=True, exist_ok=True)
        DUR_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return d


def load_songs():
    from openpyxl import load_workbook
    wb = load_workbook(XLSX, read_only=True, data_only=True)
    ws = wb["合并长表"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c or "") for c in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows[1:]:
        tour_raw = str(r[idx["巡次"]] or "")
        if "签唱会" in tour_raw or "分享会" in tour_raw:
            tour = "签唱会"
        else:
            tour = next((t for t in TOURS if tour_raw.startswith(t)), "")
        if not tour:
            continue
        out.append({"tour": tour,
                    "date": re.sub(r"\D", "", str(r[idx["日期"]] or ""))[:8],
                    "city": str(r[idx["场次"]] or ""),
                    "no": r[idx["场次内序号"]],
                    "song": str(r[idx["曲目"]] or "").strip(),
                    "note": str(r[idx["备注"]] or ""),
                    "norm_song": str(r[idx["数据层归一名"]] or r[idx["曲目"]] or "").strip()})
    return out


def scan_files():
    out = []
    for root in AUD_DIRS:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in (".flac", ".wav", ".m4a", ".mp3", ".mp4"):
                continue
            if "htdemucs" in str(p) or "input_ascii" in p.name:
                continue
            rel = str(p.relative_to(root))
            m = re.search(r"(20\d{2})(\d{2})(\d{2})", rel + " " + p.name)
            try:
                size_mb = round(p.stat().st_size / 1048576, 1)
            except Exception:
                size_mb = 0.0
            out.append({"path": p, "rel": rel, "date8": m.group(0) if m else "",
                        "text": p.stem, "dur": dur_of(p), "size_mb": size_mb})
    return out


def main():
    songs_all = load_songs()
    songs = [s for s in songs_all if "嘉宾" not in s["note"]]
    print(f"排除嘉宾曲目 {len(songs_all) - len(songs)} 首（备注含「嘉宾」，不要求下载）")
    # 长表已标「疑似未唱」的：不再算缺口，单独统计（2026-11-29 用户确认）
    suspect = [s for s in songs if "疑似未唱" in s["note"]]
    songs = [s for s in songs if "疑似未唱" not in s["note"]]
    if suspect:
        print(f"长表已标「疑似未唱」{len(suspect)} 首（不再算缺口）")

    files = scan_files()
    by_date = defaultdict(list)
    for f in files:
        if f["date8"]:
            by_date[f["date8"]].append(f)

    detail = []
    for s in songs:
        fs = by_date.get(s["date"], [])
        song_n = norm(s["song"])
        song_np = no_paren(s["song"])
        parts = components(s["song"])
        hit_kind, hit_file = "", ""

        # 1 单曲
        for f in fs:
            t = norm(f["text"])
            if (song_n and song_n in t) or (len(song_np) >= 2 and song_np in t and song_np != song_n):
                hit_kind, hit_file = "per_song", f["rel"]
                break
        # 2 串烧分曲（≥1 个分曲命中即可）
        if not hit_kind and len(parts) >= 2:
            for f in fs:
                t = norm(f["text"])
                if any(p in t for p in parts):
                    hit_kind, hit_file = "per_song", f["rel"]
                    break
        # 3 只写「串烧」的投稿
        if not hit_kind and len(parts) >= 2:
            for f in fs:
                if any(w in f["text"] for w in MEDLEY_WORDS):
                    hit_kind, hit_file = "per_song", f["rel"]
                    break
        # 4/5 整场/半场（只认时长）
        if not hit_kind:
            # 点歌/串场/talk 只是片段，不能当作「整场/半场」覆盖全部曲目
            SEG = ("点歌", "talk", "串场", "合影", "清唱")
            fs_full = [f for f in fs if not any(k in f["text"].lower() for k in SEG)]
            dur_max = max([(f.get("dur") or 0) for f in fs_full], default=0)
            if dur_max >= 2400:
                hit_kind = "full_show"
                hit_file = next((f["rel"] for f in fs_full if (f.get("dur") or 0) >= 2400), "")
            elif 1200 <= dur_max < 2400:
                hit_kind = "half_show"
                hit_file = next((f["rel"] for f in fs_full if (f.get("dur") or 0) >= 1200), "")

        detail.append({**s, "cover": hit_kind or "none", "file": hit_file})

    stat = defaultdict(lambda: defaultdict(int))
    for d in detail:
        stat[d["tour"]][d["cover"]] += 1
    print("巡次   曲目数   单曲   半场   整场   缺口")
    for t in TOURS:
        st = stat[t]
        n = sum(st.values())
        if not n:
            continue
        print(f"{t:6} {n:6} {st.get('per_song',0):6} {st.get('half_show',0):6} "
              f"{st.get('full_show',0):6} {st.get('none',0):6}")

    missing = [d for d in detail if d["cover"] == "none"]
    (DATA / "song_coverage_status.json").write_text(json.dumps(
        {"summary": {t: dict(stat[t]) for t in TOURS}, "missing_count": len(missing),
         "suspect_count": len(suspect),
         "suspect": [{"tour": s["tour"], "date": s["date"], "city": s["city"], "song": s["song"]} for s in suspect],
         "missing": [{"tour": m["tour"], "date": m["date"], "city": m["city"],
                      "song": m["song"], "no": m["no"], "note": m["note"]} for m in missing]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n真实缺口 {len(missing)} 首")
    for m in missing[:20]:
        print(f"  {m['tour']} {m['date']} {m['city']} #{m['no']} {m['song']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
