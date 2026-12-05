#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""promo_series.py —— 鲸鱼娘系列片构建器（一集一个 JSON 配置，改文案即重生成）

用法：
  python -X utf8 project_b/promo_series.py ep01          # 完整重建
  python -X utf8 project_b/promo_series.py ep01 --srt    # 只重建字幕
  python -X utf8 project_b/promo_series.py ep01 --audio  # 只重配音+重混（文案改完用这个）

配置目录：project_b/promo_series/<id>.json
输出：E:\\wx\\论文素材_王晰作传\\剪映素材\\推广_系列_<id>.mp4 + .srt
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
CFG_DIR = Path(__file__).resolve().parent / "promo_series"
TMP = BASE / "_build"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = TMP / "char_frames" / "%03d.png"
PY = sys.executable
W, H = 1080, 1920
FF = "ffmpeg"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode:
        raise SystemExit("CMD: " + " ".join(cmd) + "\n" + (r.stderr or "")[-700:])


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return float((r.stdout or "0").strip() or 0)


def txt(t, size, y, color="white", box="black@0.55", x="(w-text_w)/2", font=FB):
    t = t.replace("'", "\\'").replace(":", "\\:")
    return (f"drawtext=fontfile='C\\:/Windows/Fonts/{Path(font).name}':text='{t}':fontcolor={color}:"
            f"fontsize={size}:x={x}:y={y}:box=1:boxcolor={box}:boxborderw=14")


def tts(text, out):
    run([PY, "-m", "edge_tts", "--voice", "zh-CN-XiaoxiaoNeural", "--text", text, "--write-media", str(out)])
    return dur(out)


def card(name, lines, bg=(10, 10, 14)):
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    y = 520
    for t, s, c in lines:
        f = ImageFont.truetype(FB if s >= 48 else FR, s)
        b = d.textbbox((0, 0), t, font=f)
        d.text(((W - (b[2] - b[0])) / 2, y), t, font=f, fill=c)
        y += (b[3] - b[1]) + 56
    p = TMP / f"{name}.png"; im.save(p); return p


def seg(name, args, extra=None):
    out = TMP / f"{name}.mp4"
    cmd = [FF, "-y"] + args + (extra or []) + ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
                                               "-pix_fmt", "yuv420p", "-r", "30", "-an", str(out)]
    run(cmd); return out


def concat(parts, out):
    lst = TMP / "list_series.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    run([FF, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])


def mix_narration(lines, total, bed, out):
    ins = ["-i", str(bed)]
    for p, _ in lines:
        ins += ["-i", str(p)]
    f = [f"[0:a]volume=0.18,atrim=0:{total},asetpts=PTS-STARTPTS[bed]"]
    mix = ["[bed]"]
    for i, (p, st) in enumerate(lines, 1):
        ms = int(st * 1000)
        f.append(f"[{i}:a]adelay={ms}|{ms},volume=2.2[n{i}]")
        mix.append(f"[n{i}]")
    f.append(f"{''.join(mix)}amix=inputs={len(lines)+1}:normalize=0[a]")
    run([FF, "-y"] + ins + ["-filter_complex", ";".join(f), "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(out)])


def write_srt(items, out):
    def ts(s):
        h, m = int(s // 3600), int(s % 3600 // 60)
        return f"{h:02d}:{m:02d}:{s % 60:06.3f}".replace(".", ",")
    rows = []
    for i, (a, b, t) in enumerate(items, 1):
        rows += [str(i), f"{ts(a)} --> {ts(b)}", t, ""]
    out.write_text("\n".join(rows), encoding="utf-8")


def build(cfg):
    ep = cfg["id"]
    src = BASE / cfg["source"]
    hook = cfg.get("hook") or {}
    intro = cfg.get("intro_lines") or []
    outro = cfg.get("outro_lines") or []
    vdur = cfg.get("video_dur", 20)
    vstart = cfg.get("video_start", 2)

    # 配音
    hook_path = TMP / f"{ep}_hook.mp3"
    hook_dur = tts(hook.get("text", ""), hook_path) if hook.get("text") else 0.0
    hook_aud = hook_path if hook.get("text") else None
    intro_paths = [TMP / f"{ep}_i{i}.mp3" for i in range(len(intro))]
    intro_durs = [tts(t, p) for t, p in zip(intro, intro_paths)]
    intro_files = intro_paths
    outro_paths = [TMP / f"{ep}_o{i}.mp3" for i in range(len(outro))]
    outro_durs = [tts(t, p) for t, p in zip(outro, outro_paths)]
    outro_files = outro_paths

    hook_d = max(2.2, hook_dur + 0.6)
    intro_d = sum(intro_durs) + 0.9 * len(intro_durs) + 0.4
    outro_d = sum(outro_durs) + 0.9 * len(outro_durs) + 1.2

    # 1 钩子
    hcard = card(f"{ep}_hook", [(hook.get("text", ""), 60, "#FFD166")])
    s_hook = seg(f"{ep}_hook", ["-loop", "1", "-t", f"{hook_d:.2f}", "-i", str(hcard)])

    # 2 鲸鱼娘开场（大电视 + 大角色）
    vf_intro = ("[1:v]scale=900:506[vid];[2:v]format=rgba[ch];"
                "[0:v][vid]overlay=90:110[base];[base][ch]overlay=330:940[outv]")
    s_intro = seg(f"{ep}_intro", ["-loop", "1", "-t", f"{intro_d:.2f}", "-i", str(BG),
                                  "-stream_loop", "-1", "-t", f"{intro_d:.2f}", "-i", str(src),
                                  "-framerate", "12", "-stream_loop", "-1", "-t", f"{intro_d:.2f}",
                                  "-i", str(CHAR)],
                  ["-filter_complex", vf_intro, "-map", "[outv]"])

    # 2.5 白闪转场
    flash = card(f"{ep}_flash", [("", 10, "#FFFFFF")], bg=(255, 255, 255))
    s_flash = seg(f"{ep}_flash", ["-loop", "1", "-t", "0.22", "-i", str(flash)])

    # 3 竖版正片（全屏）
    s_video = seg(f"{ep}_video", ["-ss", str(vstart), "-t", str(vdur), "-i", str(src),
                                  "-vf", txt(cfg.get("tag", "低音档案 · 01"), 28, 42, "white", "black@0.55", x="60") + ","
                                         + txt(f"B1 · 61.7Hz", 56, 96, "0xFFD166") + ","
                                         + txt(cfg.get("video_sub", "不是特效，是人声"), 36, 1460, "white", font=FR)])

    # 4 鲸鱼娘收尾
    vf_out = ("[1:v]scale=900:506[vid];[2:v]format=rgba[ch];"
              "[0:v][vid]overlay=90:110[base];[base][ch]overlay=330:940,"
              + txt(cfg.get("cta", "QQ音乐搜《多听有益》"), 46, 1690, "white", "0x1DB954@0.95") + "[outv]")
    s_out = seg(f"{ep}_outro", ["-loop", "1", "-t", f"{outro_d:.2f}", "-i", str(BG),
                                "-stream_loop", "-1", "-t", f"{outro_d:.2f}", "-i", str(src),
                                "-framerate", "12", "-stream_loop", "-1", "-t", f"{outro_d:.2f}",
                                "-i", str(CHAR)],
                ["-filter_complex", vf_out, "-map", "[outv]"])

    vid = TMP / f"{ep}_video_full.mp4"
    concat([s_hook, s_intro, s_flash, s_video, s_out], vid)
    total = dur(vid)

    # 旁白时间轴
    lines = []
    t0 = 0.4
    if hook_aud:
        lines.append((hook_aud, t0))
    t0 += hook_d
    for f, d in zip(intro_files, intro_durs):
        lines.append((f, t0)); t0 += d + 0.9
    t0 = hook_d + intro_d + vdur + 0.3
    for f, d in zip(outro_files, outro_durs):
        lines.append((f, t0)); t0 += d + 0.9

    aud = TMP / f"{ep}_audio.m4a"
    bed_path = Path(cfg.get("bed", str(src)))
    if not bed_path.is_absolute():
        bed_path = BASE / bed_path
    mix_narration(lines, total, bed_path, aud)
    out = BASE / f"推广_系列_{ep}.mp4"
    run([FF, "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)])

    # 字幕
    items = []
    if hook.get("text"):
        items.append((0.2, hook_d, hook["text"]))
    tt = hook_d
    for f, d, text in zip(intro_files, intro_durs, intro):
        items.append((tt, tt + d, text)); tt += d + 0.9
    items.append((hook_d + intro_d, hook_d + intro_d + vdur, cfg.get("video_sub", "不是特效，是人声")))
    tt = hook_d + intro_d + vdur
    for f, d, text in zip(outro_files, outro_durs, outro):
        items.append((tt, tt + d, text)); tt += d + 0.9
    write_srt(items, BASE / f"推广_系列_{ep}.srt")
    print("成片 →", out, "| 时长", round(total, 1), "s")
    return out


def main():
    ep = sys.argv[1] if len(sys.argv) > 1 else "ep01"
    cfg = json.loads((CFG_DIR / f"{ep}.json").read_text(encoding="utf-8"))
    build(cfg)


if __name__ == "__main__":
    main()
