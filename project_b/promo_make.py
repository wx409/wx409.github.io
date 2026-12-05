#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_make.py —— 生成三条《多听有益》推广片（30s / 鲸鱼娘完整版 / 年度歌单）

用法：python -X utf8 promo_make.py
输出：E:\\wx\\论文素材_王晰作传\\剪映素材\\推广_*.mp4 + .srt
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = BASE / "_build"
TMP.mkdir(exist_ok=True)
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = BASE / "_build" / "char.webm"
DY = BASE / "抖音_妖僧_多听有益_7304607274968911104.mp4"
LIVE = Path(r"E:\wx\论文素材_王晰作传\B站\官方空间\BV1Ab4y1g7Wj_四巡《多听有益》直拍.mp4")
CHANT = Path(r"E:\wx\论文素材_王晰作传\剪辑素材\多听有益诵经部分测音.mp4")
PY = sys.executable
W, H = 1080, 1920
FF = "ffmpeg"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode:
        raise SystemExit(" ".join(cmd[:8]) + "\n" + (r.stderr or "")[-800:])


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return float((r.stdout or "0").strip() or 0)


def card(name, lines, color=(14, 14, 18)):
    im = Image.new("RGB", (W, H), color)
    d = ImageDraw.Draw(im)
    y = 500
    for text, size, col in lines:
        f = ImageFont.truetype(FB if size >= 48 else FR, size)
        b = d.textbbox((0, 0), text, font=f)
        d.text(((W - (b[2] - b[0])) / 2, y), text, font=f, fill=col)
        y += (b[3] - b[1]) + 64
    p = TMP / f"{name}.png"
    im.save(p)
    return p


def txt(t, size, y, color="white", box="black@0.55", x="(w-text_w)/2", font=FB):
    t = t.replace("'", "\\'").replace(":", "\\:")
    return (f"drawtext=fontfile='C\\:/Windows/Fonts/{Path(font).name}':text='{t}':fontcolor={color}:"
            f"fontsize={size}:x={x}:y={y}:box=1:boxcolor={box}:boxborderw=14")


def seg(name, args):
    out = TMP / f"{name}.mp4"
    run([FF, "-y"] + args + ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
                             "-pix_fmt", "yuv420p", "-r", "30", "-an", str(out)])
    return out


def tts(text, name):
    out = TMP / f"{name}.mp3"
    run([PY, "-m", "edge_tts", "--voice", "zh-CN-XiaoxiaoNeural", "--text", text, "--write-media", str(out)])
    return out


def build_audio(lines, start, total, bed, bed_vol, out):
    """lines: [(text,start_sec)]；bed: 音频文件；总长 total"""
    ins = ["-i", str(bed)]
    for p, _ in lines:
        ins += ["-i", str(p)]
    f = [f"[0:a]volume={bed_vol},atrim=0:{total},asetpts=PTS-STARTPTS[bed]"]
    mix = ["[bed]"]
    for i, (p, st) in enumerate(lines, start=1):
        ms = int(st * 1000)
        f.append(f"[{i}:a]adelay={ms}|{ms},volume=2.0[n{i}]")
        mix.append(f"[n{i}]")
    f.append(f"{''.join(mix)}amix=inputs={len(lines)+1}:normalize=0[a]")
    run([FF, "-y"] + ins + ["-filter_complex", ";".join(f), "-map", "[a]",
                            "-c:a", "aac", "-b:a", "192k", str(out)])


def concat(parts, out):
    lst = TMP / "list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    run([FF, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])


def mux(video, audio, out):
    run([FF, "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)])


def srt(pairs, out):
    def ts(s):
        h, m = int(s // 3600), int(s % 3600 // 60)
        return f"{h:02d}:{m:02d}:{s % 60:06.3f}".replace(".", ",")
    lines = []
    for i, (a, b, t) in enumerate(pairs, 1):
        lines += [str(i), f"{ts(a)} --> {ts(b)}", t, ""]
    out.write_text("\n".join(lines), encoding="utf-8")


def make_30s():
    a = card("c30_hook", [("297 条评论说他是妖僧", 56, "#FFD166"),
                          ("王晰《多听有益》", 44, "#FFFFFF")])
    segA = seg("c30_A", ["-loop", "1", "-t", "3", "-i", str(a)])
    segB = seg("c30_B", ["-ss", "2", "-t", "11", "-i", str(DY),
                         "-vf", txt("B1 · 61.7Hz", 56, 88, "0xFFD166") + "," + txt("不是特效，是人声", 34, 1400, "white", font=FR)])
    segC = seg("c30_C", ["-ss", "60", "-t", "8", "-i", str(LIVE),
                         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                                + txt("现场也唱得到 · C2 65.2Hz", 40, 1400, "0xFFD166")])
    segD = seg("c30_D", ["-loop", "1", "-t", "7", "-i", str(BG), "-stream_loop", "-1", "-t", "7", "-i", str(DY),
                         "-stream_loop", "-1", "-t", "7", "-i", str(CHAR),
                         "-filter_complex", "[1:v]scale=720:405[vid];[2:v]crop=632:822:224:545,scale=540:-2,format=rgba[ch];"
                                            "[0:v][vid]overlay=180:80[base];[base][ch]overlay=500:1038,"
                                            + txt("比男低音参考音 E2 还低五个半音", 34, 1470, "white", "black@0.6", x="60")])
    e = card("c30_cta", [("QQ音乐搜《多听有益》", 54, "#FFFFFF"), ("收藏一下，让它多留几天", 36, "#CBD5E1")])
    segE = seg("c30_E", ["-loop", "1", "-t", "3", "-i", str(e)])
    vid = TMP / "c30_video.mp4"
    concat([segA, segB, segC, segD, segE], vid)

    l1 = tts("这不是特效，是人声。", "n30_1"); l2 = tts("最低到 B1，61.7 赫兹。", "n30_2")
    l3 = tts("现场也唱得到。四巡，C2，65.2 赫兹。", "n30_3"); l4 = tts("男低音的参考音是 E2，它比 E2 还低五个半音。", "n30_4")
    lines = [(l1, 3.2), (l2, 5.0), (l3, 14.2), (l4, 22.4)]
    aud = TMP / "c30_audio.m4a"
    build_audio(lines, 0, dur(vid), CHANT, 0.30, aud)
    out = BASE / "推广_30s_成片.mp4"
    mux(vid, aud, out)
    srt([(3.0, 5.4, "297 条评论说他是妖僧"), (5.4, 14, "B1 · 61.7Hz｜不是特效，是人声"),
         (14, 22, "现场也唱得到 · C2 65.2Hz"), (22, 29, "比男低音参考音 E2 还低五个半音"),
         (29, 32, "QQ音乐搜《多听有益》")], BASE / "推广_30s_成片.srt")
    return out


def make_whale():
    lines_txt = [
        "今天带你看一段，被 297 条评论叫做妖僧念经的现场。",
        "王晰，多听有益。最低音 B1，61.7 赫兹。",
        "男低音的参考音是 E2，82.4 赫兹，它比 E2 还低五个半音。",
        "现场版也不含糊，四巡唱到 C2，65.2 赫兹。",
        "他不是在唱旋律，是在用低音铺一层地板。",
        "戴耳机，音量百分之四十以下，你会听到胸腔的震动。",
        "十二月二十号，重庆，他会唱。",
        "去 QQ 音乐搜多听有益，收藏一下，让它多留几天。",
    ]
    files = [tts(t, f"w{i}") for i, t in enumerate(lines_txt)]
    durs = [dur(f) for f in files]
    total = sum(durs) + 1.2 * len(files) + 2
    # 背景 + 角色 + 电视里放妖僧（静音）
    vf = ("[1:v]scale=720:405[vid];[2:v]format=rgba[ch];"
          "[0:v][vid]overlay=180:80[base];[base][ch]overlay=520:1060[outv]")
    segv = TMP / "whale_v.mp4"
    run([FF, "-y", "-loop", "1", "-i", str(BG), "-stream_loop", "-1", "-t", f"{total:.2f}", "-i", str(DY),
         "-framerate", "12", "-stream_loop", "-1", "-t", f"{total:.2f}", "-i", str(TMP / "char_frames" / "%03d.png"),
         "-filter_complex", vf, "-map", "[outv]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30", "-an", str(segv)])
    # 旁白时间轴
    starts, t = [], 1.0
    for d in durs:
        starts.append(t); t += d + 1.2
    aud = TMP / "whale_a.m4a"
    build_audio(list(zip(files, starts)), 0, total, CHANT, 0.16, aud)
    out = BASE / "推广_鲸鱼娘完整版.mp4"
    mux(segv, aud, out)
    pairs = [(starts[i], starts[i] + durs[i], lines_txt[i]) for i in range(len(files))]
    srt(pairs, BASE / "推广_鲸鱼娘完整版.srt")
    return out


def make_annual():
    a = card("an_hook", [("年度报告里", 60, "#FFFFFF"), ("有没有一首不敢外放的歌", 52, "#FFD166")])
    segA = seg("an_A", ["-loop", "1", "-t", "3.5", "-i", str(a)])
    b = card("an_b", [("王晰《多听有益》", 58, "#FFFFFF"), ("B1 · 61.7Hz", 64, "#FFD166"),
                       ("今年循环最多的一首", 36, "#CBD5E1")])
    segB = seg("an_B", ["-loop", "1", "-t", "9", "-i", str(b)])
    segC = seg("an_C", ["-ss", "20", "-t", "8", "-i", str(CHANT),
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                               + txt("不是佛经，是男低音", 44, 1450, "white")])
    cta = card("an_cta", [("QQ音乐搜《多听有益》", 54, "#FFFFFF"), ("看看你的年度报告有没有它", 34, "#CBD5E1")])
    segD = seg("an_D", ["-loop", "1", "-t", "4", "-i", str(cta)])
    vid = TMP / "an_video.mp4"
    concat([segA, segB, segC, segD], vid)

    l1 = tts("你的年度报告里，有没有一首不敢外放的歌。", "a1")
    l2 = tts("我的是这首，王晰，多听有益。最低音 B1，61.7 赫兹。", "a2")
    l3 = tts("不是佛经，是男低音。", "a3")
    lines = [(l1, 0.8), (l2, 4.2), (l3, 13.5)]
    aud = TMP / "an_audio.m4a"
    build_audio(lines, 0, dur(vid), CHANT, 0.28, aud)
    out = BASE / "推广_年度歌单版.mp4"
    mux(vid, aud, out)
    srt([(0.8, 3.8, "年度报告里，有没有一首不敢外放的歌"), (4.2, 13, "王晰《多听有益》 B1 · 61.7Hz"),
         (13.5, 21, "不是佛经，是男低音"), (21, 25, "QQ音乐搜《多听有益》")], BASE / "推广_年度歌单版.srt")
    return out


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "30"):
        print("30s →", make_30s())
    if which in ("all", "whale"):
        print("whale →", make_whale())
    if which in ("all", "annual"):
        print("annual →", make_annual())
