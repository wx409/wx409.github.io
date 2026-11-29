#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paths.py —— 全项目路径的单一事实源

任何脚本都不应再写死绝对路径；从这里导入。
存储结构见 docs/存储迁移与清理_20261129.md：

  D: 仓库      E: 素材（含 junction → F:）      F: 冷数据      G: 备份
"""
from __future__ import annotations

from pathlib import Path

# ── 根 ────────────────────────────────────────────────────────────────
REPO = Path(r"D:\wx409.github.io")
DATA = REPO / "data"
TEMP = REPO / "temp"
DOCS = REPO / "docs"
PROJECT_B = REPO / "project_b"

WX = Path(r"E:\wx")
INDEX = WX / "index_records"
SETLIST_DIR = INDEX / "历次巡演歌单"
SETLIST_XLSX = SETLIST_DIR / "王晰巡演歌单长表_单一事实源.xlsx"

# ── 素材（真实在 E:，部分经 junction 指向 F:）────────────────────────
AUDIO = WX / "王晰巡演_最优音频"
VIDEO_SRC = WX / "王晰巡演_视频源"          # junction → F:\wx_cold\王晰巡演_视频源
ANALYSIS = WX / "论文素材_王晰作传" / "音域分析"
TALK = WX / "论文素材_王晰作传" / "现场talk"
CARDS = WX / "论文素材_王晰作传" / "现场录音-小卡带"
SESSIONS = ANALYSIS / "场次音频"

# ── 冷数据 ────────────────────────────────────────────────────────────
COLD = Path(r"F:\wx_cold")
RECYCLED = COLD / "_recycled"
HTDEMUCS = Path(r"F:\wx_htdemucs")

# ── 备份 ──────────────────────────────────────────────────────────────
BACKUP = Path(r"G:\网站备份")

# ── 清单文件 ──────────────────────────────────────────────────────────
BEST_XLSX = DATA / "最优音频清单.xlsx"
COVERAGE_JSON = DATA / "song_coverage_status.json"
GAP_MD = DATA / "缺口登记.md"
TALK_JSON = DATA / "talk覆盖.json"
BV_LEDGER = DATA / "BV台账.md"
BLACKLIST = DATA / "ingest_blacklist.json"
DUR_CACHE = TEMP / "audio_dur_cache.json"

# ── 工具 ──────────────────────────────────────────────────────────────
FFMPEG = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe")
FFPROBE = Path(r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffprobe.exe")

# ── 巡次 ──────────────────────────────────────────────────────────────
TOURS = ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡", "签唱会")


def ensure_dirs() -> None:
    for p in (DATA, TEMP):
        p.mkdir(parents=True, exist_ok=True)
