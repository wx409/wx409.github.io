#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_catalog_index.py —— 每月一次：王晰全曲库 → 逐首查指数（兜底找名单外的歌）

为什么需要：
  日常快照只用我们名单（songs_meta / 官方表）里的歌，
  可能漏掉「不在名单里、但 QQ 给了指数」的歌（合唱版、Live 版、OST 等）。

做法：
  1 用 QQ 搜索接口 (music.search.SearchCgiService / DoSearchForQQMusicMobile) 翻页拉「王晰」相关歌曲
  2 过滤演唱者含「王晰」，得到全曲库 mids
  3 逐首打开指数页（Playwright 渲染）判断是否有指数
  4 与 data/qq_index_live.json 对比，标出「名单外有指数」的歌
输出：
  data/catalog_index_scan.json   全量扫描结果（含 last_checked）
  data/catalog_index_scan.md     人读报告（重点：名单外有指数）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
DATA = ROOT / "data"
from operational_raw import raw_path, raw_and_project
OUT_JSON = raw_path("catalog_scan", ROOT)
OUT_MD = DATA / "catalog_index_scan.md"
URL = "https://y.qq.com/m/client/music_index/index.html"
UA_M = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
UA_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def search_catalog(pages: int = 12, per: int = 50) -> dict[str, str]:
    import urllib.parse
    import urllib.request
    out: dict[str, str] = {}
    for pn in range(1, pages + 1):
        data = {"comm": {"ct": 24, "cv": 0, "format": "json"},
                "req_0": {"module": "music.search.SearchCgiService",
                          "method": "DoSearchForQQMusicMobile",
                          "param": {"query": "王晰", "num_per_page": per, "page_num": pn}}}
        u = "https://u.y.qq.com/cgi-bin/musicu.fcg?data=" + urllib.parse.quote(json.dumps(data))
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                u, headers={"User-Agent": UA_PC, "Referer": "https://y.qq.com/"}), timeout=25)
            j = json.loads(r.read().decode("utf-8", "ignore"))
            lst = ((((j.get("req_0") or {}).get("data") or {}).get("body") or {}).get("song") or {}).get("list") or []
        except Exception as e:
            print(f"  搜索第 {pn} 页失败: {str(e)[:60]}")
            break
        if not lst:
            break
        for s in lst:
            singers = " ".join((x.get("singer") or [{}])[0].get("name", "") if False else "" for x in [])
            names = " ".join((x.get("name") or "") for x in (s.get("singer") or []))
            if "王晰" not in names:
                continue
            mid = s.get("mid") or ""
            name = re.sub(r"<[^>]+>", "", str(s.get("name") or ""))
            if mid:
                out.setdefault(mid, name)
        time.sleep(0.6)
        print(f"  搜索第 {pn} 页 → 累计 {len(out)} 首")
    return out


def parse_index(page) -> dict | None:
    txt = page.inner_text("body")
    if "暂不支持音乐指数" in txt:
        return None
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    def after(label):
        for i, l in enumerate(lines):
            if l == label and i > 0:
                v = lines[i - 1].replace(",", "")
                try:
                    return float(v)
                except Exception:
                    return None
        return None
    idx = after("音乐指数")
    if idx is None:
        return None
    return {"index": idx, "rank": after("全站排名"),
            "yesterday_index": after("昨日指数")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max", type=int, default=400, help="本轮最多扫描多少首（月度分批）")
    ap.add_argument("--timeout", type=int, default=6000)
    args = ap.parse_args()

    print("1) 汇总已知 mid 全集（songs_meta + raw L: uid + 官方日表）")
    catalog: dict[str, str] = {}
    try:
        meta = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8"))["songs"]
        for v in meta.values():
            m = re.sub(r"^L:", "", (v.get("mid") or "").strip())
            if m:
                catalog.setdefault(m, v.get("name") or "")
    except Exception:
        pass
    try:
        sys.path.insert(0, str(ROOT / "project_b"))
        import index_source as IX
        df = IX.load()
        df = df[df["uid"].astype(str).str.startswith("L:")]
        for _, r in df.iterrows():
            m = str(r["uid"])[2:].strip()
            if m:
                catalog.setdefault(m, str(r["song_name"]))
    except Exception as e:
        print("   raw 读取失败:", str(e)[:60])
    try:
        for x in json.loads((DATA / "qq_index_live.json").read_text(encoding="utf-8")):
            if x.get("mid"):
                catalog.setdefault(x["mid"], x.get("song") or "")
    except Exception:
        pass
    print(f"   已知 mid {len(catalog)} 个")

    # 已知名单（songs_meta + raw）
    known = set()
    try:
        meta = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8"))["songs"]
        for v in meta.values():
            m = re.sub(r"^L:", "", (v.get("mid") or "").strip())
            if m:
                known.add(m)
    except Exception:
        pass

    from playwright.sync_api import sync_playwright
    results = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA_M, viewport={"width": 390, "height": 844}, locale="zh-CN")
        page = ctx.new_page()
        prev = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        if not isinstance(prev.get("rows"), dict):
            raise ValueError("Private catalog scan source requires review")
        last_mid = (prev.get("cursor") or "")
        keys = sorted(catalog)
        if last_mid and last_mid in keys:
            i0 = keys.index(last_mid) + 1
            keys = keys[i0:] + keys[:i0]
        if args.limit:
            keys = keys[: args.limit]
        keys = keys[: args.max]
        items = [(m, catalog[m]) for m in keys]
        print(f"   本轮扫描 {len(items)} 个（游标 {last_mid or '起点'}）")
        for i, (mid, name) in enumerate(items, 1):
            try:
                page.goto(f"{URL}?mid={mid}&type={mid}", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(args.timeout)
                rec = parse_index(page)
            except Exception:
                rec = None
            results[mid] = {"name": name, "has_index": rec is not None,
                            "index": (rec or {}).get("index"), "rank": (rec or {}).get("rank"),
                            "checked": datetime.now().strftime("%Y-%m-%d")}
            if i % 20 == 0:
                print(f"   已查 {i}/{len(items)}")
        b.close()

    # 自检：官方日表里 15 首有指数的歌，本轮应至少命中 90%，否则判定本轮扫描无效（页面加载慢导致假阴性）
    official = set()
    try:
        XLSX_DIR = Path(r"E:\wx\指数数据库\增补数据库2025.2.22-")
        import re as _re
        files = sorted([p for p in XLSX_DIR.glob("*.xlsx") if _re.match(r"^\d{4}\.\d{2}\.\d{2}\.xlsx$", p.name)])
        if files:
            import pandas as _pd
            _df = _pd.read_excel(files[-1])
            for _l in _df[_df["音乐指数"].notna()]["链接"].astype(str):
                m = _re.search(r"mid=([0-9A-Za-z]+)", _l)
                if m:
                    official.add(m.group(1))
    except Exception as e:
        print("自检读取官方表失败:", str(e)[:60])
    hit = sum(1 for m in official if (results.get(m) or {}).get("has_index"))
    print(f"自检：官方表 {len(official)} 首有指数，本轮命中 {hit}")
    if official and hit < len(official) * 0.9:
        print("⚠ 命中率不足 90%，本轮扫描视为无效（多为超时假阴性），建议加大 --timeout 重跑")

    snap = []
    try:
        snap = json.loads((DATA / "qq_index_live.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    snap_mids = {x.get("mid") for x in snap}

    hits = [{"mid": m, **v} for m, v in results.items() if v["has_index"]]
    outside = [x for x in hits if x["mid"] not in snap_mids]
    new_unknown = [x for x in outside if x["mid"] not in known]

    merged = {}
    if prev is not None and isinstance(prev, dict):
        merged.update(prev.get("rows") or {})
    merged.update(results)
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "cursor": (items[-1][0] if items else ""),
        "rows": merged,
        "self_check": {"official": len(official), "hit": hit, "valid": bool(official and hit >= len(official) * 0.9)},
        "catalog_size": len(merged),
        "with_index": len(hits),
        "outside_snapshot": outside,
        "outside_known_list": new_unknown,
    }
    raw_and_project("catalog_scan", json.dumps(payload, ensure_ascii=False, indent=1).encode("utf8"), ROOT)
    display = json.loads((DATA / "catalog_index_scan.json").read_text("utf8"))
    visible_outside = display["outside_snapshot"]

    lines = [f"# 全曲库指数扫描 · {payload['generated_at']}", "",
             f"- 曲库规模：**{len(results)}** 首",
             f"- 当轮有指数：**{len(hits)}** 首",
             f"- 不在今日快照里：**{len(outside)}** 首",
             f"- 且不在我们名单里：**{len(new_unknown)}** 首", ""]
    if visible_outside:
        lines += ["## 快照外但有指数（可补进快照）", "", "| 曲目 | mid | 指数 | 排名 |", "|---|---|---|---|"]
        for x in sorted(visible_outside, key=lambda y: -(y.get("index") or 0)):
            lines.append(f"| {x['name']} | {x['mid']} | {int(x['index'])} | {int(x['rank']) if x['rank'] else '—'} |")
    else:
        lines += ["当前目录中暂无可展示的名单外指数记录。"]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n曲库 {len(results)} 首 ｜ 有指数 {len(hits)} ｜ 快照外 {len(outside)} ｜ 名单外 {len(new_unknown)}")
    print("写出", OUT_JSON.name, "/", OUT_MD.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
