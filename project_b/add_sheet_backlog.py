#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""add_sheet_backlog.py —— 把「曲谱_网友扒谱」里"有谱未测"的歌接进音域分析待测清单

输入：
  E:\\wx\\论文素材_王晰作传\\曲谱_网友扒谱\\未测曲目.json      （32 首，来自 index.json 的谱子集合）
  E:\\wx\\论文素材_王晰作传\\音域分析\\待测清单.json          （音域分析的唯一待测队列）
输出：
  向 待测清单.json 追加 {album:"网友扒谱·待测", title, mid, note}，按 mid / 规范化歌名去重

mid 解析：QQ 音乐公开搜索接口（client_search_cp），只保留演唱者含「王晰」的结果，
优先「歌名完全一致」（不含 Live/伴奏版本），其次 Live 版；排除 伴奏/纯音乐/AI/混剪。
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SRC = Path(r"E:\wx\论文素材_王晰作传\曲谱_网友扒谱\未测曲目.json")
TARGET = Path(r"E:\wx\论文素材_王晰作传\音域分析\待测清单.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
BAD = ("伴奏", "纯音乐", "AI", "混剪", "消音", "人声增强", "音频重制", "翻唱")
ALBUM = "网友扒谱·待测"
NOTE = "谱子存档有、站内无实测；谱来源：微博@7087121910（授权转载，仅本地留存）"


def norm(s: str) -> str:
    s = re.sub(r"[（(].*?[）)]", "", str(s or ""))
    s = re.sub(r"[\s·、,，.。-]", "", s)
    return s.lower()


def search(title: str) -> list[dict]:
    out = []
    for q in (f"{title} 王晰", title):
        url = ("https://c.y.qq.com/soso/fcgi-bin/client_search_cp?format=json&cr=1&t=0&aggr=1&n=10&p=1&w="
               + urllib.parse.quote(q))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://y.qq.com/"})
            j = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore"))
        except Exception:
            continue
        for s in (j.get("data", {}).get("song", {}).get("list") or []):
            singers = [x.get("name") or "" for x in (s.get("singer") or [])]
            if not any("王晰" in x for x in singers):
                continue
            name = s.get("songname") or s.get("name") or ""
            if any(b in name for b in BAD):
                continue
            out.append({"title": name, "mid": s.get("songmid") or s.get("mid") or "",
                        "album": s.get("albumname") or ""})
        if out:
            break
        time.sleep(0.4)
    return out


def pick(title: str, cands: list[dict]) -> dict | None:
    if not cands:
        return None
    nt = norm(title)
    exact = [c for c in cands if norm(c["title"]) == nt]
    if exact:
        # 完全同名优先非 Live/现场版本
        exact.sort(key=lambda c: ("live" in c["title"].lower() or "现场" in c["title"]))
        return exact[0]
    fuzzy = [c for c in cands if nt in norm(c["title"]) or norm(c["title"]) in nt]
    return fuzzy[0] if fuzzy else None


def main() -> int:
    titles = json.loads(SRC.read_text(encoding="utf-8"))["untested"]
    data = json.loads(TARGET.read_text(encoding="utf-8"))
    items = data.setdefault("items", [])
    have_mid = {str(i.get("mid") or "") for i in items}
    have_title = {norm(i.get("title")) for i in items}

    added, dup, missing = [], [], []
    for t in titles:
        c = pick(t, search(t))
        if not c:
            # QQ 找不到王晰版本：仍然入队（mid 留空，下载器会跳过），标注需另找音源
            if norm(t) not in have_title:
                items.append({"album": ALBUM + "（待找音源）", "title": t, "mid": "",
                              "note": NOTE + "；QQ 未检索到王晰版本，需另找音源"})
                have_title.add(norm(t))
                added.append((t, t, "（待找音源）"))
            missing.append(t)
            continue
        if c["mid"] in have_mid or norm(c["title"]) in have_title:
            dup.append(t)
            continue
        items.append({"album": ALBUM, "title": c["title"], "mid": c["mid"], "note": NOTE})
        have_mid.add(c["mid"])
        have_title.add(norm(c["title"]))
        added.append((t, c["title"], c["mid"]))
        time.sleep(0.15)

    TARGET.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"待测清单 {len(items)} 条｜新增 {len(added)}｜已存在 {len(dup)}｜搜索不到 {len(missing)}")
    for a in added:
        print("  +", a[0], "→", a[1], a[2])
    if missing:
        print("  未找到：", "、".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
