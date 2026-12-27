#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收集 QQ / 网易云 / 酷狗 / 汽水音乐的王晰歌曲目录（仅元数据，不下载音频）。

设计：
- QQ 读取已有 data/qq_singer_songs.json（699 条）
- 网易云用公开搜索 API（limit 上限 100；高 offset 会回卷，做有限探测）
- 酷狗用 songsearch.kugou.com/song_search_v2（50/页，按歌手 id=91321 精确过滤）
- 汽水没有公开全量搜索 API；只对 data/qishui_seed_ids.json 里的已知 ID
  读取公开 SSR 详情页，结果属于“候选池”，不是全量目录。
输出：data/platform_catalog.json、data/platform_catalog_summary.json。所有请求只取页面/元数据，
不保存播放地址，不下载音频；不带 cookie。"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
try:
    from song_names import norm as canon_norm, canon
except Exception:
    def canon_norm(s):
        return re.sub(r"[\s·、,，.。!！?？\"'“”‘’\-—_/\\|｜（）()\[\]【】]+", "", str(s or "")).lower()
    def canon(s):
        return s

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")

def get_json(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))

def dt_from_ms(ms):
    try:
        n = int(ms)
        if n <= 0:
            return None
        return datetime.fromtimestamp(n / 1000, TZ).strftime("%Y-%m-%d")
    except Exception:
        return None

def dt_from_s(sec):
    try:
        n = int(sec)
        if n <= 0:
            return None
        return datetime.fromtimestamp(n, TZ).strftime("%Y-%m-%d")
    except Exception:
        return None

def version_tags(title, album=""):
    text = f"{title or ''} {album or ''}".lower()
    tags = []
    if re.search(r"伴奏|纯音乐|instrumental|karaoke|ktv|纯享|消音", text):
        tags.append("accompaniment")
    if re.search(r"\(live\)|（live）|现场|演唱会|live\b", text):
        tags.append("live")
    if re.search(r"翻唱|cover|原唱|翻自", text):
        tags.append("cover")
    if re.search(r"remix|dj|mashup", text):
        tags.append("remix")
    if re.search(r"我是歌手|声入人心|天赐的声音|追光吧|经典咏流传|歌手第四季|歌手第", album or ""):
        if "live" not in tags:
            tags.append("live")
    return tags

def row(platform, sid, title, artists, album, url, source, release=None, duration=None, extra=None):
    tags = version_tags(title, album)
    r = {
        "platform": platform,
        "platform_song_id": str(sid),
        "title": title or "",
        "artists": artists or "",
        "album": album or "",
        "release_date": release,
        "duration_s": duration,
        "url": url or "",
        "source": source,
        "fetched_at": NOW,
        "version_tags": tags,
        "version_type": tags[0] if tags else "studio",
        "identity_status": extra.pop("identity_status", "") if extra else "",
    }
    if extra:
        r.update(extra)
    return r

def collect_qq():
    from operational_raw import raw_path
    p = raw_path("qq_catalog", ROOT)
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = []
    for s in d.get("songs", []):
        mid = s.get("mid")
        if not mid:
            continue
        rows.append(row("qqmusic", mid, s.get("name"), s.get("singers"), s.get("album"),
                        f"https://y.qq.com/n/ryqq/songDetail/{mid}",
                        "data/qq_singer_songs.json", None, None,
                        {"identity_status": "existing_site_catalog", "match_source": "qq_mid"}))
    return rows, {"total": d.get("count"), "collected": len(rows)}

def collect_netease(rate=1.0):
    queries = [("王晰", 0, 100), ("王晰", 100, 100), ("王晰", 150, 100), ("王晰", 200, 100),
               ("王晰", 50, 50), ("王晰 新歌", 0, 100), ("王晰 专辑", 0, 100), ("王晰 单曲", 0, 100)]
    found, stats = {}, {"requests": 0, "errors": [], "total_reported": []}
    for kw, offset, limit in queries:
        url = ("https://music.163.com/api/search/get/web?type=1&limit=%d&offset=%d&s=%s"
               % (limit, offset, urllib.parse.quote(kw)))
        try:
            _, d = get_json(url, {"Referer": "https://music.163.com/"})
            stats["requests"] += 1
            if d.get("code") not in (200, None):
                stats["errors"].append({"kw": kw, "offset": offset, "code": d.get("code")})
            res = d.get("result") or {}
            if isinstance(res, dict) and res.get("songCount"):
                stats["total_reported"].append(res.get("songCount"))
            for s in (res.get("songs") or []):
                names = [a.get("name") or "" for a in (s.get("artists") or [])]
                if not any("王晰" in n for n in names):
                    continue
                sid = str(s.get("id"))
                if not sid or sid in found:
                    continue
                a = s.get("album") or {}
                rows = [{"id": x.get("id"), "name": x.get("name")} for x in (s.get("artists") or [])]
                high = any(x.get("id") == 1058098 and x.get("name") == "王晰" for x in rows)
                found[sid] = row("netease", sid, s.get("name"), "/".join(names),
                                 a.get("name", ""), f"https://music.163.com/song?id={sid}",
                                 "music.163.com/api/search/get/web",
                                 dt_from_ms(a.get("publishTime")), (s.get("duration") or 0) / 1000,
                                 {"identity_status": "high_artist_id" if high else "name_match_low_confidence",
                                  "artist_ids": [x.get("id") for x in rows],
                                  "album_id": a.get("id"), "fee": s.get("fee")})
        except Exception as e:
            stats["errors"].append({"kw": kw, "offset": offset, "error": f"{type(e).__name__}: {str(e)[:100]}"})
        time.sleep(rate)
    # 补现有本地目录中查询没覆盖到的 ID（不丢失旧目录）
    oldp = DATA / "netease_catalog.json"
    if oldp.exists():
        old = json.loads(oldp.read_text(encoding="utf-8"))
        for v in (old.get("songs") or {}).values():
            sid = str(v.get("id") or "")
            if sid and sid not in found:
                found[sid] = row("netease", sid, v.get("name"), v.get("artists"), v.get("album"),
                                 f"https://music.163.com/song?id={sid}", "data/netease_catalog.json",
                                 None, None, {"identity_status": "existing_local_catalog"})
    stats["unique"] = len(found)
    return list(found.values()), stats

def collect_kugou(rate=2.0, max_pages=10):
    rows, seen, stats = [], set(), {"requests": 0, "errors": [], "total_reported": None, "pages": 0}
    for page in range(1, max_pages + 1):
        url = ("https://songsearch.kugou.com/song_search_v2?keyword=%s&page=%d&pagesize=50"
               "&platform=WebFilter&userid=-1&clientver=2000&iscorrection=1"
               "&privilege_filter=0&filter=10" % (urllib.parse.quote("王晰"), page))
        try:
            _, d = get_json(url, {"Referer": "https://www.kugou.com/"})
            stats["requests"] += 1
            data = d.get("data") or {}
            if stats["total_reported"] is None:
                stats["total_reported"] = data.get("total")
            lists = data.get("lists") or []
            if not lists:
                break
            stats["pages"] = page
            for s in lists:
                singers = s.get("Singers") or []
                if not any(str(x.get("id")) == "91321" or x.get("name") == "王晰" for x in singers):
                    continue
                h = (s.get("FileHash") or s.get("HQFileHash") or "").lower()
                if not h or h in seen:
                    continue
                seen.add(h)
                names = [x.get("name") or "" for x in singers]
                rows.append(row("kugou", h, s.get("SongName"), "/".join(names),
                                s.get("AlbumName"), f"https://www.kugou.com/song/#hash={h}",
                                "songsearch.kugou.com/song_search_v2",
                                s.get("PublishDate") or None, s.get("Duration"),
                                {"identity_status": "singer_id_91321",
                                 "audio_id": s.get("Audioid"), "album_audio_id": s.get("MixSongID"),
                                 "album_id": s.get("AlbumID"), "suffix": s.get("Suffix"),
                                 "group_count": len(s.get("Grp") or []),
                                 "quality": {"hq": bool(s.get("HQFileHash")), "sq": bool(s.get("SQFileHash"))}}))
        except Exception as e:
            stats["errors"].append({"page": page, "error": f"{type(e).__name__}: {str(e)[:100]}"})
        time.sleep(rate)
    stats["unique"] = len(rows)
    return rows, stats

def collect_kugou_mobile(rate=1.5):
    """Web 搜索只翻到 page 9（page 10 返回空），用移动接口 30/页补足。"""
    rows, seen, stats = [], set(), {"requests": 0, "errors": [], "total_reported": None}
    for page in range(1, 17):
        url = ("https://mobiles.kugou.com/api/v3/search/song?keyword=%s&page=%d"
               "&pagesize=30&showtype=1" % (urllib.parse.quote("王晰"), page))
        try:
            _, d = get_json(url, {"Referer": "https://www.kugou.com/"})
            stats["requests"] += 1
            data = d.get("data") or {}
            if stats["total_reported"] is None:
                stats["total_reported"] = data.get("total")
            lists = data.get("info") or []
            if not lists:
                break
            for s in lists:
                tokens = re.split(r"[、/&,，]", s.get("singername") or "")
                if "王晰" not in [x.strip() for x in tokens]:
                    continue
                h = (s.get("hash") or "").lower()
                if not h or h in seen:
                    continue
                seen.add(h)
                rows.append(row("kugou", h, s.get("songname"), s.get("singername"),
                                s.get("album_name"), f"https://www.kugou.com/song/#hash={h}",
                                "mobiles.kugou.com/api/v3/search/song",
                                s.get("publish_time") or None, s.get("duration"),
                                {"identity_status": "singer_token_exact",
                                 "audio_id": s.get("audio_id"), "album_audio_id": s.get("album_audio_id"),
                                 "album_id": s.get("album_id"), "suffix": ""}))
        except Exception as e:
            stats["errors"].append({"page": page, "error": f"{type(e).__name__}: {str(e)[:100]}"})
        time.sleep(rate)
    stats["unique"] = len(rows)
    return rows, stats

def parse_qishui_html(html):
    marker = "_ROUTER_DATA ="
    i = html.find(marker)
    if i < 0:
        raise RuntimeError("no _ROUTER_DATA")
    i = html.find("{", i + len(marker))
    obj, _ = json.JSONDecoder().raw_decode(html[i:])
    ld = obj.get("loaderData") or {}
    page = None
    for k, v in ld.items():
        if isinstance(v, dict) and "audioWithLyricsOption" in v:
            page = v
            break
    if not page:
        raise RuntimeError("no song page")
    a = page.get("audioWithLyricsOption") or {}
    ti = a.get("trackInfo") or {}
    artists = ti.get("artists") or []
    names = [x.get("name") or "" for x in artists] or [a.get("artistName") or ""]
    album = ti.get("album") or {}
    return {
        "sid": str(a.get("track_id") or page.get("track_id") or ""),
        "title": a.get("trackName") or ti.get("name") or "",
        "artists": names,
        "album": album.get("name") or "",
        "album_id": album.get("id") or a.get("album_id"),
        "release": dt_from_s(album.get("release_date")),
        "duration": a.get("duration"),
        "genre": a.get("genre_tag") or ti.get("genre") or "",
        "url": f"https://www.douyin.com/qishui/song/{a.get('track_id') or page.get('track_id')}",
    }

def collect_qishui(rate=0.8):
    p = DATA / "qishui_seed_ids.json"
    if not p.exists():
        return [], {"skipped": "no seed"}
    seed = json.loads(p.read_text(encoding="utf-8")).get("items") or []
    rows, stats = [], {"requests": 0, "verified": 0, "errors": []}
    for it in seed:
        sid = str(it.get("song_id") or "")
        if not sid:
            continue
        try:
            req = urllib.request.Request(it.get("url") or f"https://www.douyin.com/qishui/song/{sid}",
                                         headers={"User-Agent": UA})
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
            stats["requests"] += 1
            x = parse_qishui_html(html)
            if not any("王晰" in n for n in x["artists"]):
                stats["errors"].append({"id": sid, "error": "artist_not_wangxi"})
                continue
            stats["verified"] += 1
            rows.append(row("qishui", x["sid"] or sid, x["title"], "/".join(x["artists"]), x["album"],
                            x["url"], "www.douyin.com/qishui/song 公开 SSR",
                            x["release"], x["duration"],
                            {"identity_status": "public_ssr_verified",
                             "genre": x["genre"], "album_id": x["album_id"]}))
        except Exception as e:
            stats["errors"].append({"id": sid, "error": f"{type(e).__name__}: {str(e)[:120]}"})
        time.sleep(rate)
    return rows, stats

def attach_site_match(rows):
    meta = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8")) if (DATA / "songs_meta.json").exists() else {}
    songs = meta.get("songs") or {}
    by_norm = {canon_norm(k): k for k in songs}
    by_norm.update({canon_norm(v.get("name")): k for k, v in songs.items() if v.get("name")})
    for r in rows:
        key = None
        method = ""
        n = canon_norm(r.get("title") or "")
        if n in by_norm:
            key, method = by_norm[n], "norm"
        elif n and canon_norm(canon(r.get("title") or "")) in by_norm:
            key, method = by_norm[canon_norm(canon(r.get("title") or ""))], "canon"
        r["site_key"] = key
        r["site_name"] = songs.get(key, {}).get("name") if key else None
        r["match_method"] = method
        r["match_confidence"] = "high" if key else "unmatched"
        r["include_site"] = (bool(key)
                             or r.get("platform") in ("qqmusic", "kugou")
                             or r.get("identity_status") in ("high_artist_id", "singer_id_91321", "public_ssr_verified"))
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-qishui", action="store_true")
    ap.add_argument("--qishui", action="store_true", help="尝试汽水种子 SSR（36 次请求）")
    ap.add_argument("--out", default=None, help="Optional private export outside website root")
    args = ap.parse_args()
    from operational_raw import raw_path, raw_and_project
    raw_path("platform_catalog", ROOT)
    raw_path("qq_catalog", ROOT)
    if args.out and Path(args.out).resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Raw export must be outside website root")
    qq, qs = collect_qq()
    ne, ns = collect_netease()
    kg, ks = collect_kugou()
    kg_mobile, kms = collect_kugou_mobile()
    seen_k = {(r["platform"], r["platform_song_id"]) for r in kg}
    for r in kg_mobile:
        if (r["platform"], r["platform_song_id"]) not in seen_k:
            kg.append(r)
            seen_k.add((r["platform"], r["platform_song_id"]))
    ks["mobile"] = kms
    qs_rows, qss = ([], {"skipped": True})
    if args.qishui:
        qs_rows, qss = collect_qishui()
    rows = attach_site_match(qq + ne + kg + qs_rows)
    counts = {}
    for p in ("qqmusic", "netease", "kugou", "qishui"):
        sub = [r for r in rows if r["platform"] == p]
        counts[p] = {"rows": len(sub), "site_matched": sum(1 for r in sub if r["site_key"]),
                     "include_site": sum(1 for r in sub if r["include_site"]),
                     "extras": sum(1 for r in sub if r["include_site"] and not r["site_key"])}
    out = {
        "schema": "platform_catalog/v1",
        "generated_at": NOW,
        "note": "各平台歌曲目录；平台 ID 独立，不与 QQ mid 混用。汽水只有已知 song_id 种子，非全量。仅元数据，不保存音频地址。",
        "platforms": {
            "qqmusic": {"name": "QQ音乐", "coverage": "existing_full", **qs, "stats": qs},
            "netease": {"name": "网易云音乐", "coverage": "public_search_best_effort", "stats": ns},
            "kugou": {"name": "酷狗音乐", "coverage": "public_search_pages_web+mobile", "stats": ks},
            "qishui": {"name": "汽水音乐", "coverage": "seed_ids_only_not_full", "stats": qss},
        },
        "counts": counts,
        "rows": rows,
    }
    raw_bytes = json.dumps(out, ensure_ascii=False, indent=1).encode("utf8")
    if args.out:
        Path(args.out).write_bytes(raw_bytes)
    else:
        raw_and_project("platform_catalog", raw_bytes, ROOT)
    summary = {"generated_at": NOW, "counts": counts, "stats": {"netease": ns, "kugou": ks, "qishui": qss}}
    (DATA / "platform_catalog_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"counts": counts, "stats": summary["stats"]}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
