#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""listen_extras.py —— 收听页的“导流/传播”扩展块（QQ 音乐入口、指数足迹、分享文案）

指数只统计 QQ 音乐平台内的真实播放/收藏；B站/短视频播放不计入，
所以收听页要给出「去 QQ 音乐听」的明确入口，并附可复制的分享文案。
"""
from __future__ import annotations

import html
from pathlib import Path

RAW = Path(r"E:\wx\index_records\raw_archive\raw_latest.xlsx")

EXTRA = {
    "多听有益": {
        "qq": "0042NK4I4TOARK",
        "bullets": [
            "全曲最低音 B1（61.7Hz），是王晰录音室里最低的稳定音之一",
            "单曲跨度 2.97 个八度，从 B1 到 B4",
            "2023-01 曾冲到音乐指数 369,883、同时收听 13,840 人",
            "被听众叫「赛博佛经」：百字明 + 心经，低音念诵感",
        ],
        "share": {
            "微博": "王晰《多听有益》——男低音念经，B1 起手。戴耳机，音量别大，低频会托住你。https://y.qq.com/n/ryqq/songDetail/0042NK4I4TOARK",
            "小红书": "睡前 10 分钟，听王晰《多听有益》\n低音下到 B1（61.7Hz），像有人在你耳边念经\n不是玄学，是低频共振\n循环三遍，人会静下来",
            "朋友圈": "推荐一首「赛博佛经」：王晰《多听有益》。低音到 B1，戴耳机听，别外放。",
        },
    },
}

COPY_JS = """<script>
function copySh(btn){
  var el = document.getElementById(btn.getAttribute('data-target'));
  if(!el) return;
  var txt = el.innerText || el.textContent || '';
  if(navigator.clipboard){ navigator.clipboard.writeText(txt).then(function(){ btn.textContent='已复制'; }); }
}
</script>"""


def _index_rows(song: str, n: int = 8) -> list[tuple[str, int, str]]:
    try:
        import pandas as pd
        df = pd.read_excel(RAW, usecols=["song_name", "data_date", "current_index", "current_rank"])
        df = df[df["song_name"].astype(str).str.strip() == song]
        df = df[df["data_date"].astype(str) >= "2026-01-01"].dropna(subset=["current_index"])
        df = df.sort_values("data_date").tail(n)
        out = []
        for _, r in df.iterrows():
            rk = int(r["current_rank"]) if pd.notna(r["current_rank"]) else "—"
            out.append((str(r["data_date"])[:10], int(r["current_index"]), str(rk)))
        return out
    except Exception:
        return []


def build_extra(song: str) -> str:
    e = EXTRA.get(song)
    if not e:
        return ""
    qq = e["qq"]
    bullets = "".join("<li>" + html.escape(b) + "</li>" for b in e["bullets"])

    rows = _index_rows(song)
    if rows:
        tr = "".join(
            "<tr><td>" + d + "</td><td>" + str(v) + "</td><td>" + rk + "</td></tr>"
            for d, v, rk in rows)
        hist = ('<h2>指数足迹（2026）</h2>'
                '<table><tr><th>日期</th><th>音乐指数</th><th>全站排名</th></tr>'
                + tr + '</table>'
                '<p class="note">指数只统计 QQ 音乐平台内的真实播放/收藏；B站、短视频播放不计入。'
                '这是它在 2026 年断续回到榜单尾部的记录（100–258 分，排名 3 万–7 万）。</p>')
    else:
        hist = ""

    parts = []
    for i, (k, v) in enumerate((e.get("share") or {}).items()):
        parts.append(
            '<div style="margin:10px 0"><b>' + html.escape(k) + '</b>'
            '<div class="note" id="sh' + str(i) + '" style="white-space:pre-wrap">'
            + html.escape(v) + '</div>'
            '<button onclick="copySh(this)" data-target="sh' + str(i) + '" '
            'style="margin-top:6px;padding:4px 10px;border-radius:6px;border:1px solid #cfe8f7;'
            'background:#eef7fd;cursor:pointer">复制文案</button></div>')
    share_html = "".join(parts)

    return (
        '<h2>去 QQ 音乐听（才算指数）</h2>'
        '<p><a href="https://y.qq.com/n/ryqq/songDetail/' + qq + '" target="_blank" rel="noopener" '
        'style="display:inline-block;background:#31c27c;color:#fff;padding:10px 18px;'
        'border-radius:24px;font-weight:700;text-decoration:none">▶ 在 QQ 音乐打开《' + html.escape(song) + '》</a> '
        '<a href="https://music.163.com/#/search/m/?s=' + html.escape(song) + '%20%E7%8E%8B%E6%99%B0" '
        'target="_blank" rel="noopener" style="margin-left:10px">网易云搜索</a></p>'
        '<p class="note">听完顺手三件事：<b>收藏</b>、<b>加入歌单</b>、<b>分享给一个朋友</b>。'
        '这三件是真实行为，平台会算；循环刷播放不算，可能被判异常。</p>'
        '<h2>为什么值得听</h2><ul>' + bullets + '</ul>' + hist +
        '<h2>分享文案（可直接复制）</h2>' + share_html + COPY_JS
    )
