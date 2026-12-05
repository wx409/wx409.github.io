#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_v3.py —— 鲸鱼娘 + 原片（原声完整）· concat filter 保证音画同步

结构：
  [钩子卡 1.6s] + [鲸鱼娘开场 ~6s] + [白闪 0.15s] + [原视频完整 38.4s（原声，只叠角标）] + [鲸鱼娘收尾 ~6s]

关键：所有片段用 concat **filter**（解码后重编码），不再用 -c copy 拼接，
避免 AAC 采样率/时间基不一致导致的音轨漂移（上一版就是这么错位的）。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = BASE / "_build"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = TMP / "char_frames" / "%03d.png"
SRC = BASE / "抖音_妖僧_多听有益_7304607274968911104.mp4"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
PY = __import__("sys").executable
W, H = 1080, 1920


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode:
        raise SystemExit(" ".join(cmd[:10]) + "\n" + (r.stderr or "")[-600:])


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return float((r.stdout or "0").strip() or 0)


def tts(text, out):
    run([PY, "-m", "edge_tts", "--voice", "zh-CN-XiaoxiaoNeural", "--rate=+6%",
         "--text", text, "--write-media", str(out)])
    return dur(out)


def card(path, lines, bg=(10, 10, 14)):
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    y = 480
    for t, s, c in lines:
        f = ImageFont.truetype(FB if s >= 46 else FR, s)
        b = d.textbbox((0, 0), t, font=f)
        d.text(((W - (b[2] - b[0])) / 2, y), t, font=f, fill=c)
        y += (b[3] - b[1]) + 44
    im.save(path)


def main():
    hook_txt = "61.7Hz，人声能低到这里"
    i1 = tts("先看一段现场。", TMP / "v3_i1.mp3")
    i2 = tts("王晰，多听有益。", TMP / "v3_i2.mp3")
    o1 = tts("这一段的低音，是唱出来的。", TMP / "v3_o1.mp3")
    o2 = tts("去 QQ 音乐搜多听有益，收藏一下。", TMP / "v3_o2.mp3")
    # 复盘：更像人话的品鉴（45s 后回到小酒馆）
    r_lines = [
        "说实话，我第一次听也以为是修音。",
        "后来翻到现场版，C2，六十五点二赫兹。",
        "低音没塌，只是没那么夸张。",
        "他唱的其实不是旋律，是底下垫着的那层东西。",
    ]
    r_paths = [TMP / f"v3_r{i}.mp3" for i in range(len(r_lines))]
    r_durs = [tts(x, p) for x, p in zip(r_lines, r_paths)]
    review_d = sum(r_durs) + 0.55 * len(r_durs) + 0.5
    end_tts = tts("记得点赞关注，我们下期见。", TMP / "v3_end.mp3")
    end_d = max(3.0, dur(end_tts) + 0.9)
    hook_d = 1.8
    intro_d = i1 + i2 + 1.2
    outro_d = o1 + o2 + 1.4

    card(TMP / "v3_hook.png", [(hook_txt, 56, "#FFD166")])
    card(TMP / "v3_cta.png", [("QQ音乐搜《多听有益》", 50, "#FFFFFF"), ("收藏一下，让它多留几天", 32, "#CBD5E1")])

    # 1 钩子
    s1 = TMP / "v3_1.mp4"
    run(["ffmpeg", "-y", "-loop", "1", "-t", str(hook_d), "-i", str(TMP / "v3_hook.png"),
         "-f", "lavfi", "-t", str(hook_d), "-i", "anullsrc=r=48000:cl=stereo",
         "-vf", "zoompan=z='min(1+0.002*on,1.06)':d=1:s=1080x1920:fps=30,noise=alls=4:allf=t,vignette=PI/5",
         "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(s1)])

    # 2 鲸鱼娘开场（电视里放原片，静音）
    s2 = TMP / "v3_2.mp4"
    vf2 = ("[1:v]scale=1000:-2,crop=1000:562[vid];[2:v]format=rgba[ch];"
           "[0:v][vid]overlay=40:90[base];[base][ch]overlay=330:930,vignette=PI/5[outv]")
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{intro_d:.2f}", "-i", str(BG),
         "-stream_loop", "-1", "-t", f"{intro_d:.2f}", "-i", str(SRC),
         "-framerate", "12", "-stream_loop", "-1", "-t", f"{intro_d:.2f}", "-i", str(CHAR),
         "-i", str(TMP / "v3_i1.mp3"), "-i", str(TMP / "v3_i2.mp3"),
         "-filter_complex", vf2 + ";[3:a][4:a]concat=n=2:v=0:a=1,adelay=200|200,apad,atrim=0:" + f"{intro_d:.2f}" + "[aud]",
         "-map", "[outv]", "-map", "[aud]",
         "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(s2)])

    # 3 白闪（静音）
    s3 = TMP / "v3_3.mp4"
    run(["ffmpeg", "-y", "-f", "lavfi", "-t", "0.15", "-i", "color=c=white:s=1080x1920:r=30",
         "-f", "lavfi", "-t", "0.15", "-i", "anullsrc=r=48000:cl=stereo",
         "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(s3)])

    # 4 原片完整（原声不动，只叠 B1 角标）
    s4 = TMP / "v3_4.mp4"
    vf4 = ("drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='B1 · 61.7Hz':fontcolor=0xFFD166:"
           "fontsize=52:x=(w-text_w)/2:y=88:box=1:boxcolor=black@0.55:boxborderw=12,"
           "drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='完整版 → QQ音乐搜《多听有益》':fontcolor=white:"
           "fontsize=34:x=(w-text_w)/2:y=1790:box=1:boxcolor=0x1DB954@0.92:boxborderw=12:enable='gte(t,32)'")
    run(["ffmpeg", "-y", "-i", str(SRC), "-vf", vf4,
         "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(s4)])

    # 4.5 复盘段：回到小酒馆，鲸鱼娘讲人话
    s4b = TMP / "v3_4b.mp4"
    vf4b = ("[1:v]scale=1000:-2,crop=1000:562[vid];[2:v]format=rgba[ch];"
            "[0:v][vid]overlay=40:90[base];[base][ch]overlay=330:930,"
            "drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='复盘 · 现场版 C2 65.2Hz':fontcolor=0xFFD166:"
            "fontsize=36:x=(w-text_w)/2:y=830:box=1:boxcolor=black@0.6:boxborderw=10,vignette=PI/5[outv]")
    r_ins = []
    for x in r_paths:
        r_ins += ["-i", str(x)]
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{review_d:.2f}", "-i", str(BG),
         "-stream_loop", "-1", "-t", f"{review_d:.2f}", "-i", str(SRC),
         "-framerate", "12", "-stream_loop", "-1", "-t", f"{review_d:.2f}", "-i", str(CHAR)]
        + r_ins + [
         "-filter_complex",
         vf4b + ";" + "".join(f"[{i+3}:a]" for i in range(len(r_paths)))
         + f"concat=n={len(r_paths)}:v=0:a=1,adelay=200|200,apad,atrim=0:{review_d:.2f}[aud]",
         "-map", "[outv]", "-map", "[aud]",
         "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(s4b)])

    # 5 固定片尾卡（只收尾 3 秒）
    s5 = TMP / "v3_5.mp4"
    subprocess.run([PY, "-X", "utf8", str(Path(__file__).resolve().parent / "make_outro_card.py")], check=True)
    card_img = TMP / "outro_card.png"
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{end_d:.2f}", "-i", str(card_img),
         "-i", str(TMP / "v3_end.mp3"),
         "-filter_complex", "[1:a]adelay=200|200,apad,atrim=0:" + f"{end_d:.2f}" + "[aud]",
         "-map", "0:v", "-map", "[aud]",
         "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(s5)])

    # 6 用 concat filter 拼（关键：不用 -c copy）
    out = BASE / "推广_鲸鱼娘_原片同步版.mp4"
    run(["ffmpeg", "-y", "-i", str(s1), "-i", str(s2), "-i", str(s3), "-i", str(s4), "-i", str(s4b), "-i", str(s5),
         "-filter_complex",
         "[0:v][0:a][1:v][1:a][2:v][2:a][3:v][3:a][4:v][4:a][5:v][5:a]concat=n=6:v=1:a=1[v][a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", "30", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(out)])
    print("成片 →", out, "| 时长", round(dur(out), 2), "s")


if __name__ == "__main__":
    main()
