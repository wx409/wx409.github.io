#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_external_stats.py —— 抓「王晰」的外部官方实时数据（微博/B站/QQ音乐）

输出 data/external_stats.json，供 analysis-board 的「官方数据雷达」面板读取：
  weibo: 粉丝数 / 关注 / 微博数（官方账号 uid 1292815744）
  bili : 官方账号粉丝数（mid 3493257487059302）+ 最近 3 条官方投稿的播放/弹幕/点赞
  qq   : 当日有指数曲目数、历史在榜期数合计、历史最高排名

体积小、每天都可跑；失败项留空并记 error，不伪造数字。
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
OUT = DATA / "external_stats.json"
COOKIE = Path(r"E:\wx\私有工具\realtime_cookies\weibo_cookie.json")
BILI_SUMMARY = Path(r"E:\wx\论文素材_王晰作传\B站\官方空间\bilibili_summary.json")
WEIBO_UID = "1292815744"
BILI_MID = "3493257487059302"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def get_json(url: str, headers: dict) -> dict:
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20)
        return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        return {"_err": str(e)[:120]}


def weibo() -> dict:
    if not COOKIE.exists():
        return {"error": "无 cookie"}
    cookie = json.loads(COOKIE.read_text(encoding="utf-8")).get("cookie", "")
    d = get_json(f"https://weibo.com/ajax/profile/info?uid={WEIBO_UID}",
                 {"User-Agent": UA, "Referer": "https://weibo.com/", "Cookie": cookie})
    u = ((d.get("data") or {}).get("user") or {})
    if not u:
        return {"error": d.get("_err") or "接口无数据"}
    return {"name": u.get("screen_name"), "followers": u.get("followers_count"),
            "following": u.get("friends_count"), "posts": u.get("statuses_count")}


def bili() -> dict:
    d = get_json(f"https://api.bilibili.com/x/relation/stat?vmid={BILI_MID}",
                 {"User-Agent": UA, "Referer": "https://www.bilibili.com"})
    out = {"followers": (d.get("data") or {}).get("follower")}
    videos = []
    try:
        s = json.loads(BILI_SUMMARY.read_text(encoding="utf-8"))
        official = [x for x in s.get("items", []) if x.get("owner") == "王晰Elvis"]
        official.sort(key=lambda x: str(x.get("pubdate") or ""), reverse=True)
        for v in official[:3]:
            bv = v.get("bvid")
            if not bv:
                continue
            j = get_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}",
                         {"User-Agent": UA, "Referer": "https://www.bilibili.com"})
            st = (j.get("data") or {}).get("stat") or {}
            videos.append({"bvid": bv, "title": v.get("title"), "date": v.get("pubdate"),
                           "view": st.get("view"), "danmaku": st.get("danmaku"), "like": st.get("like")})
    except Exception as e:
        out["error"] = str(e)[:120]
    out["videos"] = videos
    return out


def qq() -> dict:
    p = DATA / "qq_index_live.json"
    if not p.exists():
        return {"error": "无快照"}
    rows = [r for r in json.loads(p.read_text(encoding="utf-8")) if isinstance(r.get("index"), (int, float))]
    total_terms = 0
    best_rank = None
    for r in rows:
        h = str(r.get("history") or "")
        for m in re.finditer(r"历史在榜\s*(\d+)\s*期", h):
            total_terms += int(m.group(1))
        for m in re.finditer(r"最高排名\s*(\d+)", h):
            n = int(m.group(1))
            best_rank = n if best_rank is None else min(best_rank, n)
    return {"songs": len(rows), "terms": total_terms, "best_rank": best_rank,
            "date": rows[0].get("date") if rows else None}


def main() -> int:
    stats = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
             "weibo": weibo(), "bili": bili(), "qq": qq()}
    OUT.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    w = stats["weibo"]; b = stats["bili"]; q = stats["qq"]
    print(f"微博 粉丝 {w.get('followers')} ｜ B站 粉丝 {b.get('followers')} ｜ "
          f"QQ 在榜 {q.get('songs')} 首，历史在榜 {q.get('terms')} 期，最高第 {q.get('best_rank')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
