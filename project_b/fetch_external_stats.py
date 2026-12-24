#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_external_stats.py —— 抓「王晰」外部官方实时数据，并留存历史档案

产出：
  data/external_stats.json                        看板面板用（最新一次）
  E:\\wx\\index_records\\外部数据档案\\daily\\YYYY-MM-DD.json   每日完整快照
  E:\\wx\\index_records\\外部数据档案\\daily\\YYYY-MM-DD.csv    当日逐曲明细
  E:\\wx\\index_records\\外部数据档案\\README.md                档案说明

抓取口径：
  微博  uid=1292815744（官方账号）：粉丝/关注/微博数 + 最近 3 条微博互动
  B站   mid=3493257487059302（王晰Elvis）：粉丝 + 官方投稿最近 3 条播放/弹幕/点赞
  QQ音乐 官方日表快照：当日有指数曲目、排名、历史成绩（榜单/在榜期数/最高排名），
         并用 albums.json 关联专辑与发行年月，识别「长尾曲目」
"""
from __future__ import annotations

import csv
import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
OUT = DATA / "external_stats.json"
ARCH = Path(r"E:\wx\index_records\外部数据档案")
COOKIE = Path(r"E:\wx\私有工具\realtime_cookies\weibo_cookie.json")
COOKIE_SRC = Path(r"E:\wx\index_records\wb.txt")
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


def weibo(cookie: str) -> dict:
    if not cookie:
        return {"error": "无 cookie"}
    h = {"User-Agent": UA, "Referer": "https://weibo.com/", "Cookie": cookie}
    d = get_json(f"https://weibo.com/ajax/profile/info?uid={WEIBO_UID}", h)
    u = ((d.get("data") or {}).get("user") or {})
    out = {"followers": u.get("followers_count"), "following": u.get("friends_count"),
           "posts": u.get("statuses_count"), "name": u.get("screen_name")}
    if not u:
        out["error"] = d.get("_err") or "接口无数据"
        return out
    # 最近微博
    m = get_json(f"https://weibo.com/ajax/statuses/mymblog?uid={WEIBO_UID}&page=1&feature=0", h)
    posts = []
    for it in ((m.get("data") or {}).get("list") or [])[:3]:
        posts.append({
            "text": re.sub(r"<[^>]+>", "", str(it.get("text_raw") or it.get("text") or ""))[:80],
            "created": it.get("created_at"),
            "reposts": it.get("reposts_count"), "comments": it.get("comments_count"),
            "likes": it.get("attitudes_count"),
        })
    out["latest_posts"] = posts
    return out


def bili() -> dict:
    h = {"User-Agent": UA, "Referer": "https://www.bilibili.com"}
    d = get_json(f"https://api.bilibili.com/x/relation/stat?vmid={BILI_MID}", h)
    out = {"followers": (d.get("data") or {}).get("follower")}
    info = get_json(f"https://api.bilibili.com/x/space/acc/info?mid={BILI_MID}", h)
    if (info.get("data") or {}):
        out["name"] = info["data"].get("name")
        out["level"] = info["data"].get("level")
        out["sign"] = str(info["data"].get("sign") or "")[:60]
    videos = []
    try:
        s = json.loads(BILI_SUMMARY.read_text(encoding="utf-8"))
        official = [x for x in s.get("items", []) if x.get("owner") == "王晰Elvis"]
        official.sort(key=lambda x: str(x.get("pubdate") or ""), reverse=True)
        for v in official[:3]:
            bv = v.get("bvid")
            if not bv:
                continue
            j = get_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bv}", h)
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

    # 发行信息
    rel = {}
    try:
        alb = json.loads((DATA / "albums.json").read_text(encoding="utf-8"))
        for a in alb.get("albums") or []:
            for s in a.get("songs") or []:
                rel[str(s.get("title") or "").strip()] = {"album": a.get("name"), "release": a.get("release")}
    except Exception:
        pass

    songs = []
    for r in rows:
        name = str(r.get("song") or "").strip()
        hist = str(r.get("history") or "")
        boards = []
        for seg in re.split(r"[；;]", hist):
            m = re.search(r"([^\s；;]+)\s*历史在榜\s*(\d+)\s*期\s*最高排名\s*(\d+)", seg)
            if m:
                boards.append({"board": m.group(1), "terms": int(m.group(2)), "best": int(m.group(3))})
            else:
                m2 = re.search(r"([^\s；;]+)\s*当期排名\s*(\d+)", seg)
                if m2:
                    boards.append({"board": m2.group(1), "terms": 0, "best": int(m2.group(2))})
        terms = sum(b["terms"] for b in boards)
        best = min([b["best"] for b in boards], default=None)
        info = rel.get(name) or {}
        year = (str(info.get("release") or "")[:4] or None)
        songs.append({
            "song": name, "index": r.get("index"), "rank": r.get("rank"),
            "album": info.get("album"), "release": info.get("release"), "year": year,
            "boards": boards, "terms": terms, "best_rank": best,
            "long_tail": terms >= 20,
        })
    songs.sort(key=lambda x: x.get("index") or 0, reverse=True)
    top = [{"song": s["song"], "index": s["index"], "rank": s["rank"], "year": s["year"], "album": s["album"]} for s in songs[:5]]
    best1 = [s for s in songs if s["best_rank"] == 1]
    long_tail = sorted([s for s in songs if s["long_tail"]], key=lambda x: -x["terms"])
    # Only terminal-provenanced rows can represent the verified source day.
    # A failed catch-up must not masquerade as a fresh day even though latest good rows remain.
    try:
        st=json.loads((DATA/"qq_index_snapshot_status.json").read_text("utf8"))
    except (OSError,ValueError):st={}
    row_sha=rows[0].get("source_sha256") if rows else None
    state="ok" if rows and st.get("status")=="ok" and row_sha and all(x.get("source_sha256")==row_sha and x.get("date")==st.get("published_data_day") for x in rows) and row_sha==st.get("source_sha256") else "incomplete" if st.get("status")=="incomplete" else "legacy_unverified"
    return {"date": rows[0].get("date") if rows else None, "songs": len(rows),
            "snapshot_status":state,"terminal_source_sha256":row_sha,"terminal_data_day":rows[0].get("date") if row_sha else None,
            "terms": sum(s["terms"] for s in songs),
            "best_rank": min([s["best_rank"] for s in songs if s["best_rank"]], default=None),
            "top": top, "best1": [(s["song"], [b["board"] for b in s["boards"] if b["best"] == 1]) for s in best1],
            "long_tail": [{"song": s["song"], "terms": s["terms"], "year": s["year"], "album": s["album"]} for s in long_tail],
            "detail": songs}


def archive(stats: dict) -> None:
    day = datetime.now().strftime("%Y-%m-%d")
    (ARCH / "daily").mkdir(parents=True, exist_ok=True)
    (ARCH / "daily" / f"{day}.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    # 逐曲 CSV
    with (ARCH / "daily" / f"{day}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "song", "index", "rank", "album", "release_year", "terms", "best_rank", "long_tail"])
        for s in (stats.get("qq") or {}).get("detail") or []:
            w.writerow([day, s["song"], s["index"], s["rank"], s.get("album") or "", s.get("year") or "",
                        s["terms"], s.get("best_rank") or "", "Y" if s["long_tail"] else ""])
    # 指标序列（追历史用）
    hist_csv = ARCH / "metrics_history.csv"
    new = not hist_csv.exists()
    with hist_csv.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "weibo_followers", "weibo_posts", "bili_followers", "qq_songs", "qq_terms", "qq_best_rank"])
        w.writerow([day, (stats.get("weibo") or {}).get("followers"), (stats.get("weibo") or {}).get("posts"),
                    (stats.get("bili") or {}).get("followers"), (stats.get("qq") or {}).get("songs"),
                    (stats.get("qq") or {}).get("terms"), (stats.get("qq") or {}).get("best_rank")])
    if not (ARCH / "README.md").exists():
        (ARCH / "README.md").write_text(
            "# 王晰 · 外部数据档案\n\n"
            "- `daily/YYYY-MM-DD.json`：当天微博/B站/QQ音乐指数与历史成绩完整快照\n"
            "- `daily/YYYY-MM-DD.csv`：当天逐曲明细（指数/排名/专辑/发行年/在榜期数/最高排名/长尾）\n"
            "- `metrics_history.csv`：按日追加的核心指标序列（粉丝、在榜期数等）\n\n"
            "抓取脚本：`D:\\wx409.github.io\\project_b\\fetch_external_stats.py`（每日 00:15 任务）\n"
            "cookie：微博 `E:\\wx\\私有工具\\realtime_cookies\\weibo_cookie.json`；过期时脚本会在 `weibo.error` 记录，需重新登录微博导出。\n",
            encoding="utf-8")


def main() -> int:
    cookie = ""
    # 2026-12-18：wb.txt 是人工粘贴的最新源；realtime/proxy 的 JSON 只有跑
    # tools/sync_weibo_cookie.py 才会更新。这里优先读 wb.txt，避免 00:15
    # 雷达任务用到 12-10 的旧副本而误报 cookie 过期。
    if COOKIE_SRC.exists():
        try:
            raw = COOKIE_SRC.read_text(encoding="utf-8", errors="ignore").strip()
            cookie = raw[7:].strip() if raw.lower().startswith("cookie:") else raw
        except Exception:
            cookie = ""
    if not cookie and COOKIE.exists():
        try:
            cookie = json.loads(COOKIE.read_text(encoding="utf-8")).get("cookie", "")
        except Exception:
            cookie = ""
    stats = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
             "weibo": weibo(cookie), "bili": bili(), "qq": qq()}
    OUT.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    # cookie 过期/接口失败 → 站内通知（不静默）
    w = stats.get("weibo") or {}
    if w.get("error") or (w.get("followers") in (None, 0)):
        try:
            import subprocess, sys as _s
            _s.run([_s.executable, "-X", "utf8", str(ROOT / "project_b" / "notify.py"),
                    "微博数据抓取失败（cookie 可能过期）",
                    "请重新登录 weibo.com 导出 cookie 覆盖 E:\\wx\\私有工具\\realtime_cookies\\weibo_cookie.json（格式 {\"cookie\": \"...\"}）。"
                    "本次 external_stats 已跳过微博字段，其余数据照常。"],
                   cwd=str(ROOT), capture_output=True)
        except Exception:
            pass
    archive(stats)
    w, b, q = stats["weibo"], stats["bili"], stats["qq"]
    print(f"微博 粉丝 {w.get('followers')}（{w.get('error','OK')}）｜B站 粉丝 {b.get('followers')}｜"
          f"QQ 在榜 {q.get('songs')} 首 / 历史 {q.get('terms')} 期 / 最高第 {q.get('best_rank')}")
    if q.get("best1"):
        print("  历史第 1：", "、".join(f"{s}（{'/'.join(bd)}）" for s, bd in q["best1"]))
    if q.get("long_tail"):
        print("  长尾：", "、".join(f"{x['song']}({x['terms']}期)" for x in q["long_tail"][:5]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
