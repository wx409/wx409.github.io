#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_build.py —— 《多听有益》推广视频构建器（卡点/字幕/配音/拼接）

用法：python -X utf8 promo_build.py <mode>
  mode = 30s | whale | annual

依赖：ffmpeg / edge-tts / PIL
产出：E:\\wx\\论文素材_王晰作传\\剪映素材\\推广_<mode>_成片.mp4
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = ROOT / "_build"
TMP.mkdir(exist_ok=True)
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_R = r"C:\Windows\Fonts\msyh.ttc"
BG = ROOT / "竖屏_底图_1080x1920.png"
CHAR = ROOT / "char_alpha.mov"
DOUYIN = ROOT / "抖音_妖僧_多听有益_7304607274968911104.mp4"
LIVE = Path(r"E:\wx\论文素材_王晰作传\B站\官方空间\BV1Ab4y1g7Wj_四巡《多听有益》直拍.mp4")
CHANT = Path(r"E:\wx\论文素材_王晰作传\剪辑素材\多听有益诵经部分测音.mp4")
PY = sys.executable
W, H = 1080, 1920


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError(" ".join(cmd[:6]) + "\n" + (r.stderr or "")[-500:])


def dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return float((r.stdout or "0").strip())
    except Exception:
        return 0.0


def card(path: Path, lines: list[tuple[str, int, str]], color="#111111") -> None:
    im = Image.new("RGB", (W, H), color)
    d = ImageDraw.Draw(im)
    y = 560
    for text, size, col in lines:
        f = ImageFont.truetype(FONT_B if size >= 50 else FONT_R, size)
        bbox = d.textbbox((0, 0), text, font=f)
        d.text(((W - (bbox[2] - bbox[0])) / 2, y), text, font=f, fill=col)
        y += (bbox[3] - bbox[1]) + 70
    im.save(path)


def tts(text: str, out: Path, voice="zh-CN-XiaoxiaoNeural") -> float:
    run([PY, "-m", "edge_tts", "--voice", voice, "--text", text, "--write-media", str(out)])
    return dur(out)


def sub_filter(cmd_text: str) -> str:
    # 用 drawtext 逐句烧字幕（简化：整段一句）
    return cmd_text


def segment(name: str, args: list[str]) -> Path:
    out = TMP / f"{name}.mp4"
    run(["ffmpeg", "-y"] + args + ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
                                   "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "160k",
                                   "-ar", "48000", "-ac", "2", str(out)])
    return out


def overlay_text(t: str, size: int, y: int, color="white", box="black@0.55", x="(w-text_w)/2") -> str:
    t = t.replace("'", "\\'").replace(":", "\\:")
    return (f"drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='{t}':fontcolor={color}:"
            f"fontsize={size}:x={x}:y={y}:box=1:boxcolor={box}:boxborderw=14")


def concat(parts: list[Path], out: Path) -> None:
    lst = TMP / "list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])


def mux_narration(video: Path, narration: list[tuple[Path, float]], out: Path) -> None:
    """把多段旁白按开始时间叠到视频音轨上（视频原声保留 0.35）"""
    inputs = ["-i", str(video)]
    for p, _ in narration:
        inputs += ["-i", str(p)]
    filters = [f"[0:a]volume=0.35[base]"]
    mix = []
    for i, (p, start) in enumerate(narration, start=1):
        ms = int(start * 1000)
        filters.append(f"[{i}:a]adelay={ms}|{ms},volume=1.6[v{i}]")
        mix.append(f"[v{i}]")
    filters.append(f"[base]{''.join(mix)}amix=inputs={len(narration)+1}:normalize=0[aout]")
    run(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(filters),
                                     "-map", "0:v", "-map", "[aout]",
                                     "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(out)])


def write_srt(pairs: list[tuple[float, float, str]], out: Path) -> None:
    def ts(s: float) -> str:
        h = int(s // 3600); m = int(s % 3600 // 60); sec = s % 60
        return f"{h:02d}:{m:02d}:{sec:06.3f}".replace(".", ",")
    lines = []
    for i, (a, b, t) in enumerate(pairs, 1):
        lines += [str(i), f"{ts(a)} --> {ts(b)}", t, ""]
    out.write_text("\n".join(lines), encoding="utf-8")
