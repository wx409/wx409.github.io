#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_qq_index_playwright.py —— 用无头浏览器抓 QQ 音乐「音乐指数」实时页

背景（2026-12-01 手机抓包 + 浏览器验证）：
  · 指数页 = https://y.qq.com/m/client/music_index/index.html?mid=<songMid>&type=<songMid>
  · 页面会自动请求 music.musicToplist.PlayToplist（GetPlayTopIndexChart / HasPlayTopData）
  · 这些请求体是 **加密的（encoding=ag-1）**，无法直接重放；
    因此改为「渲染页面 → 读文本」，拿页面展示的指数。
  · 关键发现：**只有 QQ 音乐给出指数的歌才有数据**，未上榜曲显示「本歌曲暂不支持音乐指数」。
    这不是接口问题，是数据本身不存在。

用法：
  python -X utf8 project_b/fetch_qq_index_playwright.py --limit 20
输出：data/qq_index_live.json  {mid, song, index, rank, yesterday_index, ...}
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(r"D:\wx409.github.io")
OUT = ROOT / "data" / "qq_index_live.json"
URL = "https://y.qq.com/m/client/music_index/index.html"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

NUM = re.compile(r"^[\d,]+$")


def parse(txt: str):
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    if any("暂不支持音乐指数" in l for l in lines):
        return None
    # 形如：243 / 音乐指数 / 21607 / 全站排名 / 297 / 昨日指数 ...
    out = {}
    def after(label, offset=-1):
        for i, l in enumerate(lines):
            if l == label and 0 <= i + offset < len(lines):
                v = lines[i + offset].replace(",", "")
                if NUM.match(v) or v.replace(".", "").replace("-", "").isdigit():
                    return float(v)
        return None
    song = lines[3] if len(lines) > 3 else ""
    out["song"] = song
    out["index"] = after("音乐指数")
    out["rank"] = after("全站排名")
    out["yesterday_index"] = after("昨日指数")
    out["yesterday_rank"] = after("昨日排名")
    pct = None
    for i, l in enumerate(lines):
        if "较前一天" in l or "%" in l:
            m = re.search(r"(-?\d+(?:\.\d+)?)%", l)
            if m:
                pct = float(m.group(1))
                if i > 0:
                    out["change_pct"] = pct
                    break
    m = re.search(r"([\d,]+)\s*人正在听", txt)
    out["listeners_now"] = int(m.group(1).replace(",", "")) if m else None
    out["raw"] = " | ".join(lines[:16])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="只抓曲名包含该字的歌")
    ap.add_argument("--timeout", type=int, default=8000)
    ap.add_argument("--from-raw", action="store_true", help="只抓最近 7 天有指数的歌")
    ap.add_argument("--merge", action="store_true", help="与已有 qq_index_live.json 合并（按 mid 去重）")
    ap.add_argument("--history", action="store_true", help="追加到 qq_index_live_history.jsonl")
    args = ap.parse_args()

    meta = json.loads((ROOT / "data" / "songs_meta.json").read_text(encoding="utf-8"))["songs"]
    active = None
    if args.from_raw:
        import sys
        sys.path.insert(0, str(ROOT / "project_b"))
        import index_source as IX
        df = IX.load().dropna(subset=["current_index"])
        last = df["data_date"].max()
        recent = df[df["data_date"] >= (last - __import__("datetime").timedelta(days=7))]
        active = set(recent["canon"].astype(str))
        print(f"最近 7 天有指数的曲目 {len(active)} 首（截止 {last.date()}）")
    EXCLUDE = re.compile(r"第\d+期|小酒馆|日木斤|收官福利|睡前故事|请回答")
    seen, items = set(), []
    for v in meta.values():
        mid = (v.get("mid") or "").strip()
        mid = re.sub(r"^L:", "", mid)
        if not mid or mid in seen:
            continue
        name = v.get("name") or ""
        if EXCLUDE.search(name):
            continue
        if active is not None and name not in active:
            continue
        if args.only and args.only not in name:
            continue
        seen.add(mid)
        items.append((name, mid))
    by_song = {}
    for v in meta.values():
        mid = re.sub(r"^L:", "", (v.get("mid") or "").strip())
        nm = v.get("name") or ""
        if mid and nm:
            by_song.setdefault(nm, [])
            if mid not in by_song[nm]:
                by_song[nm].append(mid)

    # raw 里的 L: uid 就是 songmid —— 补进候选（本次修：黎明前的黑暗的 Live 版 mid 只在 raw 里）
    try:
        import sys as _sys
        _sys.path.insert(0, str(ROOT / "project_b"))
        import index_source as _IX
        _df = _IX.load()
        _df = _df[_df["uid"].astype(str).str.startswith("L:")]
        for _, _r in _df.iterrows():
            _mid = str(_r["uid"])[2:].strip()
            _nm = str(_r["song_name"]).strip()
            if not _mid or not _nm:
                continue
            by_song.setdefault(_nm, [])
            if _mid not in by_song[_nm]:
                by_song[_nm].append(_mid)
        print(f"候选 mid 总数：{sum(len(v) for v in by_song.values())} 个（含 raw 补入）")
    except Exception as _e:
        print("raw 补 mid 失败:", str(_e)[:80])

    if args.limit:
        items = items[: args.limit]
    print(f"待抓曲目 {len(items)}")

    results = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, viewport={"width": 390, "height": 844}, locale="zh-CN")
        page = ctx.new_page()
        for i, (name, mid) in enumerate(items, 1):
            rec = None
            # 同曲可能有多个 mid（专辑版/现场版），逐个试到出指数为止
            for attempt, m in enumerate([mid] + [x for x in by_song.get(name, []) if x != mid][:4]):
                try:
                    page.goto(f"{URL}?mid={m}&type={m}", wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(args.timeout)
                    rec = parse(page.inner_text("body"))
                except Exception as e:
                    rec = None
                    print(f"  [{i}] 失败 {name}: {str(e)[:50]}")
                if rec:
                    mid = m
                    break
                if attempt == 0 and len(by_song.get(name, [])) > 1:
                    continue
            if rec:
                rec.update({"mid": mid, "queried_name": name,
                            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
                results.append(rec)
                print(f"  [{i}] ✓ {name} 指数 {rec.get('index')} 排名 {rec.get('rank')}")
            else:
                print(f"  [{i}] — {name} 无指数")
        b.close()

    if args.merge and OUT.exists():
        old = {r.get("mid"): r for r in json.loads(OUT.read_text(encoding="utf-8"))}
        for r in results:
            old[r.get("mid")] = r
        results = list(old.values())
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.history:
        hp = ROOT / "data" / "qq_index_live_history.jsonl"
        with hp.open("a", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"已追加 {len(results)} 条到 {hp.name}")
    print(f"\n有指数 {len(results)} 首 / 共 {len(items)} 首 → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
