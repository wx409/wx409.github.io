# -*- coding: utf-8 -*-
"""apply_sub_b1_marks.py —— 低音带读数（<61.0Hz）与 A#1 58.2 作废标记

裁定（2026-12-13）：
  · 58.2Hz（A#1）系 1/3 次谐波（58.2×3≈F3），作废；不进统计、不进引用句。
  · sub_b1_exclusions 的 12 条低音带读数，源记录也加 `low_status`。
  · `人耳确认` 只描述“听见了低音”，不描述“音高数值可信”。

本脚本只加标记与重算受影响汇总，不删记录。
"""
from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
LOW_BAND = 61.0


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p: Path, obj) -> None:
    # 这三个文件原有格式是 indent=1；保持格式，避免自动部署产生几十万行格式化 diff
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def bv_of(tag: str) -> str:
    m = BV_RE.search(str(tag or ""))
    return m.group(0) if m else ""


def status_for(low: float) -> tuple[str, str]:
    if abs(float(low) - 58.2) < 0.06:
        return "invalid", "58.2×3≈174.6Hz（F3）1/3 次谐波；A#1 读数作废，不进统计/引用句"
    return "sub_b1", "最低稳定音 <61.0Hz；低音带读数，不进汇总/统计/引用句"


def match(item: dict, low, bv: str, tag: str, date: str) -> bool:
    if low is None:
        return False
    ilow = float(item.get("low_hz") or 0)
    idate = str(item.get("date") or "")
    itag = str(item.get("tag") or "")
    ibv = bv_of(itag)
    if ibv and bv and ibv == bv:
        return True
    if itag and tag and (
        itag == tag
        or (len(itag) >= 8 and itag in tag)
        or (len(tag) >= 8 and tag in itag)
    ):
        return True
    if abs(float(low) - ilow) < 0.06 and (not idate or not date or idate == date):
        return True
    return False


def main() -> int:
    ex = load(DATA / "sub_b1_exclusions.json", {})
    items = ex.get("items") or []
    print(f"sub_b1 条目 {len(items)}")

    # 1) vocal_measurements
    vm = load(DATA / "vocal_measurements.json", {})
    counts = {"invalid": 0, "sub_b1": 0}
    for r in vm.get("rows", []):
        for k in ("low_status", "low_status_reason", "low_status_source"):
            r.pop(k, None)
        m = r.get("metrics") or {}
        low = m.get("low_hz")
        if low is None:
            continue
        st, reason = None, ""
        for it in items:
            if match(it, low, str(r.get("source_ref") or ""), str(r.get("version") or r.get("id") or ""), str(r.get("date") or "")):
                st, reason = status_for(float(low))
                break
        if st is None and float(low) < LOW_BAND:
            st, reason = status_for(float(low))
        if st:
            r["low_status"] = st
            r["low_status_reason"] = reason
            r["low_status_source"] = "sub_b1_exclusions.json" if st == "invalid" else "rule:<61.0Hz"
            counts[st] += 1
    vm.setdefault("counts", {})["by_low_status"] = counts
    save(DATA / "vocal_measurements.json", vm)
    print("vocal_measurements low_status:", counts)

    # 2) live_versions：标记 + 重算每首聚合（排除 invalid/sub_b1）
    lv = load(DATA / "live_versions.json", {})
    for song in lv.get("songs", []):
        for v in song.get("versions", []):
            for k in ("low_status", "low_status_reason", "low_status_source"):
                v.pop(k, None)
            low = v.get("low_hz")
            if low is None:
                continue
            st, reason = None, ""
            for it in items:
                if match(it, low, str(v.get("bv") or ""), str(v.get("tag") or ""), str(v.get("date") or "")):
                    st, reason = status_for(float(low))
                    break
            if st is None and float(low) < LOW_BAND:
                st, reason = status_for(float(low))
            if st:
                v["low_status"] = st
                v["low_status_reason"] = reason
                v["low_status_source"] = "sub_b1_exclusions.json" if st == "invalid" else "rule:<61.0Hz"
        valid = [v for v in song.get("versions", [])
                 if v.get("state") == "ok" and v.get("low_hz") is not None
                 and float(v["low_hz"]) >= LOW_BAND
                 and v.get("low_status") not in ("invalid", "sub_b1")]
        song["n_valid_versions"] = len(valid)
        if valid:
            lows = [float(v["low_hz"]) for v in valid]
            song["low_min"] = round(min(lows), 1)
            song["low_max"] = round(max(lows), 1)
            song["low_median"] = round(statistics.median(lows), 1)
            song["low_range_semitones"] = round(12 * math.log2(max(lows) / min(lows)), 2) if len(lows) >= 2 and min(lows) > 0 else None
            studio = (song.get("studio") or {}).get("hz")
            song["vs_studio_semitones"] = round(12 * math.log2(statistics.median(lows) / float(studio)), 2) if studio else None
        else:
            song["low_min"] = song["low_max"] = song["low_median"] = None
            song["low_range_semitones"] = song["vs_studio_semitones"] = None
    save(DATA / "live_versions.json", lv)
    print("live_versions: 已重算有效版本聚合")

    # 3) archive_stage_tour：标记 rows / pairs；summary.lowest 取有效最低
    at = load(DATA / "archive_stage_tour.json", {})
    for r in at.get("rows", []):
        for k in ("low_status", "low_status_reason", "low_status_source"):
            r.pop(k, None)
        low = r.get("low_hz")
        if low is None:
            continue
        st, reason = None, ""
        for it in items:
            if match(it, low, str(r.get("bv") or ""), str(r.get("tag") or ""), str(r.get("date") or "")):
                st, reason = status_for(float(low))
                break
        if st is None and float(low) < LOW_BAND:
            st, reason = status_for(float(low))
        if st:
            r["low_status"] = st
            r["low_status_reason"] = reason
            r["low_status_source"] = "sub_b1_exclusions.json" if st == "invalid" else "rule:<61.0Hz"
    for p in at.get("live_vs_studio_pairs", []):
        for k in ("live_status", "live_status_reason"):
            p.pop(k, None)
        low = p.get("live_hz")
        if low is None:
            continue
        st, reason = None, ""
        for it in items:
            if match(it, low, str(p.get("bv") or ""), "", str(p.get("date") or "")):
                st, reason = status_for(float(low))
                break
        if st is None and float(low) < LOW_BAND:
            st, reason = status_for(float(low))
        if st:
            p["live_status"] = st
            p["live_status_reason"] = reason
    valid_rows = [r for r in at.get("rows", [])
                  if r.get("low_hz") is not None and float(r["low_hz"]) >= LOW_BAND
                  and r.get("low_status") not in ("invalid", "sub_b1")]
    if valid_rows:
        lo = min(valid_rows, key=lambda r: float(r["low_hz"]))
        ex_item = min(items, key=lambda x: float(x.get("low_hz") or 999))
        at.setdefault("summary", {})["lowest_excluded"] = {
            "note": ex_item.get("low_note"), "hz": ex_item.get("low_hz"),
            "tag": ex_item.get("tag"), "song": ex_item.get("song"),
            "date": ex_item.get("date"), "city": ex_item.get("city"),
            "review_status": ex_item.get("review_status"),
        }
        at["summary"]["lowest"] = {
            "note": lo.get("low_note"), "hz": lo.get("low_hz"), "tag": lo.get("tag"),
            "song": lo.get("song"), "date": lo.get("date"), "city": lo.get("city"),
            "verify": lo.get("a3_final_note") or lo.get("verify"),
        }
        at["summary"]["low_status_note"] = "lowest 已排除 <61.0Hz 低音带读数；lowest_excluded 保留原 57.8Hz 供回溯"
    # Reapplied historic lowest/excluded dicts above must not lose the current boundary.
    from legacy_nightly_boundary import mark_stage, verify_stage
    at = mark_stage(at)
    verify_stage(at)
    save(DATA / "archive_stage_tour.json", at)
    print("archive_stage_tour: 标记 rows/pairs，summary.lowest 已换为有效最低")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
