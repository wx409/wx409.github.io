#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_series.py —— 鲸鱼娘系列 v2（音画对齐 + 更强节奏 + 大电视 + 质感转场）

用法：
  python -X utf8 project_b/promo_series.py ep01

配置：project_b/promo_series/<id>.json
输出：E:\\wx\\论文素材_王晰作传\\剪映素材\\推广_系列_<id>.mp4 + .srt
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
CFG = Path(__file__).resolve().parent / "promo_series"
TMP = BASE / "_build"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = TMP / "char_frames" / "%03d.png"
PY = sys.executable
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
    run([PY, "-m", "edge_tts", "--voice", "zh-CN-XiaoxiaoNeural", "--text", text,
         "--rate=+8%", "--write-media", str(out)])
    return dur(out)


def txt(t, size, y, color="white", box="black@0.55", x="(w-text_w)/2", font=FB):
    t = t.replace("'", "\\'").replace(":", "\\:")
    return (f"drawtext=fontfile='C\\:/Windows/Fonts/{Path(font).name}':text='{t}':fontcolor={color}:"
            f"fontsize={size}:x={x}:y={y}:box=1:boxcolor={box}:boxborderw=14")


def card(name, lines, bg=(9, 9, 12)):
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    y = 500
    for t, s, c in lines:
        f = ImageFont.truetype(FB if s >= 48 else FR, s)
        b = d.textbbox((0, 0), t, font=f)
        d.text(((W - (b[2] - b[0])) / 2, y), t, font=f, fill=c)
        y += (b[3] - b[1]) + 50
    p = TMP / f"{name}.png"; im.save(p); return p


def seg(name, args, extra=None):
    out = TMP / f"{name}.mp4"
    run(["ffmpeg", "-y"] + args + (extra or []) + ["-c:v", "libx264", "-preset", "medium", "-crf", "19",
                                                   "-pix_fmt", "yuv420p", "-r", "30", "-an", str(out)])
    return out


def sfx_whoosh(out: Path, d=0.28):
    """合成一个短促上扬的 whoosh（噪声 + 低通扫频感）"""
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={d}:c=pink:a=0.35",
         "-af", f"highpass=f=400,lowpass=f=5000,afade=t=in:st=0:d=0.04,afade=t=out:st={d-0.12}:d=0.12,volume=1.1",
         "-c:a", "aac", str(out)])
    return out


def build(cfg):
    ensure_char_frames()
    ep = cfg["id"]
    src = BASE / cfg["source"]
    hook, intro, outro = cfg.get("hook") or {}, cfg.get("intro_lines") or [], cfg.get("outro_lines") or []
    vdur = float(cfg.get("video_dur", 20))
    vstart = float(cfg.get("video_start", 2))

    # 配音
    hook_p = TMP / f"{ep}_h.mp3"; hd = tts(hook.get("text", ""), hook_p) if hook.get("text") else 0
    i_p = [TMP / f"{ep}_i{i}.mp3" for i in range(len(intro))]
    i_d = [tts(t, p) for t, p in zip(intro, i_p)]
    o_p = [TMP / f"{ep}_o{i}.mp3" for i in range(len(outro))]
    o_d = [tts(t, p) for t, p in zip(outro, o_p)]

    # ---- 段 1：钩子 1.6s ----
    hd_seg = max(1.6, hd + 0.4)
    s_hook = seg(f"{ep}_hook", ["-loop", "1", "-t", f"{hd_seg:.2f}", "-i", str(card(f"{ep}_hcard", [(hook.get("text", ""), 62, "#FFD166")])),
                                   "-vf", "zoompan=z='min(1+0.0016*on,1.05)':d=1:s=1080x1920:fps=30,noise=alls=4:allf=t,vignette=PI/5"])

    # ---- 段 2：鲸鱼娘开场（大电视 1000×562）----
    intro_d = sum(i_d) + 0.55 * len(i_d) + 0.45
    vf_in = ("[1:v]scale=1000:-2,crop=1000:562[vid];[2:v]format=rgba[ch];"
             "[0:v][vid]overlay=40:90[base];[base][ch]overlay=330:930,vignette=PI/5[outv]")
    s_intro = seg(f"{ep}_intro", ["-loop", "1", "-t", f"{intro_d:.2f}", "-i", str(BG),
                                  "-stream_loop", "-1", "-t", f"{intro_d:.2f}", "-i", str(src),
                                  "-framerate", "12", "-stream_loop", "-1", "-t", f"{intro_d:.2f}", "-i", str(CHAR)],
                  ["-filter_complex", vf_in, "-map", "[outv]"])

    # ---- 段 3：白闪 0.16s ----
    s_flash = seg(f"{ep}_flash", ["-f", "lavfi", "-t", "0.16", "-i", "color=c=white:s=1080x1920"])

    # ---- 段 4：竖版正片（轻推近 + 颗粒 + 暗角）----
    vf_vid = (f"scale=1080:1920,zoompan=z='min(1+0.0009*on,1.07)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,"
              + txt(cfg.get("tag", "低音档案 · 01"), 26, 40, "white", "black@0.5", x="60") + ","
              + txt("B1 · 61.7Hz", 58, 96, "0xFFD166") + ","
              + txt(cfg.get("video_sub", "不是特效，是人声"), 36, 1450, "white", font=FR)
              + ",noise=alls=5:allf=t,vignette=PI/5")
    s_video = seg(f"{ep}_video", ["-ss", str(vstart), "-t", f"{vdur:.2f}", "-i", str(src), "-vf", vf_vid])

    # ---- 段 5：鲸鱼娘收尾 ----
    outro_d = sum(o_d) + 0.55 * len(o_d) + 0.7
    vf_out = ("[1:v]scale=1000:-2,crop=1000:562[vid];[2:v]format=rgba[ch];"
              "[0:v][vid]overlay=40:90[base];[base][ch]overlay=330:930,"
              + txt(cfg.get("cta", "QQ音乐搜《多听有益》"), 46, 1700, "white", "0x1DB954@0.95")
              + ",vignette=PI/5[outv]")
    s_out = seg(f"{ep}_out", ["-loop", "1", "-t", f"{outro_d:.2f}", "-i", str(BG),
                              "-stream_loop", "-1", "-t", f"{outro_d:.2f}", "-i", str(src),
                              "-framerate", "12", "-stream_loop", "-1", "-t", f"{outro_d:.2f}", "-i", str(CHAR)],
                ["-filter_complex", vf_out, "-map", "[outv]"])

    parts = [s_hook, s_intro, s_flash, s_video, s_out]
    vd = [dur(p) for p in parts]
    total = sum(vd)

    # 段起点（按真实编码时长，保证音画对齐）
    t_hook = 0.0
    t_intro = vd[0]
    t_flash = t_intro + vd[1]
    t_video = t_flash + vd[2]
    t_out = t_video + vd[3]

    # 旁白时间轴（与段边界严格绑定）
    lines = []
    if hook.get("text"):
        lines.append((hook_p, t_hook + 0.15))
    tt = t_intro + 0.25
    for p, d in zip(i_p, i_d):
        lines.append((p, tt)); tt += d + 0.55
    lines.append((None, 0))  # 占位：正片段无旁白（原声）
    tt = t_out + 0.2
    for p, d in zip(o_p, o_d):
        lines.append((p, tt)); tt += d + 0.55
    lines = [x for x in lines if x[0]]

    # 音轨：底乐 0.12 + 旁白 + 转场 whoosh
    sfx = sfx_whoosh(TMP / f"{ep}_whoosh.m4a")
    ins = ["-i", str(BASE / cfg.get("bed", cfg["source"]))]
    for p, _ in lines:
        ins += ["-i", str(p)]
    ins += ["-i", str(sfx)]
    f = [f"[0:a]volume=0.12,atrim=0:{total},asetpts=PTS-STARTPTS[bed]"]
    mix = ["[bed]"]
    for i, (p, st) in enumerate(lines, 1):
        ms = int(st * 1000)
        f.append(f"[{i}:a]adelay={ms}|{ms},volume=2.4[n{i}]")
        mix.append(f"[n{i}]")
    f.append(f"[{len(lines)+1}:a]adelay={int(t_flash*1000)}|{int(t_flash*1000)},volume=1.0[fx]")
    mix.append("[fx]")
    f.append(f"{''.join(mix)}amix=inputs={len(lines)+2}:normalize=0[a]")
    aud = TMP / f"{ep}_audio.m4a"
    run(["ffmpeg", "-y"] + ins + ["-filter_complex", ";".join(f), "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(aud)])

    # 拼接 + 合成
    lst = TMP / "list_series.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    full = TMP / f"{ep}_full.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(full)])
    out = BASE / f"推广_系列_{ep}.mp4"
    run(["ffmpeg", "-y", "-i", str(full), "-i", str(aud), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)])

    # 字幕
    items = []
    if hook.get("text"):
        items.append((t_hook + 0.1, t_intro - 0.05, hook["text"]))
    tt = t_intro + 0.2
    for d, text in zip(i_d, intro):
        items.append((tt, tt + d, text)); tt += d + 0.55
    items.append((t_video + 0.2, t_video + vdur - 0.2, cfg.get("video_sub", "不是特效，是人声")))
    tt = t_out + 0.15
    for d, text in zip(o_d, outro):
        items.append((tt, tt + d, text)); tt += d + 0.55

    def ts(s):
        h, m = int(s // 3600), int(s % 3600 // 60)
        return f"{h:02d}:{m:02d}:{s % 60:06.3f}".replace(".", ",")
    srt = "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(items, 1))
    (BASE / f"推广_系列_{ep}.srt").write_text(srt, encoding="utf-8")

    print(f"成片 → {out} | 时长 {total:.1f}s | 段长 {[round(x,2) for x in vd]}")
    return out


def main():
    ensure_char_frames()
    ep = sys.argv[1] if len(sys.argv) > 1 else "ep01"
    cfg = json.loads((CFG / f"{ep}.json").read_text(encoding="utf-8"))
    build(cfg)


if __name__ == "__main__":
    main()
