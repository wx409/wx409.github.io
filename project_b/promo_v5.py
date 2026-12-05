#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_v5.py —— 钩子带配音 + MV/现场 B1-C2 对比 + 人话复盘（不堆数字）

结构：
  S1 钩子（配音，把歌名和数字连起来）
  S2 对比：MV 低音段 → 现场低音段（交替两轮，字幕标 录音室/现场）
  S3 鲸鱼娘开场（小酒馆）
  S4 原片完整（原声，B1 角标 + CTA 条）
  S5 复盘（小酒馆，人话，不写数字）
  S6 圆环片尾（3s）

所有片段 concat filter 拼接，音轨统一 48k，避免漂移。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = BASE / "_build"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = TMP / "char_frames" / "%03d.png"
MV = Path(r"E:\wx\论文素材_王晰作传\剪辑素材\多听有益诵经部分测音.mp4")
LIVE = Path(r"E:\wx\论文素材_王晰作传\B站\官方空间\BV1Ab4y1g7Wj_四巡《多听有益》直拍.mp4")
SRC = BASE / "抖音_妖僧_多听有益_7304607274968911104.mp4"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
PY = __import__("sys").executable
W, H = 1080, 1920



def ensure_char_frames():
    """角色 PNG 序列若不存在，从 char_alpha.mov 自动生成（省 160MB 常驻空间）。"""
    frames = TMP / "char_frames"
    if frames.exists() and any(frames.glob("*.png")):
        return frames
    frames.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-i", str(BASE / "char_alpha.mov"),
         "-vf", "crop=632:822:224:545,scale=540:-2,fps=12", "-frames:v", "96", str(frames / "%03d.png")])
    return frames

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
    y = 500
    for t, s, c in lines:
        f = ImageFont.truetype(FB if s >= 46 else FR, s)
        b = d.textbbox((0, 0), t, font=f)
        d.text(((W - (b[2] - b[0])) / 2, y), t, font=f, fill=c)
        y += (b[3] - b[1]) + 44
    im.save(path)


def clip_seg(name, src, ss, t, caption, cap_y=1500, tag=None):
    """宽幅素材：模糊背景铺满 9:16，前景等比缩放居中，不裁脸。"""
    fg = "scale=1080:-2"
    texts = ""
    if tag:
        texts += (",drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='" + tag + "':fontcolor=0xFFD166:"
                  "fontsize=44:x=(w-text_w)/2:y=120:box=1:boxcolor=black@0.6:boxborderw=12")
    texts += (",drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='" + caption + "':fontcolor=white:"
              "fontsize=38:x=(w-text_w)/2:y=" + str(cap_y) + ":box=1:boxcolor=black@0.6:boxborderw=12")
    fc = ("[0:v]split=2[bg][fg];"
          "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=22:2[bg2];"
          "[fg]" + fg + "[fg2];"
          "[bg2][fg2]overlay=(W-w)/2:(H-h)/2" + texts + "[v]")
    out = TMP / f"{name}.mp4"
    run(["ffmpeg", "-y", "-ss", str(ss), "-t", str(t), "-i", str(src), "-filter_complex", fc,
         "-map", "[v]", "-map", "0:a:0",
         "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(out)])
    return out


def tavern_seg(name, d, caption, vo_files, cap_y=830):
    vf = ("[1:v]scale=1000:-2,crop=1000:562[vid];[2:v]format=rgba[ch];"
          "[0:v][vid]overlay=40:90[base];[base][ch]overlay=330:930,"
          f"drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='{caption}':fontcolor=0xFFD166:"
          f"fontsize=34:x=(w-text_w)/2:y={cap_y}:box=1:boxcolor=black@0.6:boxborderw=10,vignette=PI/5[outv]")
    ins = []
    for p in vo_files:
        ins += ["-i", str(p)]
    runs = "".join(f"[{i+3}:a]" for i in range(len(vo_files)))
    out = TMP / f"{name}.mp4"
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{d:.2f}", "-i", str(BG),
         "-stream_loop", "-1", "-t", f"{d:.2f}", "-i", str(SRC),
         "-framerate", "12", "-stream_loop", "-1", "-t", f"{d:.2f}", "-i", str(CHAR)]
        + ins + ["-filter_complex",
                 vf + f";{runs}concat=n={len(vo_files)}:v=0:a=1,adelay=250|250,apad,atrim=0:{d:.2f}[aud]",
                 "-map", "[outv]", "-map", "[aud]",
                 "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
                 "-c:a", "aac", "-ar", "48000", "-ac", "2", str(out)])
    return out


def main():
    ensure_char_frames()
    # 配音
    h = tts("先听这一句。王晰，多听有益。", TMP / "v5_h.mp3")
    c1 = tts("录音室版，最低 B1。", TMP / "v5_c1.mp3")
    c2 = tts("现场版，C2。", TMP / "v5_c2.mp3")
    c3 = tts("只差一个半音，但现场真的唱出来了。", TMP / "v5_c3.mp3")
    i1 = tts("这首歌被叫赛博佛经。", TMP / "v5_i1.mp3")
    i2 = tts("不是因为玄，是因为低音太沉。", TMP / "v5_i2.mp3")
    r = [tts(x, TMP / f"v5_r{i}.mp3") for i, x in enumerate([
        "他唱得不急。",
        "低音不是砸下来，是铺开的。",
        "听完你会想去找现场。",
    ])]
    end = tts("记得点赞关注。", TMP / "v5_end.mp3")

    # S1 钩子
    card(TMP / "v5_hook.png", [("王晰《多听有益》", 58, "#FFFFFF"), ("最低音，B1", 54, "#FFD166")])
    s1 = TMP / "v5_1.mp4"
    hd = h + 1.0
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{hd:.2f}", "-i", str(TMP / "v5_hook.png"), "-i", str(TMP / "v5_h.mp3"),
         "-filter_complex", "[1:a]adelay=300|300,apad,atrim=0:" + f"{hd:.2f}" + "[aud]",
         "-map", "0:v", "-map", "[aud]", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(s1)])

    # S2 对比：MV → 现场 → MV → 现场
    mv1 = clip_seg("v5_mv1", MV, 10, 4.0, "录音室 · B1", 1500, "王晰｜录音室")
    lv1 = clip_seg("v5_lv1", LIVE, 56, 4.0, "现场 · C2", 1500, "王晰｜现场")
    mv2 = clip_seg("v5_mv2", MV, 16, 3.0, "再听一次", 1500)
    lv2 = clip_seg("v5_lv2", LIVE, 62, 3.0, "现场也稳", 1500)
    cmp_parts = [mv1, lv1, mv2, lv2]
    cmp_d = sum(dur(p) for p in cmp_parts)
    # 对比段音频：MV/现场原声 + 三句旁白
    full = TMP / "v5_cmp_video.mp4"
    lst = TMP / "v5_cmp_list.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in cmp_parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy", "-an", str(full)])

    # 各段起点（按拼接后的视频时长）
    d_mv1, d_lv1, d_mv2 = dur(mv1), dur(lv1), dur(mv2)
    starts = [0.0, d_mv1, d_mv1 + d_lv1, d_mv1 + d_lv1 + d_mv2]
    aud = TMP / "v5_cmp_audio.m4a"
    ins = []
    for p in (mv1, lv1, mv2, lv2):
        ins += ["-i", str(p)]
    for p in (TMP / "v5_c1.mp3", TMP / "v5_c2.mp3", TMP / "v5_c3.mp3"):
        ins += ["-i", str(p)]
    f = ["[0:a][1:a][2:a][3:a]concat=n=4:v=0:a=1[base]"]
    mix = ["[base]"]
    # c1 在录音室段开头；c2 在现场段开头；c3 在最后一次现场段开头
    delays = [starts[0] + 0.3, starts[1] + 0.3, starts[3] + 0.2]
    for i, st in enumerate(delays):
        ms = int(st * 1000)
        f.append(f"[{4+i}:a]adelay={ms}|{ms},volume=2.2[z{i}]")
        mix.append(f"[z{i}]")
    f.append(f"{''.join(mix)}amix=inputs=4:normalize=0[aout]")
    run(["ffmpeg", "-y"] + ins + ["-filter_complex", ";".join(f), "-map", "[aout]",
                                  "-c:a", "aac", "-ar", "48000", "-ac", "2", str(aud)])
    s2 = TMP / "v5_2.mp4"
    run(["ffmpeg", "-y", "-i", str(full), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(s2)])

    # S3 鲸鱼娘开场
    intro_d = i1 + i2 + 1.0
    s3 = tavern_seg("v5_3", intro_d, "赛博佛经？先听低音", [TMP / "v5_i1.mp3", TMP / "v5_i2.mp3"], 830)

    # S4 原片（原声 + CTA）
    s4 = TMP / "v5_4.mp4"
    vf4 = ("drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='B1 · 61.7Hz':fontcolor=0xFFD166:"
           "fontsize=52:x=(w-text_w)/2:y=88:box=1:boxcolor=black@0.55:boxborderw=12,"
           "drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='完整版 → QQ音乐搜《多听有益》':fontcolor=white:"
           "fontsize=32:x=(w-text_w)/2:y=1790:box=1:boxcolor=0x1DB954@0.92:boxborderw=10:enable='gte(t,30)'")
    run(["ffmpeg", "-y", "-i", str(SRC), "-vf", vf4, "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", "30", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(s4)])

    # S5 复盘（人话，不写数字）
    rp = [TMP / f"v5_r{i}.mp3" for i in range(3)]
    rd = sum(dur(x) for x in rp) + 0.6 * 2 + 0.6
    s5 = tavern_seg("v5_5", rd, "低音是铺开的，不是砸下来的", rp, 830)

    # S6 片尾卡（3s）
    subprocess.run([PY, "-X", "utf8", str(Path(__file__).resolve().parent / "make_outro_card.py")], check=True)
    s6 = TMP / "v5_6.mp4"
    ed = max(3.0, end + 0.9)
    run(["ffmpeg", "-y", "-loop", "1", "-t", f"{ed:.2f}", "-i", str(TMP / "outro_card.png"), "-i", str(TMP / "v5_end.mp3"),
         "-filter_complex", "[1:a]adelay=200|200,apad,atrim=0:" + f"{ed:.2f}" + "[aud]",
         "-map", "0:v", "-map", "[aud]", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(s6)])

    # 总拼
    out = BASE / "推广_鲸鱼娘_v5.mp4"
    run(["ffmpeg", "-y", "-i", str(s1), "-i", str(s2), "-i", str(s3), "-i", str(s4), "-i", str(s5), "-i", str(s6),
         "-filter_complex",
         "".join(f"[{i}:v]setsar=1,format=yuv420p,scale=1080:1920[v{i}];" for i in range(6))
         + "[v0][0:a][v1][1:a][v2][2:a][v3][3:a][v4][4:a][v5][5:a]concat=n=6:v=1:a=1[v][a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(out)])
    print("成片 →", out, "| 时长", round(dur(out), 1), "s")


if __name__ == "__main__":
    main()
