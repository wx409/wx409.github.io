#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_up_deep_match.py —— 深挖指定 UP 全空间，按「歌名」匹配缺口，城市明确的自动收，不确定的列出来

用户思路（2026-11-29）：
  某个 UP（如 417218821 开心不开心王晰说了算）参与过很多一巡场次，
  可以直接翻到她主页最后一页，用「歌名」匹配；标题/简介里写明是哪一站的自动收，
  写不清的记录到待核对清单。

流程：
  1 全量翻 UP 空间（默认 20 页）
  2 对每条取 title + desc，与缺口曲目（归一化）比对
  3 城市判定：title/desc 里出现的城市名；命中且该场次正缺这首 → 直接抓音轨
  4 城市不明或与需求城市冲突 → 写入 data/待核对清单.md（附 BV/标题/简介摘要）
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AU = load("au", str(ROOT / "project_b" / "bili_up_audit.py"))
AB.VIDEO_POLICY = "none"
from ingest_filters import excluded  # noqa: E402

CITIES = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
          "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
          "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")


def norm(s):
    return re.sub(r"[\s，,。、·・\-—_（）()《》「」【】+＋&/?!！?]+", "", str(s or "")).lower()


def audio_of(bv, cid, h):
    j = AB.get(f"https://api.bilibili.com/x/player/playurl?bvid={bv}&cid={cid}&qn=127&fnval=4048&fourk=1", h)
    dash = ((j or {}).get("data") or {}).get("dash") or {}
    pool = dash.get("audio") or []
    if not pool:
        return None
    best = max(pool, key=lambda a: int(a.get("bandwidth") or 0))
    return {"url": best.get("baseUrl") or best.get("base_url"),
            "kbps": round(int(best.get("bandwidth") or 0) / 1000)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mid", default="417218821")
    ap.add_argument("--tour", default="一巡")
    ap.add_argument("--pages", type=int, default=20)
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = [m for m in cov["missing"] if m["tour"] == args.tour]
    need = {}
    for m in miss:
        need.setdefault(norm(m["song"]), []).append(m)
    print(f"{args.tour} 缺口 {len(miss)} 首（{len(need)} 个歌名）", flush=True)

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    h = AB.headers()
    vids = AU.space(AB.DL, h, args.mid, args.pages)
    print(f"空间 {len(vids)} 条", flush=True)

    got, ambiguous = 0, []
    for v in vids:
        if got >= args.limit:
            break
        bv, title = v.get("bvid"), (v.get("title") or "")
        vj = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        d = (vj or {}).get("data") or {}
        desc = d.get("desc") or ""
        pages = d.get("pages") or []
        why = excluded(title)
        if why:
            continue
        blob = norm(title) + norm(desc)
        for k, mm in need.items():
            if not k or k not in blob:
                continue
            # 城市判定
            cities = [c for c in CITIES if c in (title + desc)]
            targets = [m for m in mm if m["city"].split("（")[0] in cities]
            if not targets:
                ambiguous.append({"bv": bv, "title": title[:60], "desc": desc[:80],
                                  "songs": [m["song"] for m in mm], "cities": cities})
                break
            m3 = targets[0]
            part = pages[0] if pages else None
            if not part:
                break
            q = audio_of(bv, part.get("cid"), h)
            if not q:
                break
            print(f"  {m3['date']} {m3['city']}《{m3['song']}》← {bv} {q['kbps']}kbps {title[:34]}", flush=True)
            if args.dry_run:
                got += 1
                break
            dst_dir = AB.AUD_ROOT / args.tour / f"{m3['date']}_{m3['city'].split('（')[0]}"
            dst_dir.mkdir(parents=True, exist_ok=True)
            safe_t = re.sub(r'[\\/:*?"<>|]', "_", title)[:60]
            dst = dst_dir / f"[B站-{args.mid}]{safe_t}.flac"
            tmp = AB.STAGE / f"{bv}.m4a"
            try:
                req = urllib.request.Request(q["url"], headers={"User-Agent": h["User-Agent"], "Referer": h["Referer"]})
                with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
            except Exception as e:
                print("    下载失败", e, flush=True); break
            rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                                 "-vn", "-c:a", "flac", str(dst)], capture_output=True)
            if rr.returncode != 0:
                break
            row = {"巡次": args.tour, "日期": m3["date"], "城市": m3["city"].split("（")[0],
                   "来源": str(d.get("owner", {}).get("name") or "B站"), "级别": f"A(B站 {q['kbps']}kbps)",
                   "文件名": dst.name, "目标路径": str(dst),
                   "原始路径": f"https://www.bilibili.com/video/{bv}",
                   "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
                   "采样率": "", "位深": "", "码率kbps": None, "时长秒": part.get("duration"), "BV": bv}
            ws.append([row.get(k) for k in cols])
            wb.save(AB.XLSX)
            got += 1
            need.pop(k, None)
            break
        time.sleep(1.5)
    wb.save(AB.XLSX)

    if ambiguous:
        md = ["# 待核对清单（标题没写清是哪一站）", "",
              "| BV | 标题 | 简介摘要 | 可对应曲目 | 出现城市 |", "|---|---|---|---|---|"]
        for a in ambiguous:
            md.append(f"| {a['bv']} | {a['title']} | {a['desc']} | {'、'.join(a['songs'])} | {','.join(a['cities']) or '无'} |")
        (DATA / "待核对清单.md").write_text("\n".join(md), encoding="utf-8")
        print(f"待核对 {len(ambiguous)} 条 → data/待核对清单.md", flush=True)
    print(f"自动收录 {got} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
