# -*- coding: utf-8 -*-
"""Non-destructive public boundary for legacy nightly acoustic archives.

Historical acoustic values and existing keys remain available to local research
consumers. They are NOT usable for claims about current range, technique or
extrema; only the strict v1.0 source has current authority.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path

LEGACY = "legacy_derived_not_current"
CURRENT_SOURCE = "data/acoustic_usable_v1.json"
CURRENT_PAGE = "acoustic-v1.html"
NOTE = (
    "本文件及现场旧管线读数、复核标签、聚合统计均为历史研究归档，不是现行声学结论。"
    "不得据此判断音域极值、稳定最低/最高音或演唱能力；"
    "现行声学证据只读 data/acoustic_usable_v1.json 与 acoustic-v1.html，"
    "仅两项短时音高候选。"
)
RECORD_FIELDS = {
    "acoustic_status": LEGACY,
    "current_source": CURRENT_SOURCE,
    "claimable_current": False,
}

def _mark(record):
    if isinstance(record, dict):
        record.update(RECORD_FIELDS)
    return record

def _records(doc):
    for key in ("policy", "summary", "live_vs_studio_pair_stats", "derived_fix"):
        if isinstance(doc.get(key), dict):
            yield doc[key]
    summary = doc.get("summary") or {}
    for key in ("lowest", "lowest_excluded", "highest", "highest_verified"):
        if isinstance(summary.get(key), dict):
            yield summary[key]
        if isinstance(doc.get(key), dict):
            yield doc[key]
    for key in ("rows", "by_tour", "by_song", "live_vs_studio", "live_vs_studio_pairs"):
        for item in doc.get(key, []):
            if not isinstance(item, dict):
                continue
            yield item
            for subkey in ("versions", "live_reach", "live_c2_evidence", "studio_reach"):
                nested = item.get(subkey)
                if isinstance(nested, dict):
                    yield nested
                elif isinstance(nested, list):
                    for record in nested:
                        if isinstance(record, dict):
                            yield record

def mark_stage(doc):
    """Additive metadata only: no measurement value, status or factual row removed."""
    out = copy.deepcopy(doc)
    out.update(RECORD_FIELDS, status=LEGACY, acoustic_review_20261220={
        "status": LEGACY, "note": NOTE, "current_source": CURRENT_SOURCE,
        "current_page": CURRENT_PAGE, "claimable_current": False,
    })
    for rec in _records(out):
        _mark(rec)
    return out

def mark_nightly(doc):
    """Public history is operational metadata only, never a historical low-reading claim."""
    out = copy.deepcopy(doc)
    out.update(RECORD_FIELDS, status=LEGACY, acoustic_review_20261220={
        "status": LEGACY,
        "note": "夜间执行记录仅展示素材处理记录；旧版音高读数不公开为现行结论，原始日志保留在内部历史归档。",
        "current_source": CURRENT_SOURCE, "current_page": CURRENT_PAGE,
        "claimable_current": False,
    })
    for rec in out.get("runs", []):
        _mark(rec)
        rec["lowest"] = None
    return out

def verify_stage(doc):
    if doc.get("status") != LEGACY or doc.get("acoustic_review_20261220", {}).get("status") != LEGACY:
        raise ValueError("archive_stage_tour lacks strict legacy boundary")
    for rec in (doc, *_records(doc)):
        if any(rec.get(k) != v for k, v in RECORD_FIELDS.items()):
            raise ValueError("unmarked stage record")
    return True

def verify_nightly(doc):
    if doc.get("status") != LEGACY or doc.get("acoustic_review_20261220", {}).get("status") != LEGACY:
        raise ValueError("nightly history lacks strict legacy boundary")
    for rec in (doc, *doc.get("runs", [])):
        if any(rec.get(k) != v for k, v in RECORD_FIELDS.items()):
            raise ValueError("unmarked nightly record")
    if any(rec.get("lowest") is not None for rec in doc.get("runs", [])):
        raise ValueError("legacy lowest reading reintroduced")
    return True

def main():
    ap = argparse.ArgumentParser(description="Add strict legacy boundary to two existing JSON files without changing original inputs")
    ap.add_argument("--stage-input", required=True, type=Path)
    ap.add_argument("--nightly-input", required=True, type=Path)
    ap.add_argument("--output-root", required=True, type=Path)
    args = ap.parse_args()
    args.output_root.mkdir(parents=True, exist_ok=True)
    for src, filename, mark, verify in (
        (args.stage_input, "archive_stage_tour.json", mark_stage, verify_stage),
        (args.nightly_input, "vocal_nightly_history.json", mark_nightly, verify_nightly),
    ):
        dest = args.output_root / filename
        if src.resolve() == dest.resolve():
            raise ValueError("Do not overwrite input")
        result = mark(json.loads(src.read_text("utf-8-sig")))
        verify(result)
        dest.write_bytes(json.dumps(result, ensure_ascii=False, indent=1).encode("utf-8"))

if __name__ == "__main__":
    main()
