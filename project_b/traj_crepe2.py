"""traj_crepe2.py —— 手工拼 preprocess→infer→postprocess，绕开 torchcrepe.predict

背景：本机 torchcrepe.predict 会卡死；但已验证
  - torchcrepe.load.model('cpu','full')  0.04s
  - 前向 4 帧                              0.05s
所以逐段调用，并对每批打点，定位/规避卡点。
"""
import json
import math
import time
import traceback
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import soundfile as sf
from scipy import signal as ss
import torch
import torchcrepe

BASE = r"E:\wx\lunwen_verify"
MV_VOC = BASE + r"\sep\htdemucs\录音室MV_BV1zG411f72T_BV1zG411f72T\vocals.wav"
QQ_VOC = BASE + r"\sep\htdemucs\qq_mtv\vocals.wav"
HERE = Path(__file__).parent
LOG = HERE / "traj_crepe2.log"
SR = 16000
HALF = 2.5
DEV = "cpu"
EVENTS = [
    ("QQ_160.1", QQ_VOC, 160.25),
    ("QQ_205.2", QQ_VOC, 205.40),
    ("MV_153.0", MV_VOC, 153.15),
    ("MV_198.2", MV_VOC, 198.35),
]


def say(m):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {m}\n")
        f.flush()


LOG.write_text("", encoding="utf-8")

try:
    say("1 加载模型")
    torchcrepe.load.model(DEV, "full")
    say("2 模型就绪")

    results = []
    for label, path, center in EVENTS:
        say(f"-- {label} 读取音频")
        info = sf.info(path)
        sr0 = info.samplerate
        n = int(2 * HALF * sr0)
        x, sr0 = sf.read(path, start=int(max(0, center - HALF) * sr0), frames=n,
                         dtype="float64", always_2d=True)
        x = x.mean(axis=1)
        g = math.gcd(SR, sr0)
        x = ss.resample_poly(x, SR // g, sr0 // g).astype(np.float32)
        t0 = max(0.0, center - HALF)

        audio = torch.tensor(x).unsqueeze(0)
        say(f"   {label} 帧化")
        pieces = []
        nbatch = 0
        for frames in torchcrepe.preprocess(audio, SR, None, 512, DEV, True):
            nbatch += 1
            say(f"   {label} 批 {nbatch} 形状 {tuple(frames.shape)}")
            probs = torchcrepe.infer(frames, "full", DEV, embed=False)
            probs = probs.reshape(audio.size(0), -1, torchcrepe.PITCH_BINS).transpose(1, 2)
            pieces.append(probs)
        probs = torch.cat(pieces, dim=2) if len(pieces) > 1 else pieces[0]
        say(f"   {label} 推理完成 概率形状 {tuple(probs.shape)}")

        # viterbi 在本机极慢（501 帧 >130s CPU），改用 argmax；
        # 轨迹形态判据只依赖逐帧峰值，不依赖 viterbi 的平滑
        pitch, per = torchcrepe.postprocess(
            probs, fmin=45., fmax=400.,
            decoder=torchcrepe.decode.argmax,
            return_harmonicity=False, return_periodicity=True)
        f0 = pitch.squeeze(0).numpy()
        per = per.squeeze(0).numpy()
        hop = 0.01
        t = t0 + np.arange(len(f0)) * hop
        say(f"   {label} 后处理完成 帧数 {len(f0)}")

        ok = (per > 0.55) & np.isfinite(f0) & (f0 > 0)
        low = ok & (f0 >= 45) & (f0 < 70)

        best_i, best_n, i = 0, 0, 0
        while i < len(low):
            if low[i]:
                j = i
                while j < len(low) and low[j]:
                    j += 1
                if j - i > best_n:
                    best_i, best_n = i, j - i
                i = j
            else:
                i += 1

        rec = {"label": label, "voiced": int(ok.sum()), "low_frames": int(low.sum())}
        if best_n >= 3:
            st, en = float(t[best_i]), float(t[best_i + best_n - 1])
            pre = (t >= st - 0.35) & (t < st) & ok
            post = (t > en) & (t <= en + 0.35) & ok
            y_in = 1200 * np.log2(f0[(t >= st - 0.35) & (t <= st) & ok] / 61.8)
            y_out = 1200 * np.log2(f0[(t >= en) & (t <= en + 0.35) & ok] / 61.8)
            rec.update({
                "low_start": round(st, 3), "low_end": round(en, 3),
                "low_dur": round(en - st + hop, 3),
                "low_median_hz": round(float(np.median(f0[low])), 2),
                "pre_median_hz": round(float(np.median(f0[pre])), 1) if pre.any() else None,
                "post_median_hz": round(float(np.median(f0[post])), 1) if post.any() else None,
                "slope_in": round(float(np.polyfit(t[(t >= st - 0.35) & (t <= st) & ok],
                                                    y_in, 1)[0]), 0) if y_in.size > 3 else None,
                "slope_out": round(float(np.polyfit(t[(t >= en) & (t <= en + 0.35) & ok],
                                                     y_out, 1)[0]), 0) if y_out.size > 3 else None,
            })
        results.append(rec)

        fig, ax = plt.subplots(figsize=(11, 3.4), dpi=110)
        ax.plot(t[ok], f0[ok], ".", ms=2.5, color="#444")
        ax.plot(t[low], f0[low], ".", ms=4.5, color="#d62728")
        ax.axhline(61.8, ls="--", lw=0.9, color="#1f77b4")
        ax.set_ylim(40, 330); ax.set_xlim(t[0], t[-1])
        ax.set_xlabel("time (s)"); ax.set_ylabel("F0 (Hz)")
        ax.set_title(f"{label} CREPE pitch, per>0.55, +-{HALF}s")
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(HERE / f"crepe_{label}.png")
        plt.close(fig)
        say(f"   {label} 图已存")

    (HERE / "traj_crepe2.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    say("完成")
except Exception:
    say("X 异常:\n" + traceback.format_exc())
