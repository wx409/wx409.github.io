# -*- coding: utf-8 -*-
"""CAREER-001..005 persistence overlay (isolated, source-backed).

- Activity rows: rebuild from E workbook (real or candidate copy) then replace the
  five confirmed rows with the canonical verified rows from the overlay. Never
  modifies E.
- Timeline: de-duplicate Suzhou two nights and restore canonical CAREER entries /
  stable kb_event_id + kb_fact_id fields. Existing non-target entries untouched.
- No statistics counts are hard-coded; counts are always recomputed by callers.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OVERLAY_REL = "data/career_errata_batch2_overrides.json"


class ErrataPersistenceError(ValueError):
    pass


def load_overlay(root: Path = ROOT) -> dict:
    return json.loads((Path(root) / OVERLAY_REL).read_text(encoding="utf-8"))


def _activity_match(row: dict, m: dict) -> bool:
    d = str(row.get("date") or "")[:10]
    rd = str(row.get("raw_date") or "")[:10]
    if m.get("date_prefix"):
        if not (d.startswith(m["date_prefix"]) or rd.startswith(m["date_prefix"])):
            return False
    elif m.get("date"):
        if not (d == m["date"] or rd == m["date"]):
            return False
    title = str(row.get("title") or "") + " " + str(row.get("raw_title") or "")
    return any(k in title for k in (m.get("title_any") or []))


def apply_activity_overrides(rows: list[dict], root: Path = ROOT) -> int:
    """Apply canonical verified activity rows in-place; fail-closed if target missing/ambiguous."""
    ov = load_overlay(root)
    n = 0
    for key, target in (ov.get("targets") or {}).items():
        m = target["match"]
        idx = [i for i, r in enumerate(rows) if isinstance(r, dict) and _activity_match(r, m)]
        if len(idx) != 1:
            raise ErrataPersistenceError(f"{key}: expected exactly one activity row, got {len(idx)}")
        rows[idx[0]] = copy.deepcopy(target["row"])
        n += 1
    if n != len(ov.get("targets") or {}):
        raise ErrataPersistenceError("activity overlay incomplete")
    return n


def _canonical_map(ov: dict) -> dict:
    return {k: copy.deepcopy(v) for k, v in (ov.get("timeline_entries") or {}).items()}


def apply_timeline_overrides(timeline: list[dict], root: Path = ROOT) -> list[dict]:
    """Return canonicalized timeline (does not mutate input). Fail-closed on unstable shape."""
    ov = load_overlay(root)
    canon = _canonical_map(ov)
    tl = [copy.deepcopy(e) for e in timeline if isinstance(e, dict)]

    # 1) de-duplicate confirmed project entries per date (only matching entries).
    for rule in ov.get("timeline_dedupe") or []:
        cand = [i for i, e in enumerate(tl) if e.get("date") == rule["date"] and rule["title_contains"] in str(e.get("title", ""))]
        if not cand:
            raise ErrataPersistenceError(f"timeline missing target {rule}")
        keep_pos = None
        for i in cand:
            if tl[i].get("kb_event_id") == rule["keep_kb_event_id"]:
                keep_pos = i; break
        if keep_pos is None:
            keep_pos = cand[0]
        canonical = canon[rule["keep_kb_event_id"]]
        tl[keep_pos] = canonical
        for i in sorted([x for x in cand if x != keep_pos], reverse=True):
            tl.pop(i)

    # 2) replace other CAREER entries by identifying old/new patterns.
    def replace_one(eid: str, pred) -> None:
        nonlocal tl
        canonical = canon[eid]
        hits = [i for i, e in enumerate(tl) if e.get("kb_event_id") == eid or pred(e)]
        if len(hits) != 1:
            # duplicate old rows: keep first position and replace with canonical
            if hits:
                tl[hits[0]] = canonical
                for i in sorted(hits[1:], reverse=True):
                    tl.pop(i)
                return
            raise ErrataPersistenceError(f"timeline missing CAREER entry {eid}")
        tl[hits[0]] = canonical

    replace_one("event:t010", lambda e: str(e.get("date", "")).startswith("2016-02") and "我是歌手" in str(e.get("title", "")) and "Besame Mucho" in str(e.get("title", "")) or "Besame Mucho" in str(e.get("title", "")) and "我是歌手" in str(e.get("title", "")))
    replace_one("event:t012", lambda e: str(e.get("date", "")).startswith("2016") and ("M先生" in str(e.get("title", "")) or "迈腾先生" in str(e.get("title", ""))))
    replace_one("event:t028", lambda e: "光影少年" in str(e.get("title", "")))
    replace_one("event:t057", lambda e: str(e.get("date", "")) == "2027-02-27" and "有故事的歌" in str(e.get("title", "")))

    # 3) stable kb ids for every entry; new/old rows may lack them. Existing valid ids preserved.
    # Existing 58 canonical CAREER rows retain the exact historical positional ID policy.
    # New reviewed entries are append-only and must carry explicit non-numeric stable IDs.
    if len(tl) < 58:
        raise ErrataPersistenceError(f"timeline missing canonical core: got {len(tl)}")
    seen = set()
    seen_facts = set()
    for i, e in enumerate(tl):
        if i >= 58:
            eid, fid = e.get("kb_event_id", ""), e.get("kb_fact_id", "")
            links = e.get("evidence_links")
            if (e.get("reviewed_extension") is not True or not re.fullmatch(r"event:career_[a-z0-9_]+", eid) or not re.fullmatch(r"career:[a-z0-9_]+", fid)
                or not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", str(e.get("date", ""))) or not e.get("title") or not e.get("source")
                or not isinstance(links, list) or not links or not all(isinstance(s, dict) and str(s.get("url", "")).startswith("https://") and s.get("label") and s.get("role") for s in links)
                or e.get("source_url") != links[0]["url"]):
                raise ErrataPersistenceError(f"invalid reviewed extension at index {i}")
            if eid in seen or fid in seen_facts:
                raise ErrataPersistenceError(f"duplicate reviewed extension identity at index {i}")
            seen.add(eid); seen_facts.add(fid)
            continue
        old = i if i <= 48 else (50 if i == 49 else i + 2)
        exp_e = "event:t%03d" % old
        exp_f = "f%04d" % (8 + old)
        eid = e.get("kb_event_id")
        fid = e.get("kb_fact_id")
        if not eid:
            e["kb_event_id"] = exp_e
        elif eid != exp_e:
            raise ErrataPersistenceError(f"stable event id conflict at index {i}: {eid} != {exp_e}")
        if not fid:
            e["kb_fact_id"] = exp_f
        elif fid != exp_f:
            raise ErrataPersistenceError(f"stable fact id conflict at index {i}: {fid} != {exp_f}")
        if e["kb_event_id"] in seen:
            raise ErrataPersistenceError(f"duplicate kb_event_id {e['kb_event_id']}")
        seen.add(e["kb_event_id"])
        if e["kb_fact_id"] in seen_facts:
            raise ErrataPersistenceError(f"duplicate kb_fact_id {e['kb_fact_id']}")
        seen_facts.add(e["kb_fact_id"])
    return tl


def apply_timeline_file(root: Path = ROOT) -> bool:
    root = Path(root)
    p = root / "data" / "timeline.json"
    old = json.loads(p.read_text(encoding="utf-8"))
    new = apply_timeline_overrides(old, root)
    if new != old:
        p.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        return True
    return False
