# -*- coding: utf-8 -*-
"""apply_songs_meta_peak_audit.py —— 给 songs_meta 的 peak 加审计并停显错配

裁定（2026-12-13）：
  · 与大屏同 mid 完全一致 → `ok`，保留数字
  · 数值不同 / songs_meta>0 而大屏同 mid=0 → `mismatch`，**立即停显**
  · 一边为空 → `null`
  · 大屏无该 uid / 无 mid → `unverifiable`，停显

做法：保留原值到 `peak_original`，把 `peak` 置 null，并写 `peak_display=false`。
这样即使旧页面/旧脚本直接读 `peak`，也不会再显示错配数字。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    meta = load(DATA / "songs_meta.json", {})
    songs = meta.get("songs") or {}
    dash = load(ROOT / "dashboard" / "dashboard_data.json", {})
    dash_idx = {x.get("uid"): x for x in (dash.get("song_index") or []) if isinstance(x, dict)}

    counts = {"ok": 0, "mismatch": 0, "null": 0, "unverifiable": 0}
    changed = 0
    for name, rec in songs.items():
        if not isinstance(rec, dict):
            continue
        raw = rec.get("peak_original", rec.get("peak"))
        mid = str(rec.get("mid") or "").strip()
        mid = mid[2:] if mid[:2] in ("L:", "N:") else mid
        if not mid:
            audit, new_peak = "unverifiable", None
        else:
            row = dash_idx.get(f"L:{mid}")
            dp = (row or {}).get("peak")
            if row is None:
                audit, new_peak = "unverifiable", None
            elif raw is None or dp is None:
                audit, new_peak = "null", None
            elif abs(float(raw) - float(dp)) < 1e-6:
                audit, new_peak = "ok", raw
            else:
                audit, new_peak = "mismatch", None
        if rec.get("peak_audit") != audit or rec.get("peak") != new_peak:
            changed += 1
        rec["peak_original"] = raw
        rec["peak"] = new_peak
        rec["peak_audit"] = audit
        rec["peak_display"] = audit == "ok" and new_peak is not None
        rec["peak_scope"] = "name_level"
        counts[audit] += 1

    meta["peak_audit_summary"] = {
        "rule": "ok 保留；mismatch 立即停显；null 保持 null；unverifiable 停显",
        "counts": counts,
        "changed": changed,
        "note": "原值在 peak_original；peak 已置 null 的不得直接引用",
    }
    meta["generated_at"] = "2026-12-13 10:40"
    (DATA / "songs_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("peak_audit:", counts, "changed:", changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
