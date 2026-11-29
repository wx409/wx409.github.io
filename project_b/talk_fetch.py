#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""talk_fetch.py —— 抓「王晰的杂货铺」的 talk 专投，补 talk 覆盖

输入：data/talk来源候选.json（talk_source_scan.py 产出）
处理：
  1 解析巡次/城市；缺日期时用 coverage_index 里 (巡次,城市) 唯一场次补，或多场时用标题年份挑
  2 取 playurl 最高音轨（talk 多为单P），转 FLAC
  3 落到 E:\\wx\\王晰巡演_最优音频\\<巡次>\\<YYYYMMDD_城市>\\[B站-王晰的杂货铺]talk_<城市>.flac
  4 登记 Excel（来源/级别/时长/BV）
用法：
  python -X utf8 project_b/talk_fetch.py --limit 10
"""
from __future__ import annotations

import argparse
import json
sys_path_ok = True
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
from xlsx_safe import save_xlsx  # noqa: E402


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
AB.VIDEO_POLICY = "none"
AUD = AB.AUD_ROOT
STAGE = AB.STAGE


def norm_city(c):
    return re.sub(r"[（(].*?[)）]", "", str(c or "")).strip()


def resolve_date(tour, city, title, h, bv):
    ci = json.loads((DATA / "coverage_index.json").read_text(encoding="utf-8"))
    cands = [(s.get("date") or "").replace("-", "") for s in ci.get("shows") or []
             if (s.get("tour") or "") == tour and norm_city(s.get("city")) == norm_city(city)]
    if len(cands) == 1:
        return cands[0]
    years = set(re.findall(r"(20\d{2})", title))
    if not years:
        j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        pub = ((j or {}).get("data") or {}).get("pubdate") or 0
        if pub:
            years = {time.strftime("%Y", time.localtime(pub))}
    pick = [c for c in cands if c[:4] in years]
    if len(pick) == 1:
        return pick[0]
    return cands[0] if cands else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cands = json.loads((DATA / "talk来源候选.json").read_text(encoding="utf-8"))
    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}
    have_bv = {str(r[idx["BV"]] or "") for r in ws.iter_rows(min_row=2, values_only=True)
               if len(r) > idx.get("BV", 0)}

    h = AB.headers()
    done = 0
    for c in cands:
        if done >= args.limit:
            break
        bv, tour, city = c["bv"], c.get("tour") or "", c.get("city") or ""
        if not tour or not city:
            continue
        if bv in have_bv:
            continue
        d8 = c.get("date") or resolve_date(tour, city, c.get("title") or "", h, bv)
        if not d8:
            print(f"  跳过（无法定日期）{bv} {c['title'][:40]}", flush=True)
            continue
        q = AB.streams(bv, h)
        if not q or not q.get("a_url"):
            print(f"  跳过（无音轨）{bv}", flush=True)
            continue
        dst_dir = AUD / tour / f"{d8}_{norm_city(city)}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"[B站-王晰的杂货铺]talk_{norm_city(city)}.flac"
        print(f"  {bv} {tour} {d8} {city} {q.get('a_kbps')}kbps -> {dst.name}", flush=True)
        if args.dry_run:
            done += 1
            continue
        tmp = STAGE / f"{bv}.m4a"
        try:
            req = urllib.request.Request(q["a_url"], headers={"User-Agent": h["User-Agent"],
                                                              "Referer": h["Referer"]})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print(f"    下载失败 {e}", flush=True)
            continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            print("    转 FLAC 失败", flush=True)
            continue
        pr = subprocess.run([str(AB.FFPROBE), "-v", "quiet", "-show_streams", "-select_streams", "a:0",
                             "-of", "json", str(dst)], capture_output=True, text=True)
        try:
            a = (json.loads(pr.stdout or "{}").get("streams") or [{}])[0]
        except Exception:
            a = {}
        row = {"巡次": tour, "日期": d8, "城市": norm_city(city), "来源": "B站-王晰的杂货铺",
               "级别": f"A(B站 talk {q.get('a_kbps')}kbps)", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://www.bilibili.com/video/{bv}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": a.get("sample_rate"), "位深": a.get("bits_per_raw_sample"),
               "码率kbps": round(int(a.get("bit_rate") or 0) / 1000) or None,
               "时长秒": q.get("dur"), "BV": bv}
        ws.append([row.get(k) for k in cols])
        wb.save(AB.XLSX)
        done += 1
        time.sleep(1)
    wb.save(AB.XLSX)
    print(f"完成 {done} 条 talk", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())