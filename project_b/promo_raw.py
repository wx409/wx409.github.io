#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_raw.py —— 直接用原视频的推广版（音轨原样，不加旁白覆盖）

结构：
  [钩子卡 2s] + [原视频完整 38.4s（原声，只叠角标）] + [CTA 卡 ~4s（TTS）]
音画天然对齐：正片音轨就是原视频的音轨，不重排。

用法：python -X utf8 project_b/promo_raw.py
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = BASE / "_build"
SRC = BASE / "抖音_妖僧_多听有益_7304607274968911104.mp4"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
PY = __import__("sys").executable
W, H = 1080, 1920

HOOK = "61.7Hz，人声能低到这里"
CTA1 = "QQ音乐搜《多听有益》"
CTA2 = "收藏一下，让它多留几天"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode:
        raise SystemExit(" ".join(cmd[:10]) + "\n" + (r.stderr or "")[-600:])


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return float((r.stdout or "0").strip() or 0)


def card(path, lines, bg=(10, 10, 14)):
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    y = 470
    for t, s, c in lines:
        f = ImageFont.truetype(FB if s >= 48 else FR, s)
        b = d.textbbox((0, 0), t, font=f)
        d.draw_text = None
        d.text(((W - (b[2] - b[0])) / 2, y), t, font=f, fill=c)
        y += (b[3] - b[1]) + 46
    im.save(path)


def main():
    hook = TMP / "raw_hook.png"; card(hook, [(HOOK, 58, "#FFD166")])
    cta = TMP / "raw_cta.png"; card(cta, [(CTA1, 52, "#FFFFFF"), (CTA2, 34, "#CBD5E1")])

    # 视频段
    s1 = TMP / "raw_1.mp4"
    run(["ffmpeg", "-y", "-loop", "1", "-t", "2", "-i", str(hook), "-f", "lavfi", "-t", "2", "-i", "anullsrc=r=48000:cl=stereo",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "160k", "-shortest", str(s1)])

    s2 = TMP / "raw_2.mp4"
    vf = ("drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='B1 · 61.7Hz':fontcolor=0xFFD166:"
          "fontsize=52:x=(w-text_w)/2:y=88:box=1:boxcolor=black@0.55:boxborderw=12")
    run(["ffmpeg", "-y", "-i", str(SRC), "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", str(s2)])

    # CTA 配音
    tts = TMP / "raw_cta.mp3"
    run([PY, "-m", "edge_tts", "--voice", "zh-CN-XiaoxiaoNeural", "--rate=+6%",
         "--text", "去 QQ 音乐搜多听有益，收藏一下。", "--write-media", str(tts)])
    cd = max(3.4, dur(tts) + 0.8)
    s3 = TMP / "raw_3.mp4"
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{cd:.2f}", "-i", str(cta), "-i", str(tts),
         "-filter_complex", f"[1:a]adelay=300|300,apad[a]", "-map", "0:v", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "192k", "-shortest", str(s3)])

    lst = TMP / "raw_list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in (s1, s2, s3)), encoding="utf-8")
    out = BASE / "推广_原片版_ep01.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    print("成片 →", out, "| 时长", round(dur(out), 1), "s")


if __name__ == "__main__":
    main()
