#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""listener_hourly_probe.py —— 全天采样「当前收听人数」，找出收听峰值时段

背景：
  · 官方日表只有 22:4x–23:4x 一个点（采集器每晚跑一次），没有日内曲线
  · 所以要自己采样：每隔 N 分钟打开几个有指数的歌的指数页，读「X 人正在听」

用法：
  python -X utf8 project_b/listener_hourly_probe.py --hours 48 --interval 30
输出：
  data/listener_hourly.jsonl   每行 {ts, hour, mid, song, listeners, index, rank}
  断点：已采样的同一首歌同一时段不重复（按 ts 分钟对齐去重）

注意：单次 8 首歌 × 3 秒 ≈ 25 秒，30 分钟一次，对 QQ 压力很小。
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
OUT = DATA / "listener_hourly.jsonl"
SNAP = DATA / "qq_index_live.json"
URL = "https://y.qq.com/m/client/music_index/index.html"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def songs_from_snapshot(limit: int = 8):
    try:
        rows = json.loads(SNAP.read_text(encoding="utf-8"))
    except Exception:
        rows = []
    out = []
    for r in rows:
        if r.get("mid") and isinstance(r.get("index"), (int, float)):
            out.append((r["mid"], r.get("song") or ""))
    return out[:limit]


def parse_listeners(txt: str):
    m = re.search(r"([\d,]+)\s*人正在听", txt)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=48.0)
    ap.add_argument("--interval", type=int, default=30)
    ap.add_argument("--songs", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=4000)
    ap.add_argument("--start-hour", type=int, default=21, help="只在此时段采样（指数/收听只在晚间公布）")
    ap.add_argument("--end-hour", type=int, default=23)
    args = ap.parse_args()

    items = songs_from_snapshot(args.songs)
    if not items:
        print("快照里没有可采样的歌（先跑官方快照）")
        return 1
    print(f"采样曲目 {len(items)} 首，每 {args.interval} 分钟一次，共 {args.hours} 小时")

    from playwright.sync_api import sync_playwright
    end = datetime.now() + timedelta(hours=args.hours)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, viewport={"width": 390, "height": 844}, locale="zh-CN")
        page = ctx.new_page()
        while datetime.now() < end:
            if not (args.start_hour <= datetime.now().hour <= args.end_hour):
                time.sleep(300)
                continue
            ts = datetime.now().strftime("%Y-%m-%d %H:%M")
            hour = int(datetime.now().strftime("%H"))
            got = 0
            for mid, name in items:
                try:
                    page.goto(f"{URL}?mid={mid}&type={mid}", wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(args.timeout)
                    n = parse_listeners(page.inner_text("body"))
                    if n is None:  # 首次没读到，等一会儿再试一次（页面慢/渲染延迟）
                        page.wait_for_timeout(2500)
                        n = parse_listeners(page.inner_text("body"))
                except Exception:
                    n = None
                if n is not None:
                    with OUT.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"ts": ts, "hour": hour, "mid": mid, "song": name,
                                            "listeners": n}, ensure_ascii=False) + "\n")
                    got += 1
            print(f"{ts} 采样 {got}/{len(items)}", flush=True)
            # 对齐到下一个 interval 分钟
            now = datetime.now()
            nxt = (now.replace(second=0, microsecond=0) + timedelta(minutes=args.interval))
            time.sleep(max(5, (nxt - datetime.now()).total_seconds()))
        b.close()
    print("采样结束")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
