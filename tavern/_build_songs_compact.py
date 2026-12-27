# -*- coding: utf-8 -*-
"""生成 tavern 页面的轻量歌曲表 songs_compact.json（从 dashboard_data.json 提取，保持与数据源同步）。"""
import json, os, sys
from pathlib import Path

base = os.path.dirname(os.path.abspath(__file__))
root = Path(base).parent
sys.path.insert(0, str(root / "project_b"))
from operational_raw import raw_path, raw_and_project
src = raw_path("dashboard", root)
dst = os.path.join(base, "songs_compact.json")

with open(src, "r", encoding="utf-8") as f:
    data = json.load(f)

songs = []
for s in data.get("song_index", []):
    try:
        songs.append({
            "uid": s.get("uid", ""),
            "name": s.get("name", ""),
            "attr": s.get("attr", ""),
            "release": s.get("release", ""),
            "latest": s.get("latest", None),
            "mean30": s.get("mean30", None),
            "peak": s.get("peak", None),
        })
    except Exception:
        pass

out = {
    "generated_from": "dashboard_data.json",
    "generated_at": data.get("timestamp", ""),
    "count": len(songs),
    "songs": songs,
}
raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf8")
raw_and_project("compact", raw, root)

print("songs_compact.json ->", len(songs), "songs")
