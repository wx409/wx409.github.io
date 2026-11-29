#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""weibo_video_fetch.py —— 抓微博帖子里的一组视频，抽音频入「最优音频」

用户场景（2026-11-29）：广州「回」六巡，上半场 6 条 / 下半场 8 条视频在两条微博里。
处理：
  1 调 m.weibo.cn 详情接口拿帖子与视频直链
  2 逐条下载 → ffmpeg 抽 FLAC（44.1k/16bit 起点，不改采样率）
  3 落到 最优音频\\<巡次>\\<日期_城市>\\[微博-<作者>]<上/下半场>_<序号>.flac
  4 登 Excel（来源=微博-<作者>，备注写原帖与"曲名待补"，后续可人工补名）

用法：
  python -X utf8 project_b/weibo_video_fetch.py --mid 5338768493512616 --tour 六巡 --date 20260823 --city 广州 --part 上半场
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
sys.path.insert(0, str(ROOT / "project_b"))
import importlib.util


def load(n, p):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AB = load("ab", str(ROOT / "project_b" / "bili_best_fetch.py"))
COOKIE_FILE = Path(r"E:\wx\私有工具\weibo_cookies.txt")
BAD = re.compile(r'[\\/:*?"<>|]')


def headers():
    ck = COOKIE_FILE.read_text(encoding="utf-8", errors="ignore").strip()
    ck = re.sub(r"^(Cookie:|cookie:)\s*", "", ck).replace("\n", "; ").strip()
    return {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
            "Cookie": ck, "Referer": "https://m.weibo.cn/"}


def get_json(url, h):
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def post_videos(mid, h):
    """返回 (作者, [视频直链...], 正文摘要)"""
    urls = [
        f"https://m.weibo.cn/statuses/show?id={mid}",
        f"https://m.weibo.cn/api/statuses/show?id={mid}",
        f"https://m.weibo.cn/detail/{mid}",
    ]
    for u in urls:
        try:
            j = get_json(u, h)
        except Exception:
            continue
        data = j.get("data") if isinstance(j, dict) and "data" in j else j
        if not isinstance(data, dict):
            continue
        author = ((data.get("user") or {}).get("screen_name")) or "微博"
        text = re.sub(r"<[^>]+>", "", str(data.get("text") or ""))[:80]
        vids = []
        pi = data.get("page_info") or {}
        # 单条视频
        mi = pi.get("media_info") or {}
        for k in ("stream_url_hd", "stream_url"):
            if mi.get(k):
                vids.append(mi[k]); break
        for it in (mi.get("playback_list") or []):
            u2 = ((it.get("play_info") or {}).get("url"))
            if u2:
                vids.append(u2)
        # 多视频：mix_media_info / pics 里带 video
        mix = data.get("mix_media_info") or {}
        for item in (mix.get("items") or []):
            mi2 = (item.get("data") or {}).get("media_info") or item.get("media_info") or {}
            for k in ("stream_url_hd", "stream_url"):
                if mi2.get(k):
                    vids.append(mi2[k]); break
            for it in (mi2.get("playback_list") or []):
                u3 = ((it.get("play_info") or {}).get("url"))
                if u3:
                    vids.append(u3)
        if vids:
            # 去重保序
            seen, out = set(), []
            for v in vids:
                if v not in seen:
                    seen.add(v); out.append(v)
            return author, out, text
    return "", [], ""


def resolve_tcn(link, h):
    """把 t.cn 短链跳转成真实微博状态页，返回 status id（失败返回空）。"""
    import urllib.request as _u
    try:
        req = _u.Request(link, headers={"User-Agent": h["User-Agent"]})
        with _u.urlopen(req, timeout=30) as r:
            final = r.geturl()
    except Exception:
        return ""
    m = re.search(r"(?:status|detail)/(\d{10,})", final)
    if m:
        return m.group(1)
    m = re.search(r"m\.weibo\.cn/(\d{10,})", final)
    return m.group(1) if m else ""


def videos_of_status(sid, h):
    j = get_json(f"https://m.weibo.cn/statuses/show?id={sid}", h)
    d = j.get("data") or {}
    out = []
    pi = d.get("page_info") or {}
    mi = pi.get("media_info") or {}
    for k in ("stream_url_hd", "stream_url"):
        if mi.get(k):
            out.append(mi[k]); break
    for it in (mi.get("playback_list") or []):
        u = ((it.get("play_info") or {}).get("url"))
        if u:
            out.append(u)
    return out


def html_videos(mid, h):
    """从 m.weibo.cn 详情页 HTML 提取全部视频**完整**直链（含 ssig 等签名），按清晰度择优。"""
    import urllib.request as _u
    import html as _html
    try:
        req = _u.Request(f"https://m.weibo.cn/detail/{mid}",
                         headers={"User-Agent": h["User-Agent"], "Cookie": h.get("Cookie", "")})
        page = _u.urlopen(req, timeout=40).read().decode("utf-8", "ignore")
    except Exception:
        return []
    raw = re.findall(r'https://f\.video\.weibocdn\.com/o0/[^"\\\s]+', page)
    best, order = {}, []
    for u in raw:
        u = _html.unescape(u).replace("\\u0026", "&")
        m2 = re.search(r"/o0/([A-Za-z0-9]+)\.mp4\?label=([a-z0-9_]+)", u)
        if not m2:
            continue
        base, label = m2.group(1), m2.group(2)
        score = {"mp4_1080p": 4, "mp4_720p": 3, "mp4_hd": 2, "mp4_sd": 1}.get(label, 0)
        if base not in best:
            best[base] = (score, u); order.append(base)
        elif score > best[base][0]:
            best[base] = (score, u)
    return [best[b][1] for b in order]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mid", required=True)
    ap.add_argument("--tour", default="六巡")
    ap.add_argument("--date", required=True)
    ap.add_argument("--city", required=True)
    ap.add_argument("--part", default="")
    args = ap.parse_args()

    h = headers()
    author, vids, text = post_videos(args.mid, h)
    # 多视频帖：mix_media_ids 是一串 t.cn 短链，逐个解析出视频
    try:
        _j = get_json(f"https://m.weibo.cn/statuses/show?id={args.mid}", h)
        _d = _j.get("data") or {}
        _ids = _d.get("mix_media_ids") or []
        if _ids:
            extra = []
            for _lnk in _ids:
                sid = resolve_tcn(_lnk, h)
                if not sid:
                    continue
                for u in videos_of_status(sid, h):
                    if u not in extra:
                        extra.append(u)
            if extra:
                vids = extra
                author = author or ((_d.get("user") or {}).get("screen_name")) or "微博"
    except Exception as _e:
        print("多视频解析异常:", _e)
    print(f"帖子 {args.mid} | 作者 {author} | 视频 {len(vids)} 条 | 正文: {text[:50]}", flush=True)
    if len(vids) <= 1:
        hv = html_videos(args.mid, h)
        if hv:
            vids = hv
            print(f"从详情页解析到 {len(hv)} 条视频", flush=True)
    if not vids:
        print("没有解析到视频直链（可能需要登录态或接口变化）")
        return 1

    from openpyxl import load_workbook
    wb = load_workbook(AB.XLSX)
    ws = wb["最优音频"]
    cols = [c.value for c in ws[1]]
    d = AB.AUD_ROOT / args.tour / f"{args.date}_{args.city}"
    d.mkdir(parents=True, exist_ok=True)
    got = 0
    for i, url in enumerate(vids, 1):
        tag = f"{args.part}_{i:02d}" if args.part else f"{i:02d}"
        dst = d / f"[微博-{BAD.sub('_', author)[:16]}]{tag}.flac"
        if dst.exists():
            continue
        tmp = AB.STAGE / f"weibo_{args.mid}_{i}.mp4"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": h["User-Agent"], "Referer": "https://weibo.com/", "Cookie": h.get("Cookie", "")})
            with urllib.request.urlopen(req, timeout=180) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except Exception as e:
            print(f"  [{i}] 下载失败 {e}", flush=True)
            continue
        rr = subprocess.run([str(AB.FFMPEG), "-y", "-loglevel", "error", "-i", str(tmp),
                             "-vn", "-c:a", "flac", str(dst)], capture_output=True)
        if rr.returncode != 0:
            print(f"  [{i}] 抽音轨失败", flush=True)
            continue
        row = {"巡次": args.tour, "日期": args.date, "城市": args.city, "来源": f"微博-{author}",
               "级别": "中控台/微博直出", "文件名": dst.name, "目标路径": str(dst),
               "原始路径": f"https://m.weibo.cn/detail/{args.mid}",
               "大小MB": round(dst.stat().st_size / 1048576, 1), "格式": "flac",
               "采样率": "", "位深": "", "码率kbps": None, "时长秒": "", "BV": "",
               "备注": f"{args.part}第{i}条；曲名待补；原帖 {args.mid}"}
        ws.append([row.get(c) for c in cols])
        wb.save(AB.XLSX)
        got += 1
        print(f"  ✓ [{i}] {dst.name}", flush=True)
    wb.save(AB.XLSX)
    print(f"完成 {got} 条 -> {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
