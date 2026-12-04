#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""watch_song_index.py —— 关注列表：进榜/掉榜/异动时发站内通知

用途：像《多听有益》这种在指数门槛附近反复进出的歌，需要知道它今天在不在榜、
分数有没有涨。每次快照更新后跑一次，状态变化就通知。

关注列表：data/index_watchlist.json  {"songs": ["多听有益", "在路上"]}
状态缓存：data/index_watch_state.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
SNAP = DATA / "qq_index_live.json"
WATCH = DATA / "index_watchlist.json"
STATE = DATA / "index_watch_state.json"

DEFAULT = {"songs": ["多听有益", "在路上", "相思"]}


def main() -> int:
    watch = DEFAULT
    if WATCH.exists():
        try:
            watch = json.loads(WATCH.read_text(encoding="utf-8"))
        except Exception:
            pass
    songs = watch.get("songs") or DEFAULT["songs"]

    snap = {}
    if SNAP.exists():
        for r in json.loads(SNAP.read_text(encoding="utf-8")):
            if isinstance(r.get("index"), (int, float)):
                snap[str(r.get("song") or "")] = r
    old = {}
    if STATE.exists():
        try:
            old = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass

    msgs = []
    new_state = {}
    for s in songs:
        cur = snap.get(s)
        prev = old.get(s) or {}
        if cur:
            new_state[s] = {"date": cur.get("date"), "index": cur.get("index"), "rank": cur.get("rank")}
            if not prev:
                msgs.append(f"《{s}》进入指数榜：{int(cur['index'])} 分，排名 {int(cur.get('rank') or 0)}")
            elif prev.get("date") != cur.get("date"):
                delta = (cur["index"] or 0) - (prev.get("index") or 0)
                arrow = "↑" if delta > 0 else ("↓" if delta < 0 else "→")
                msgs.append(f"《{s}》指数更新：{int(cur['index'])} 分 {arrow}{abs(delta):.0f}，排名 {int(cur.get('rank') or 0)}")
        else:
            if prev.get("date"):
                msgs.append(f"《{s}》掉出指数榜（上次 {prev.get('date')}，{prev.get('index')} 分）")

    STATE.write_text(json.dumps(new_state, ensure_ascii=False, indent=1), encoding="utf-8")
    if msgs:
        subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "project_b" / "notify.py"),
                        "指数关注：" + msgs[0][:40], "\n".join(msgs)],
                       cwd=str(ROOT), capture_output=True)
        for m in msgs:
            print("  " + m)
    else:
        print("关注列表无变化")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
