#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bili_up_space_scan.py —— 顺着已命中的 UP 主，翻他全空间找一巡其它曲目

用户思路（2026-11-29）：
  既然某个 UP 传过一巡某首歌且音质合格，他主页很可能还有**其它一巡场次**；
  2019 年上传时标题里不会有「一巡」，常见词是「珍晰 / Cherish / 声入人心 / 城市名」。

流程：
  1 从 Excel 里取一巡已入库条目的 UP 主，解析 mid
  2 全量翻该 UP 空间（20 页 × 50 条）
  3 标题命中 2019/珍晰/Cherish/声入人心 之一 → 取 view 看分P
  4 分P 名或标题与「一巡缺口曲目」匹配 → 日期核对（标题年份 2019/2020 或与场次同月）→ 抓音轨

用法：
  python -X utf8 project_b/bili_up_space_scan.py --limit 12 --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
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

KEYS = ("珍晰", "Cherish", "cherish", "声入人心", "2019", "2020")
CITIES_ALL = ("北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉", "西安", "重庆", "长沙",
              "苏州", "无锡", "宁波", "青岛", "天津", "厦门", "郑州", "沈阳", "哈尔滨", "海口", "珠海",
              "佛山", "太原", "南宁", "昆明", "鄂尔多斯", "合肥", "济南", "福州", "南昌", "贵阳", "兰州")


def norm(s):
    return re.sub(r"[\s，,。、·・\-—_（）()《》「」【】+＋&/]+", "", str(s or "")).lower()


def audio_of(bv, cid, h):
    j = AB.get(f"https://api.bilibili.com/x/player/playurl?bvid={bv}&cid={cid}&qn=127&fnval=4048&fourk=1", h)
    dash = ((j or {}).get("data") or {}).get("dash") or {}
    pool = (dash.get("audio") or [])
    if not pool:
        return None
    best = max(pool, key=lambda a: int(a.get("bandwidth") or 0))
    return {"url": best.get("baseUrl") or best.get("base_url"),
            "kbps": round(int(best.get("bandwidth") or 0) / 1000)}



def city_ok(title, city, d8):
    """防串场：标题里有本城市 → 通过；有别的城市 → 拒绝；没城市但有本场日期 → 通过。"""
    import re as _re
    t = str(title or "")
    if city and city in t:
        return True
    if any(c != city and c in t for c in ("北京","上海","广州","深圳","杭州","南京","成都","武汉","西安","重庆","长沙","苏州","无锡","宁波","青岛","天津","厦门","郑州","沈阳","哈尔滨","海口","珠海","佛山","太原","南宁","昆明","鄂尔多斯","合肥","济南","福州","南昌","贵阳","兰州")):
        return False
    if d8 and (d8 in t or f"{d8[:4]}.{d8[4:6]}.{d8[6:]}" in t):
        return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    idx = {c: i for i, c in enumerate(cols)}

    # 已命中的一巡 UP
    owners = set()
    for r in ws.iter_rows(min_row=2, values_only=True):
        if str(r[idx["巡次"]] or "") != "一巡":
            continue
        src = str(r[idx["来源"]] or "")
        if src.startswith("B站-") and "B站" != src[3:]:
            owners.add(src[3:])
    print(f"一巡已入库来源 UP：{len(owners)} 个", flush=True)

    cov = json.loads((DATA / "song_coverage_status.json").read_text(encoding="utf-8"))
    miss = [m for m in cov["missing"] if m["tour"] == "一巡"]
    need = {}
    for m in miss:
        need.setdefault(norm(m["song"]), m)
    print(f"一巡缺口 {len(miss)} 首", flush=True)

    h = AB.headers()
    done = 0
    for owner in owners:
        if done >= args.limit:
            break
        # 解析 mid：取该 UP 的一条 BV
        bv = None
        for r in ws.iter_rows(min_row=2, values_only=True):
            if str(r[idx["来源"]] or "") == f"B站-{owner}":
                m2 = re.search(r"(BV[0-9A-Za-z]+)", str(r[idx["原始路径"]] or ""))
                if m2:
                    bv = m2.group(1); break
        if not bv:
            continue
        j = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
        mid = (((j or {}).get("data") or {}).get("owner") or {}).get("mid")
        if not mid:
            continue
        vids = AU.space(AB.DL, h, mid, 20)
        print(f"\n@{owner}（mid {mid}）空间 {len(vids)} 条", flush=True)
        for v in vids:
            bvt, title = v.get("bvid"), v.get("title") or ""
            if not any(k in title for k in KEYS):
                continue
            why = excluded(title)
            if why:
                print(f"      跳过（{why}）：{title[:36]}", flush=True)
                continue
            vj = AB.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvt}", h)
            pages = ((vj or {}).get("data") or {}).get("pages") or []
            for p in pages:
                part = p.get("part") or ""
                pn = norm(part)
                title_n = norm(title)
                hit = next((k for k in need if k and (k == pn or k in pn or k in title_n)), None)
                if not hit:
                    continue
                m3 = need[hit]
                city_need = m3["city"].split("（")[0]
                blob = title + " " + part
                # 防张冠李戴：标题/分P 里出现**别的城市**就跳过；出现本城市则更强
                if not city_ok(blob, city_need, m3["date"]):
                    print(f"      跳过（城市/日期对不上）：{part[:30]}", flush=True)
                    continue
                other = [c for c in CITIES_ALL if c in blob and c != city_need]
                if other and city_need not in blob:
                    print(f"      跳过（标题是{other[0]}，需要{city_need}）：{part[:30]}", flush=True)
                    continue
                q = audio_of(bvt, p.get("cid"), h)
                if not q:
                    break
                print(f"  《{m3['song']}》← {bvt} P{p.get('page')} {part[:32]} {q['kbps']}kbps", flush=True)
                if args.dry_run:
                    done += 1
                    break
                dst_dir = AB.AUD_ROOT / "一巡" / f"{m3['date']}_{m3['city'].split('（')[0]}"
                dst_dir.mkdir(parents=True, exist_ok=True)
                safe_part = re.sub(r'[\\/:*?"<>|]', "_", part)[:60]
                safe_owner = re.sub(r'[\\/:*?"<>|]', "_", owner)[:18]
                dst = dst_dir / f"[B站-{safe_owner}]{safe_part}.flac"
                tmp = AB.STAGE / f"{bvt}_P{p.get('page')}.m4a"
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
                row = {"巡次": "一巡", "日期": m3["date"], "城市": m3["city"].split("（")[0],
                       "来源": f"B站-{owner}", "级别": f"A(B站分P {q['kbps']}kbps)",
                       "文件名": dst.name, "目标路径": str(dst),
                       "原始路径": f"https://www.bilibili.com/video/{bvt}?p={p.get('page')}",
                       "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
                       "采样率": "", "位深": "", "码率kbps": None, "时长秒": p.get("duration"), "BV": bvt}
                ws.append([row.get(k) for k in cols])
                wb.save(AB.XLSX)
                done += 1
                need.pop(hit, None)
                break
            time.sleep(1.5)
        time.sleep(3)
    wb.save(AB.XLSX)
    print(f"\n顺着 UP 空间补到 {done} 首", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
